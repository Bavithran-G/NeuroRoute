import { useEffect, useState } from "react";
import {
  Activity, ArrowRight, BrainCircuit, CheckCircle2,
  CircleAlert, GitBranch, Layers3, Zap
} from "lucide-react";

const API = "http://localhost:8000";

function App() {
  const [task, setTask] = useState("");
  const [result, setResult] = useState(null);
  const [selected, setSelected] = useState("balanced");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [connected, setConnected] = useState(false);

  useEffect(() => {
    fetch(`${API}/api/health`)
      .then((r) => r.ok ? r.json() : Promise.reject())
      .then(() => setConnected(true))
      .catch(() => setConnected(false));
  }, []);

  async function analyze() {
    if (task.trim().length < 5) {
      setError("Enter a task with at least 5 characters.");
      return;
    }

    setLoading(true);
    setError("");
    setResult(null);

    try {
      const response = await fetch(`${API}/api/strategies/generate`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ task, constraints: [] }),
      });

      if (!response.ok) throw new Error("Strategy generation failed.");

      const data = await response.json();
      setResult(data);
      setSelected(data.recommended_strategy_id);
    } catch (e) {
      setError(e.message + " Check that the NeuroRoute backend is running.");
    } finally {
      setLoading(false);
    }
  }

  const active = result?.strategies.find((s) => s.id === selected);

  return (
    <main className="app">
      <header className="topbar">
        <div className="brand">
          <div className="brand-icon"><BrainCircuit size={23}/></div>
          <span>NEURO<span className="accent">ROUTE</span></span>
          <span className="version">ENGINE 0.1</span>
        </div>
        <div className="connection">
          <span className={connected ? "dot online" : "dot"} />
          {connected ? "ENGINE CONNECTED" : "ENGINE OFFLINE"}
        </div>
      </header>

      <section className="hero">
        <div className="eyebrow"><Activity size={14}/> ADAPTIVE INTELLIGENCE ORCHESTRATION</div>
        <h1>Every task deserves<br/>the <span>right execution path.</span></h1>
        <p>NeuroRoute understands your request, constructs alternative computational strategies and lets you choose how it gets executed.</p>
      </section>

      <section className="workspace">
        <div className="section-heading">
          <div><span className="step">01</span><h2>Define your objective</h2></div>
          <span className="muted">REQUEST INPUT</span>
        </div>

        <textarea
          value={task}
          onChange={(e) => setTask(e.target.value)}
          placeholder="Describe the task you want NeuroRoute to solve..."
        />
        <div className="input-footer">
          <span className="muted">{task.length} / 10000 characters</span>
          <button onClick={analyze} disabled={loading || !connected}>
            {loading ? "Analyzing..." : "Generate strategies"}
            <ArrowRight size={17}/>
          </button>
        </div>
        {error && <div className="error"><CircleAlert size={16}/>{error}</div>}
      </section>

      {result && (
        <>
          <section className="results">
            <div className="section-heading">
              <div><span className="step">02</span><h2>Strategy comparison</h2></div>
              <span className="muted">3 ALTERNATIVES GENERATED</span>
            </div>

            <div className="request-meta">
              <span>TASK TYPE <b>{result.task_category}</b></span>
              <span>COMPLEXITY <b>{result.complexity}</b></span>
            </div>

            <div className="strategies">
              {result.strategies.map((s) => (
                <button
                  key={s.id}
                  className={`strategy-card ${selected === s.id ? "selected" : ""}`}
                  onClick={() => setSelected(s.id)}
                >
                  <div className="card-top">
                    <span className="strategy-icon"><GitBranch size={19}/></span>
                    {s.id === result.recommended_strategy_id && <span className="recommended">RECOMMENDED</span>}
                  </div>
                  <h3>{s.name}</h3>
                  <p>{s.objective}</p>
                  <div className="metric"><span>Quality estimate</span><b>{Math.round(s.quality_score * 100)}%</b></div>
                  <div className="metric"><span>Reliability estimate</span><b>{Math.round(s.reliability_score * 100)}%</b></div>
                  <div className="metric"><span>Latency estimate</span><b>{s.estimated_latency_ms} ms</b></div>
                  <div className="metric"><span>Relative cost units</span><b>{s.estimated_cost_units}</b></div>
                  <div className="select-label">{selected === s.id ? "SELECTED" : "COMPARE & SELECT"}</div>
                </button>
              ))}
            </div>
            <p className="disclaimer">Metrics are initial illustrative planning estimates, not measured provider performance or actual monetary costs.</p>
          </section>

          {active && (
            <section className="graph-section">
              <div className="section-heading">
                <div><span className="step">03</span><h2>Computational pathway</h2></div>
                <span className="muted">GRAPH PREVIEW</span>
              </div>
              <div className="graph-header">
                <div><Layers3 size={18}/><b>{active.name}</b></div>
                <span>{active.nodes.length} NODES · {active.edges.length} EDGES</span>
              </div>
              <div className="graph">
                {active.nodes.map((node, i) => (
                  <div className="graph-item" key={node.id}>
                    <div className="node">
                      <div className="node-number">{String(i + 1).padStart(2, "0")}</div>
                      <div><b>{node.label}</b><p>{node.description}</p></div>
                      <CheckCircle2 size={17} className="node-check"/>
                    </div>
                    {i !== active.nodes.length - 1 && <div className="edge"><span/></div>}
                  </div>
                ))}
              </div>
              <div className="rationale">
                <Zap size={18}/>
                <div><b>Strategy rationale</b><p>{active.rationale}</p></div>
              </div>
              <div className="tradeoffs">
                <b>Trade-offs</b>
                {active.tradeoffs.map((t) => <span key={t}>• {t}</span>)}
              </div>
              <div className="execution-notice">
                <Activity size={17}/>
                Strategy planning preview. Approval and real graph execution are the next engineering milestone.
              </div>
            </section>
          )}
        </>
      )}

      <footer>NEUROUTE <span>·</span> DYNAMIC COMPUTATIONAL STRATEGY ENGINE</footer>
    </main>
  );
}

export default App;
