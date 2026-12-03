import {
  Background, BackgroundVariant, Controls, type Edge, Handle, MarkerType, MiniMap, type Node, type NodeProps, Position, ReactFlow, ReactFlowProvider, useReactFlow,
} from "@xyflow/react";
import "@xyflow/react/dist/style.css";
import { ShieldAlert, ShieldCheck, Workflow } from "lucide-react";
import { memo, useEffect, useMemo } from "react";
import type { GraphEdge, GraphNode } from "../../types";
import { ms, num } from "../../utils/format";
import { layoutDag } from "../../utils/graphLayout";
import { nodeTypeMeta, statusMeta } from "../../utils/meta";

export interface NodeExtra { validation?: { result: string; score: number | null } | null; superseded?: boolean }

type NRData = { node: GraphNode; selected: boolean; compact: boolean; live: boolean; extra?: NodeExtra; step?: number };

const NRNode = memo(function NRNode({ data }: NodeProps<Node<NRData>>) {
  const { node, selected, compact, live, extra, step } = data;
  const status = live ? node.status ?? "pending" : "planned";
  const sm = statusMeta(status === "planned" ? "pending" : status);
  const tm = nodeTypeMeta(node.node_type);
  const Icon = tm.icon;
  const StatusIcon = sm.icon;
  const isLLM = node.component.model_type === "llm";
  const running = status === "running";
  const dim = status === "skipped" || extra?.superseded;
  const border = live ? sm.ring : "border-ink-600";
  return (
    <div
      className={`relative rounded-xl border bg-ink-800/95 backdrop-blur-sm transition-all duration-300 ${border} ${running ? "animate-pulseRing" : ""} ${
        selected ? "!border-violet shadow-glow" : "hover:border-violet/50"} ${dim ? "opacity-45" : ""} ${compact ? "w-[150px] px-2 py-1.5" : "w-[222px] px-3 py-2.5"}`}
    >
      <Handle type="target" position={Position.Left} />
      <Handle type="source" position={Position.Right} />
      {node.added_by_replan && !compact && (
        <span className="absolute -top-2.5 left-3 chip border-warn/50 bg-ink-900 text-warn"><Workflow size={10} />replan</span>
      )}
      <div className="flex items-center gap-2">
        <span className={`grid place-items-center rounded-md shrink-0 ${compact ? "h-5 w-5" : "h-7 w-7"} ${isLLM ? "bg-violet/20 text-violet-soft" : "bg-ink-700 text-lav-300"}`}>
          <Icon size={compact ? 11 : 14} />
        </span>
        <div className="min-w-0 flex-1">
          <div className={`truncate font-medium text-lav-50 ${compact ? "text-[10.5px]" : "text-[12.5px]"}`}>{node.name}</div>
          {!compact && <div className="truncate text-[10.5px] text-mute-dim font-mono">{node.component.model_name}</div>}
        </div>
        {live && <StatusIcon size={compact ? 11 : 14} className={`${sm.text} shrink-0 ${running ? "animate-spin" : ""}`} />}
      </div>
      {!compact && (
        <div className="mt-2 flex items-center gap-1.5 text-[10.5px] text-mute flex-wrap">
          <span className="chip border-ink-600 text-mute bg-ink-850">{tm.label}</span>
          {step && !live && <span className="font-mono text-mute-dim">step {step}</span>}
          {live && node.duration_ms != null && <span className="font-mono">{ms(node.duration_ms)}</span>}
          {!live && node.estimate && <span className="font-mono text-mute-dim" title="Estimated tokens processed">~{num(node.estimate.input_tokens)} tok</span>}
          {(node.attempts ?? 0) > 1 && <span className="font-mono text-warn">×{node.attempts}</span>}
          {extra?.validation && (
            <span className={`ml-auto inline-flex items-center gap-0.5 ${extra.validation.result === "passed" ? "text-ok" : "text-bad"}`}>
              {extra.validation.result === "passed" ? <ShieldCheck size={11} /> : <ShieldAlert size={11} />}
              {extra.validation.score != null ? extra.validation.score.toFixed(2) : extra.validation.result}
            </span>
          )}
        </div>
      )}
    </div>
  );
});

const nodeTypes = { nr: NRNode };

