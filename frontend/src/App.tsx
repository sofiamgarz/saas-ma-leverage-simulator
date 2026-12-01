import React, { useEffect, useState } from "react";
import { FanChart } from "./FanChart";
import type { PresetConfig, SimulationResponse } from "./types";

const API_BASE = import.meta.env.VITE_API_URL ?? "";

const fmtM = (v: number) => `$${(v / 1_000_000).toFixed(1)}M`;
const fmtPct = (v: number) => `${(v * 100).toFixed(1)}%`;

export const App: React.FC = () => {
  const [presets, setPresets] = useState<Record<string, PresetConfig>>({});
  const [selectedKey, setSelectedKey] = useState<string>("consumer_turnaround");
  const [config, setConfig] = useState<PresetConfig | null>(null);
  const [result, setResult] = useState<SimulationResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    fetch(`${API_BASE}/api/presets`)
      .then((r) => r.json())
      .then((data: Record<string, PresetConfig>) => {
        setPresets(data);
        const first = data.consumer_turnaround ?? Object.values(data)[0];
        if (first) setConfig(structuredClone(first));
      })
      .catch(() => setError("Start the FastAPI backend on port 8000 to run live simulations."));
  }, []);

  const runSim = async (cfg: PresetConfig) => {
    setLoading(true);
    setError(null);
    try {
      const resp = await fetch(`${API_BASE}/api/simulate`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(cfg),
      });
      if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
      setResult((await resp.json()) as SimulationResponse);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Simulation request failed");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    if (config) void runSim(config);
  }, [selectedKey]);

  const selectPreset = (key: string) => {
    setSelectedKey(key);
    if (presets[key]) setConfig(structuredClone(presets[key]));
  };

  return (
    <div className="container">
      <header className="header">
        <div>
          <h1>SaaS M&amp;A &amp; Leverage Simulator</h1>
          <p className="subtitle">
            Cohort Retention · Pricing Optimization · EBITDA Rationalization · Term Loan B Covenants
          </p>
        </div>
        <div className="preset-bar">
          {Object.entries(presets).map(([key, p]) => (
            <button
              key={key}
              className={key === selectedKey ? "btn active" : "btn"}
              onClick={() => selectPreset(key)}
            >
              {p.name}
            </button>
          ))}
        </div>
      </header>

      {error && <div className="alert">{error}</div>}

      {config && (
        <section className="controls card">
          <label>
            ARPU Uplift: <strong>{fmtPct(config.cohort_pricing.arpu_uplift_pct)}</strong>
            <input
              type="range"
              min={0}
              max={0.45}
              step={0.01}
              value={config.cohort_pricing.arpu_uplift_pct}
              onChange={(e) =>
                setConfig({
                  ...config,
                  cohort_pricing: { ...config.cohort_pricing, arpu_uplift_pct: Number(e.target.value) },
                })
              }
            />
          </label>
          <label>
            Target OpEx / Rev: <strong>{fmtPct(config.operations.target_opex_pct_rev)}</strong>
            <input
              type="range"
              min={0.18}
              max={0.55}
              step={0.01}
              value={config.operations.target_opex_pct_rev}
              onChange={(e) =>
                setConfig({
                  ...config,
                  operations: { ...config.operations, target_opex_pct_rev: Number(e.target.value) },
                })
              }
            />
          </label>
          <label>
            Initial Debt: <strong>{fmtM(config.debt.initial_debt)}</strong>
            <input
              type="range"
              min={10_000_000}
              max={150_000_000}
              step={2_000_000}
              value={config.debt.initial_debt}
              onChange={(e) =>
                setConfig({
                  ...config,
                  debt: { ...config.debt, initial_debt: Number(e.target.value) },
                })
              }
            />
          </label>
          <button className="btn primary" disabled={loading} onClick={() => runSim(config)}>
            {loading ? "Simulating..." : "Run Monte Carlo"}
          </button>
        </section>
      )}

      {result && (
        <>
          <section className="kpi-grid">
            <div className="kpi card">
              <span>Base 5Y IRR</span>
              <strong>{fmtPct(result.deterministic.irr)}</strong>
              <small>
                P10–P90: {fmtPct(result.monte_carlo.irr_p10)} to {fmtPct(result.monte_carlo.irr_p90)}
              </small>
            </div>
            <div className="kpi card">
              <span>Equity MOIC</span>
              <strong>{result.deterministic.moic.toFixed(2)}x</strong>
              <small>Exit Equity: {fmtM(result.deterministic.exit_equity_value)}</small>
            </div>
            <div className="kpi card">
              <span>Ending Net Leverage</span>
              <strong>{result.deterministic.ending_net_leverage.toFixed(2)}x</strong>
              <small>Entry: {result.deterministic.entry_net_leverage.toFixed(2)}x</small>
            </div>
            <div className="kpi card">
              <span>Covenant Breach Prob</span>
              <strong>{fmtPct(result.monte_carlo.covenant_breach_probability)}</strong>
              <small>Min DSCR: {result.deterministic.min_dscr.toFixed(2)}x</small>
            </div>
          </section>

          <section className="chart-grid">
            <FanChart
              title="Net Debt / LTM EBITDA (P10 / P50 / P90)"
              series={result.monte_carlo.net_leverage_fan}
              formatValue={(v) => `${v.toFixed(1)}x`}
              threshold={config?.debt.max_net_leverage_covenant}
              color="#38bdf8"
            />
            <FanChart
              title="Quarterly EBITDA Trajectory (P10 / P50 / P90)"
              series={result.monte_carlo.ebitda_fan}
              formatValue={fmtM}
              color="#34d399"
            />
          </section>
        </>
      )}
    </div>
  );
};
