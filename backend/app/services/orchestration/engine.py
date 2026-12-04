"""Adaptive graph execution engine.

* Dependency-driven scheduling (topological), with concurrent execution of
  every ready node (bounded by NEURO_MAX_PARALLEL).
* join semantics: `all` (default) or `any` (for nodes fed by alternative
  conditional branches).
* Conditional edges deactivate non-selected branches, whose nodes are skipped.
* Per-node retry with backoff, timeout, then component fallback (node
  replacement) via the adaptive replanner.
* Validation nodes may trigger policy-permitted recovery subgraphs.
* Pause / resume / cancel take effect at node boundaries.
* Every state change is persisted and emitted as an ExecutionEvent, which the
  SSE endpoint streams to the frontend.
"""
from __future__ import annotations

import asyncio
import logging
import time
import traceback
from datetime import datetime

from sqlalchemy import select

from app.core.config import settings
from app.database.session import session_scope
from app.models.entities import (
    Execution, ExecutionEdge, ExecutionEvent, ExecutionNode, NodePayload, ReplanningEvent, Telemetry, ValidationResult, utcnow,
)
from app.services.capabilities.catalog import component
from app.services.intelligence import adaptive_replanner as rp
from app.services.intelligence.confidence_evaluator import overall_confidence
from app.services.orchestration.graph import ancestors, topological_order
from app.services.orchestration.operators import OPERATORS, OpContext, OpResult
from app.services.orchestration.runtime import TERMINAL, REdge, RNode, RuntimeGraph
from app.services.processing.text import count_tokens

log = logging.getLogger("neuroroute.engine")
_RUNNING: dict[int, asyncio.Task] = {}


def _summarise(value, limit: int = 220) -> str:
    if isinstance(value, dict):
        parts = []
        for k, v in value.items():
            if isinstance(v, str):
                parts.append(f"{k}: {len(v)} chars")
            elif isinstance(v, list):
                parts.append(f"{k}: {len(v)} items")
            elif isinstance(v, dict):
                parts.append(f"{k}: {{{', '.join(list(map(str, v))[:5])}{'…' if len(v) > 5 else ''}}}")
            else:
                parts.append(f"{k}: {v}")
        s = "; ".join(parts)
    else:
        s = str(value)
    return s[:limit]