interface Props {
  nodes: GraphNode[];
  edges: GraphEdge[];
  live?: boolean;
  compact?: boolean;
  selected?: string | null;
  onSelect?: (key: string | null) => void;
  extras?: Record<string, NodeExtra>;
  height?: number | string;
  interactive?: boolean;
  showMinimap?: boolean;
}

function Inner({ nodes, edges, live = false, compact = false, selected = null, onSelect, extras = {}, interactive = true, showMinimap = false }: Props) {
  const { fitView } = useReactFlow();
  const pos = useMemo(() => layoutDag(nodes, edges, compact ? { dx: 175, dy: 46, nodeW: 150, aspect: 2.1, rowGap: 26 } : { dx: 262, dy: 112, nodeW: 222, aspect: 2.0, rowGap: 70 }), [nodes, edges, compact]);
  const status = useMemo(() => Object.fromEntries(nodes.map((n) => [n.key, n.status ?? "pending"])), [nodes]);

  const rfNodes: Node<NRData>[] = useMemo(
    () => nodes.map((n) => ({ id: n.key, type: "nr", position: { x: pos[n.key]?.x ?? 0, y: pos[n.key]?.y ?? 0 }, draggable: false,
      data: { node: n, selected: selected === n.key, compact, live, extra: extras[n.key], step: (pos[n.key]?.layer ?? 0) + 1 } })),
    [nodes, pos, selected, compact, live, extras],
  );
  const rfEdges: Edge[] = useMemo(
    () => edges.map((e) => {
      const s = status[e.source], t = status[e.target];
      const removed = e.removed_by_replan;
      const inactive = e.active === false || removed;
      const flowing = live && (t === "running" || (s === "completed" && t === "running"));
      const done = live && s === "completed" && (t === "completed");
      const color = removed ? "#3A3352" : inactive ? "#3A3352" : flowing ? "#A78BFA" : done ? "rgba(52,211,153,.55)" : e.added_by_replan ? "#FBBF24" : selected && (e.source === selected || e.target === selected) ? "#8B5CF6" : "#4A4560";
      return {
        id: `${e.source}->${e.target}-${e.id}`, source: e.source, target: e.target, type: pos[e.source]?.row !== pos[e.target]?.row ? "smoothstep" : "default", animated: flowing || (!live && !compact && e.dependency_type === "conditional"),
        label: e.condition && !compact ? e.condition : undefined, labelBgPadding: [4, 2] as [number, number], labelBgBorderRadius: 4,
        style: { stroke: color, strokeWidth: flowing ? 2.2 : 1.4, strokeDasharray: inactive || e.dependency_type === "conditional" ? "5 4" : undefined, opacity: removed ? 0.35 : 1 },
        markerEnd: { type: MarkerType.ArrowClosed, color, width: 14, height: 14 },
      };
    }),
    [edges, status, live, selected, compact],
  );

  useEffect(() => {
    const t = setTimeout(() => fitView({ padding: compact ? 0.06 : 0.08, duration: 300, maxZoom: compact ? 1 : 1.05 }), 40);
    return () => clearTimeout(t);
  }, [nodes.length, edges.length, fitView, compact]);

  return (
    <ReactFlow
      nodes={rfNodes} edges={rfEdges} nodeTypes={nodeTypes} fitView fitViewOptions={{ padding: compact ? 0.06 : 0.08, maxZoom: 1.05 }} minZoom={0.15} maxZoom={1.8}
      nodesDraggable={false} nodesConnectable={false} elementsSelectable={interactive} panOnDrag={interactive} zoomOnScroll={interactive} zoomOnDoubleClick={false}
      onNodeClick={(_, n) => onSelect?.(n.id)} onPaneClick={() => onSelect?.(null)} proOptions={{ hideAttribution: true }}
    >
      <Background variant={BackgroundVariant.Dots} gap={22} size={1} color="#29233B" />
      {interactive && <Controls showInteractive={false} position="bottom-left" />}
      {showMinimap && (
        <MiniMap pannable zoomable position="bottom-right" maskColor="rgba(9,8,18,.7)"
          nodeColor={(n) => (live ? statusMeta((n.data as NRData).node.status).color : "#6D28D9")} nodeStrokeWidth={0} />
      )}
    </ReactFlow>
  );
}

export default function FlowGraph(props: Props) {
  return (
    <div style={{ height: props.height ?? 520 }} className="w-full" data-testid="flow-graph">
      <ReactFlowProvider>
        <Inner {...props} />
      </ReactFlowProvider>
    </div>
  );
}