class ExecutionEngine:
    def __init__(self, execution_id: int):
        self.eid = execution_id
        self.outputs: dict[str, dict] = {}
        self.g: RuntimeGraph | None = None
        self.request: dict = {}
        self.test_faults: dict = {}
        self.estimates: dict = {}
        self.warnings: list[str] = []
        self.sem = asyncio.Semaphore(settings.max_parallel_nodes)

    # ------------------------------------------------------------ persistence helpers
    def emit(self, event_type: str, node: str | None = None, **data) -> None:
        with session_scope() as db:
            db.add(ExecutionEvent(execution_id=self.eid, node_id=node, event_type=event_type, event_data=data))

    def _set_node(self, n: RNode, **fields) -> None:
        with session_scope() as db:
            row = db.get(ExecutionNode, n.db_id)
            row.status = n.status
            row.attempts = n.attempts
            row.component_id = n.component_id
            for k, v in fields.items():
                setattr(row, k, v)

    def _set_exec(self, **fields) -> None:
        with session_scope() as db:
            ex = db.get(Execution, self.eid)
            for k, v in fields.items():
                setattr(ex, k, v)

    def _control(self) -> str:
        with session_scope() as db:
            return db.get(Execution, self.eid).control

    def _persist_new(self, nodes: list[RNode], edges: list[REdge], removed: list[REdge]) -> None:
        with session_scope() as db:
            for n in nodes:
                row = ExecutionNode(execution_id=self.eid, key=n.key, node_type=n.node_type, node_name=n.name, operator=n.operator, component_id=n.component_id,
                                    configuration=n.config, added_by_replan=n.added_by_replan, status=n.status, strategy_node_id=n.strategy_node_id)
                db.add(row)
                db.flush()
                n.db_id = row.id
            for e in edges:
                row = ExecutionEdge(execution_id=self.eid, source_key=e.source, target_key=e.target, dependency_type=e.dependency_type,
                                    condition=e.condition, active=e.active, added_by_replan=e.added_by_replan)
                db.add(row)
                db.flush()
                e.db_id = row.id
            for e in removed:
                if e.db_id:
                    db.get(ExecutionEdge, e.db_id).removed_by_replan = True

    # ------------------------------------------------------------ load
    def load(self) -> None:
        with session_scope() as db:
            ex = db.get(Execution, self.eid)
            req = ex.request
            self.test_faults = dict(ex.test_faults or {})
            self.estimates = (ex.strategy.comparison_metrics or {}).get("nodes", {})
            self.request = {"text": req.original_request, "preferences": req.preferences, "output_requirements": req.output_requirements,
                            "interpretation": req.structured_interpretation,
                            "attachments": [{"name": a.original_name, "path": a.stored_path, "kind": a.mime_kind} for a in req.attachments]}
            nodes, edges = {}, []
            for en in db.scalars(select(ExecutionNode).where(ExecutionNode.execution_id == self.eid).order_by(ExecutionNode.id)):
                cfg = en.configuration or {}
                nodes[en.key] = RNode(key=en.key, node_type=en.node_type, name=en.node_name, operator=en.operator, component_id=en.component_id,
                                      original_component_id=en.component_id, config=cfg, inputs_decl=cfg.get("_inputs", []), outputs_decl=cfg.get("_outputs", []),
                                      order=len(nodes), db_id=en.id, strategy_node_id=en.strategy_node_id)
            for ee in db.scalars(select(ExecutionEdge).where(ExecutionEdge.execution_id == self.eid).order_by(ExecutionEdge.id)):
                edges.append(REdge(ee.source_key, ee.target_key, ee.dependency_type, ee.condition, ee.active, ee.removed_by_replan, db_id=ee.id))
            self.g = RuntimeGraph(nodes, edges)

    # ------------------------------------------------------------ scheduling
    def _readiness(self, n: RNode) -> str:
        """Returns ready | wait | skip | block."""
        ins = self.g.in_edges(n.key)
        if not ins:
            return "ready"
        join = n.config.get("join", "all")
        sat = dead = bad = waiting = 0
        for e in ins:
            src = self.g.nodes[e.source]
            if not e.active or src.status == "skipped":
                dead += 1
            elif src.status == "completed":
                sat += 1
            elif src.status in ("failed", "blocked"):
                bad += 1
            else:
                waiting += 1
        if join == "all" and bad:
            return "block"
        if waiting:
            return "wait"
        if sat:
            return "ready"
        return "skip" if dead == len(ins) else "block"

    def _assemble_inputs(self, n: RNode) -> tuple[dict, dict]:
        pairs = [(e.source, e.target) for e in self.g.live_edges() if e.active]
        anc = {a for a in ancestors(n.key, pairs) if self.g.nodes[a].status == "completed" and a in self.outputs}
        anc = {a for a in anc if not (self.g.nodes[a].superseded_by and self.g.nodes[a].superseded_by in anc)}
        order = topological_order(self.g.ordered_keys(), self.g.pairs())
        parents = {e.source for e in self.g.in_edges(n.key) if e.active and e.source in anc}
        merged: dict = {}
        for k in [k for k in order if k in anc and k not in parents] + [k for k in order if k in parents]:
            for key, val in self.outputs[k].items():
                if isinstance(val, dict) and isinstance(merged.get(key), dict) and key in ("findings", "validation", "evidence"):
                    merged[key] = {**merged[key], **val}
                else:
                    merged[key] = val
        upstream = {p: self.outputs[p] for p in parents}
        return merged, upstream

    # ------------------------------------------------------------ node execution
    async def _run_node(self, n: RNode) -> tuple[RNode, OpResult | None, str | None, float]:
        async with self.sem:
            inputs, upstream = self._assemble_inputs(n)
            comp = component(n.component_id)
            provenance = {k: {"component": x.component_id, "mode": x.config.get("_mode_used", x.config.get("processing_mode"))}
                          for k, x in self.g.nodes.items() if x.status == "completed" and not x.superseded_by}
            ctx = OpContext(self.eid, n.key, n.operator, n.config, inputs, upstream, self.request, comp, n.original_component_id, self.test_faults, n.attempts, provenance)
            fn = OPERATORS[n.operator]
            t0 = time.perf_counter()
            try:
                res = await asyncio.wait_for(asyncio.to_thread(fn, ctx), timeout=float(n.config.get("timeout_s", settings.node_timeout_s)))
                return n, res, None, (time.perf_counter() - t0) * 1000
            except asyncio.TimeoutError:
                return n, None, f"timeout after {n.config.get('timeout_s', settings.node_timeout_s)}s", (time.perf_counter() - t0) * 1000
            except Exception as e:  # operator/provider failure
                log.debug("node %s failed: %s", n.key, traceback.format_exc())
                return n, None, f"{type(e).__name__}: {e}", (time.perf_counter() - t0) * 1000

    def _telemetry(self, n: RNode, res: OpResult | None, ms: float, ok: bool) -> None:
        comp = component(n.component_id)
        est = self.estimates.get(n.key.split("__")[0], {})
        tin = res.input_tokens if res else None
        tout = res.output_tokens if res else None
        actual, basis = None, "local compute (no provider cost)"
        if comp and comp.model_type == "llm":
            if res and res.token_source == "provider_reported" and comp.price_in_per_mtok is not None and comp.price_out_per_mtok is not None:
                actual = ((tin or 0) * comp.price_in_per_mtok + (tout or 0) * comp.price_out_per_mtok) / 1e6
                basis = "provider-reported tokens x configured price"
            else:
                basis = "unknown (pricing not configured)"
        elif comp:
            actual = 0.0
        with session_scope() as db:
            db.add(Telemetry(execution_id=self.eid, node_id=n.key, operator=n.operator, provider=comp.provider if comp else "?", model=comp.model_name if comp else n.component_id,
                             processing_mode=(res.processing_mode if res else (comp.model_type if comp else "?")), input_tokens=tin, output_tokens=tout,
                             token_source=res.token_source if res else None, duration=ms, estimated_cost=est.get("cost_usd"), actual_cost=actual, cost_basis=basis,
                             success=ok, attempt=n.attempts))

    def _apply_plan(self, plan: rp.RecoveryPlan) -> None:
        for e in plan.removed_edges:
            e.removed = True
        for n in plan.new_nodes:
            self.g.nodes[n.key] = n
        self.g.edges.extend(plan.new_edges)
        for old, new in plan.superseded.items():
            self.g.nodes[old].superseded_by = new
        self._persist_new(plan.new_nodes, plan.new_edges, plan.removed_edges)
        with session_scope() as db:
            db.add(ReplanningEvent(execution_id=self.eid, original_node_id=plan.original, replacement_node_id=plan.replacement, action=plan.action,
                                   reason=plan.reason, details={**plan.details, "new_nodes": [n.key for n in plan.new_nodes], "removed_edges": [f"{e.source}->{e.target}" for e in plan.removed_edges]}))
        self.emit("replan", plan.original, action=plan.action, reason=plan.reason, replacement=plan.replacement,
                  new_nodes=[n.key for n in plan.new_nodes], removed_edges=[f"{e.source}->{e.target}" for e in plan.removed_edges])
        self.emit("graph_modified", None, nodes=len(self.g.nodes))

    async def _handle_success(self, n: RNode, res: OpResult, ms: float) -> None:
        self.outputs[n.key] = res.output
        n.config["_mode_used"] = res.processing_mode
        with session_scope() as db:
            out = NodePayload(execution_id=self.eid, data=res.output)
            db.add(out)
            db.flush()
            out_id = out.id
        self._telemetry(n, res, ms, True)

        if n.operator == "decide":
            branch = res.output["branch"]
            for e in self.g.out_edges(n.key):
                if e.dependency_type == "conditional" and e.condition != branch:
                    e.active = False
                    with session_scope() as db:
                        db.get(ExecutionEdge, e.db_id).active = False
            self.emit("branch_selected", n.key, branch=branch, decision=res.output.get("decision"))

        if res.validation is not None:
            v = res.validation
            n.validation_failed = not v["passed"]
            with session_scope() as db:
                db.add(ValidationResult(execution_id=self.eid, node_id=n.key, validation_type=v["type"], result="passed" if v["passed"] else "failed",
                                        score=v["score"], details=v["details"], explanation=v["explanation"]))
            self.emit("validation_result", n.key, passed=v["passed"], score=v["score"], type=v["type"], explanation=v["explanation"], failure_kind=v.get("failure_kind"))
            if not v["passed"] and not n.superseded_by:
                plan = rp.plan_validation_recovery(self.g, n.key, v)
                if plan:
                    n.status = "completed"
                    self._set_node(n, completed_at=utcnow(), duration_ms=ms, output_reference=out_id, output_summary=_summarise(v["explanation"]),
                                   processing_mode=res.processing_mode)
                    self.emit("node_completed", n.key, duration_ms=round(ms, 2), validation="failed", output_summary=v["explanation"][:200])
                    self._apply_plan(plan)
                    return
            if not v["passed"] and not n.superseded_by:
                rnd, mx, prev = int(n.config.get("replan_round", 0)), int(n.config.get("max_replans", 0)), n.config.get("prev_score")
                if prev is not None and v["score"] <= prev:
                    why = f"the previous recovery did not improve the score ({prev:.2f} → {v['score']:.2f}), so repeating it is not justified"
                elif rnd >= mx:
                    why = f"the strategy's replanning budget ({mx}) is exhausted"
                else:
                    why = f"no valid recovery path exists for failure kind '{v.get('failure_kind')}'"
                self.emit("validation_accepted_for_review", n.key, reason=f"Recovery stopped: {why}. Downstream nodes continue and the result is flagged for review.")
        n.status = "completed"
        self._set_node(n, completed_at=utcnow(), duration_ms=ms, output_reference=out_id, output_summary=_summarise(res.output),
                       processing_mode=res.processing_mode, error_message=None)
        self.emit("node_completed", n.key, duration_ms=round(ms, 2), input_tokens=res.input_tokens, output_tokens=res.output_tokens,
                  token_source=res.token_source, processing_mode=res.processing_mode, output_summary=_summarise(res.output), notes=res.notes)

    async def _handle_failure(self, n: RNode, err: str, ms: float) -> bool:
        """Returns True if the node will be retried."""
        self._telemetry(n, None, ms, False)
        max_retries = int(n.config.get("max_retries", 0))
        if n.attempts <= max_retries:
            n.status = "retrying"
            self._set_node(n, error_message=err)
            self.emit("node_retrying", n.key, attempt=n.attempts, max_retries=max_retries, error=err)
            await asyncio.sleep(min(0.25 * n.attempts, 1.0))
            n.status = "pending"
            self._set_node(n)
            return True
        n.status = "failed"
        self._set_node(n, completed_at=utcnow(), duration_ms=ms, error_message=err)
        self.emit("node_failed", n.key, error=err, attempts=n.attempts)
        plan = rp.plan_node_replacement(self.g, n.key, err)
        if plan:
            self._apply_plan(plan)
        return False

    # ------------------------------------------------------------ main loop
    async def run(self) -> None:
        self.load()
        start = time.perf_counter()
        self._set_exec(status="running", started_at=utcnow())
        self.emit("execution_started", None, nodes=len(self.g.nodes), edges=len(self.g.edges), test_faults=self.test_faults)
        running: dict[asyncio.Task, RNode] = {}
        cancelled = False
        paused_emitted = False
        try:
            while True:
                control = self._control()
                if control == "cancel" and not cancelled:
                    cancelled = True
                    self.emit("execution_cancel_requested", None, note="Running nodes finish; no new nodes start.")
                if control == "pause" and not paused_emitted and not cancelled:
                    paused_emitted = True
                    self._set_exec(status="paused")
                    self.emit("execution_paused", None)
                if control == "run" and paused_emitted:
                    paused_emitted = False
                    self._set_exec(status="running")
                    self.emit("execution_resumed", None)

                # resolve skips/blocks, start ready nodes
                progressed = True
                while progressed and not cancelled:
                    progressed = False
                    for n in sorted(self.g.nodes.values(), key=lambda x: x.order):
                        if n.status != "pending":
                            continue
                        state = self._readiness(n)
                        if state == "skip":
                            n.status = "skipped"
                            self._set_node(n)
                            self.emit("node_skipped", n.key, reason="branch not selected" if any(not e.active for e in self.g.in_edges(n.key)) else "all inputs skipped")
                            progressed = True
                        elif state == "block":
                            n.status = "blocked"
                            self._set_node(n, error_message="an upstream dependency failed")
                            self.emit("node_blocked", n.key, reason="an upstream dependency failed")
                            progressed = True
                        elif state == "ready" and control == "run":
                            n.attempts += 1
                            n.tried = sorted(set(n.tried) | {n.component_id})
                            n.status = "running"
                            self._set_node(n, started_at=utcnow(), input_summary=_summarise(self._assemble_inputs(n)[0]))
                            self.emit("node_started", n.key, attempt=n.attempts, component=n.component_id,
                                      parallel=sum(1 for x in self.g.nodes.values() if x.status == "running"))
                            running[asyncio.create_task(self._run_node(n))] = n

                if not running:
                    if cancelled or control == "run":
                        break
                    await asyncio.sleep(0.25)  # paused
                    continue
                done, _ = await asyncio.wait(running.keys(), timeout=0.25, return_when=asyncio.FIRST_COMPLETED)
                for task in done:
                    n = running.pop(task)
                    node, res, err, ms = task.result()
                    if node.superseded_by and node.status != "running":
                        continue
                    if err is None:
                        await self._handle_success(node, res, ms)
                    else:
                        await self._handle_failure(node, err, ms)
            # finalise
            if cancelled:
                for n in self.g.nodes.values():
                    if n.status in ("pending", "retrying"):
                        n.status = "skipped"
                        self._set_node(n, error_message="execution cancelled")
                        self.emit("node_skipped", n.key, reason="execution cancelled")
            await self._finalise(start, cancelled)
        except Exception as e:  # engine-level failure: record honestly
            log.exception("engine failure")
            self._set_exec(status="failed", completed_at=utcnow(), total_duration=(time.perf_counter() - start) * 1000, error_message=f"engine error: {e}")
            self.emit("execution_failed", None, error=f"engine error: {e}")
        finally:
            _RUNNING.pop(self.eid, None)

    async def _finalise(self, start: float, cancelled: bool) -> None:
        total = (time.perf_counter() - start) * 1000
        for n in self.g.nodes.values():
            if n.status in ("pending", "retrying", "ready"):
                n.status = "blocked"
                self._set_node(n, error_message="not reachable: dependencies did not complete")
                self.emit("node_blocked", n.key, reason="dependencies did not complete")
        outs = [n for n in self.g.nodes.values() if n.node_type == "final_output" and n.status == "completed"]
        with session_scope() as db:
            vals = db.scalars(select(ValidationResult).where(ValidationResult.execution_id == self.eid)).all()
            effective = [v for v in vals if not self.g.nodes[v.node_id].superseded_by]
            conf = overall_confidence([{"result": v.result, "score": v.score, "type": v.validation_type} for v in effective],
                                      any(v.result == "failed" for v in vals))
            ex = db.get(Execution, self.eid)
            if cancelled:
                status = "cancelled"
            elif outs:
                status = "completed_with_warnings" if any(v.result == "failed" for v in effective) else "completed"
                ex.final_output_reference = db.get(ExecutionNode, outs[0].db_id).output_reference
            else:
                status = "failed"
                failed = [n.key for n in self.g.nodes.values() if n.status == "failed" and not n.superseded_by]
                ex.error_message = f"final output not produced; unrecovered failures: {', '.join(failed) or 'none'}"
            ex.status = status
            ex.completed_at = utcnow()
            ex.total_duration = total
            ex.confidence_state = conf["state"] if status != "failed" else "Failed"
            if outs and ex.final_output_reference:
                from app.services.intelligence.universal_solution import enrich_final_report

                payload = db.get(NodePayload, ex.final_output_reference)
                if payload and isinstance(payload.data, dict) and "result" in payload.data:
                    payload.data = {
                        "result": enrich_final_report(db, ex, self.g, self.request, self.estimates, payload.data["result"])
                    }
        self.emit(f"execution_{'completed' if status.startswith('completed') else status}", None, status=status, total_duration_ms=round(total, 1), confidence=conf)


def prepare_execution(db, strategy, test_faults: dict) -> Execution:
    """Creates the execution record and its runtime graph rows from the approved strategy."""
    ex = Execution(request_id=strategy.request_id, strategy_id=strategy.id, status="created", test_faults=test_faults)
    db.add(ex)
    db.flush()
    by_id = {}
    for sn in strategy.nodes:
        cfg = dict(sn.configuration or {})
        cfg["_inputs"] = (sn.input_schema or {}).get("required", [])
        cfg["_outputs"] = (sn.output_schema or {}).get("produces", [])
        row = ExecutionNode(execution_id=ex.id, strategy_node_id=sn.id, key=sn.key, node_type=sn.node_type, node_name=sn.node_name, operator=sn.operator,
                            component_id=sn.component_id, configuration=cfg, status="pending")
        db.add(row)
        by_id[sn.id] = sn.key
    for se in strategy.edges:
        db.add(ExecutionEdge(execution_id=ex.id, source_key=by_id[se.source_node_id], target_key=by_id[se.target_node_id], dependency_type=se.dependency_type, condition=se.condition))
    db.add(ExecutionEvent(execution_id=ex.id, event_type="execution_created", event_data={"strategy_id": strategy.id, "test_faults": test_faults}))
    db.flush()
    return ex


def start_background(execution_id: int) -> None:
    loop = asyncio.get_running_loop()
    _RUNNING[execution_id] = loop.create_task(ExecutionEngine(execution_id).run())


def mark_interrupted() -> int:
    """At startup, executions left running by a previous process cannot be resumed; record that honestly."""
    with session_scope() as db:
        rows = db.scalars(select(Execution).where(Execution.status.in_(["running", "paused", "created"]))).all()
        for ex in rows:
            ex.status = "failed"
            ex.error_message = "interrupted: server restarted during execution (in-memory engine state cannot be resumed)"
            ex.completed_at = datetime.utcnow()
        return len(rows)


__all__ = ["ExecutionEngine", "prepare_execution", "start_background", "mark_interrupted", "count_tokens", "TERMINAL"]
