import { useMemo, useState } from 'react';
import { useMutation } from '@tanstack/react-query';
import axios from 'axios';
import { useParams } from 'react-router-dom';
import { runDCF } from '../api/client';
import ScenarioTable from '../components/ScenarioTable';
import SensitivityHeatmap from '../components/SensitivityHeatmap';
import { Button } from '../components/ui/button';

interface DCFServerResponse {
  valuation_model_version: string;
  assumptions_hash: string;
  calculated_at: string;
  base: {
    model_type: string;
    enterprise_value: number;
    equity_value: number;
    value_per_share: number;
    terminal_value_discounted: number;
    forecast_flows_discounted: number[];
  };
  scenarios: Record<string, { value_per_share: number }>;
  sensitivity: Array<{
    growth_rate: number;
    values: Array<{ wacc: number; value_per_share: number }>;
  }>;
}

export default function ValuationPage() {
  const { symbol } = useParams();
  const ticker = (symbol || 'PETR4').toUpperCase();
  const [growth, setGrowth] = useState(5);
  const [wacc, setWacc] = useState(10);
  const [terminal, setTerminal] = useState(3);
  const [serverValuation, setServerValuation] = useState<DCFServerResponse | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const invalidAssumptions = wacc <= terminal;

  const dcfMutation = useMutation({
    mutationFn: () =>
      runDCF(ticker, {
        model_type: 'fcff',
        current_cash_flow: 100000000,
        growth_rate: growth / 100,
        terminal_growth: terminal / 100,
        discount_rate: wacc / 100,
        forecast_years: 5,
        net_debt: 50000000,
        shares_outstanding: 1000000000
      }),
    onSuccess: (data) => {
      setServerValuation(data);
      setErrorMsg(null);
    },
    onError: (err) => {
      if (axios.isAxiosError(err)) {
        const detail = (err.response?.data as { detail?: string })?.detail;
        setErrorMsg(detail || err.message);
      } else {
        setErrorMsg('Unknown error while running DCF');
      }
    }
  });

  const fallbackScenarios = useMemo(
    () => ({
      bear: { value_per_share: 18 + (growth - 5) * 0.6 - (wacc - 10) * 0.7 },
      base: { value_per_share: 22 + (growth - 5) * 0.8 - (wacc - 10) * 0.9 },
      bull: { value_per_share: 27 + (growth - 5) * 1.1 - (wacc - 10) * 1.0 }
    }),
    [growth, wacc]
  );

  const cells = useMemo(() => {
    if (serverValuation?.sensitivity?.length) {
      const out: Array<{ x: number; y: number; value: number }> = [];
      serverValuation.sensitivity.forEach((row, y) => {
        row.values.forEach((col, x) => out.push({ x, y, value: Number(col.value_per_share) }));
      });
      return out;
    }
    return [
      { x: 0, y: 0, value: fallbackScenarios.bear.value_per_share - 2 },
      { x: 1, y: 0, value: fallbackScenarios.bear.value_per_share },
      { x: 2, y: 0, value: fallbackScenarios.bear.value_per_share + 2 },
      { x: 0, y: 1, value: fallbackScenarios.base.value_per_share - 2 },
      { x: 1, y: 1, value: fallbackScenarios.base.value_per_share },
      { x: 2, y: 1, value: fallbackScenarios.base.value_per_share + 2 },
      { x: 0, y: 2, value: fallbackScenarios.bull.value_per_share - 2 },
      { x: 1, y: 2, value: fallbackScenarios.bull.value_per_share },
      { x: 2, y: 2, value: fallbackScenarios.bull.value_per_share + 2 }
    ];
  }, [serverValuation, fallbackScenarios]);

  return (
    <div className="space-y-6">
      <h2 className="text-2xl font-semibold">Valuation Workbench: {ticker}</h2>
      <div className="rounded-xl border border-slate-800 bg-panel p-4 text-sm text-muted">
        Run DCF and view the full server result here on-page: base valuation, bear/base/bull scenarios, sensitivity grid, assumptions hash and calculation timestamp.
      </div>
      <div className="grid grid-cols-3 gap-4 rounded-xl border border-slate-800 bg-panel p-4">
        <label className="text-sm text-muted">Growth {growth}%
          <input type="range" min="0" max="15" value={growth} onChange={(e) => setGrowth(Number(e.target.value))} className="w-full" />
        </label>
        <label className="text-sm text-muted">WACC {wacc}%
          <input type="range" min="6" max="20" value={wacc} onChange={(e) => setWacc(Number(e.target.value))} className="w-full" />
        </label>
        <label className="text-sm text-muted">Terminal {terminal}%
          <input type="range" min="1" max="6" value={terminal} onChange={(e) => setTerminal(Number(e.target.value))} className="w-full" />
        </label>
      </div>
      <div className="flex items-center gap-3">
        <Button onClick={() => dcfMutation.mutate()} disabled={dcfMutation.isPending || invalidAssumptions}>
          {dcfMutation.isPending ? 'Running DCF...' : 'Run DCF on Page'}
        </Button>
        {serverValuation ? <span className="text-sm text-muted">Model: {serverValuation.valuation_model_version}</span> : null}
        {invalidAssumptions ? <span className="text-xs text-amber-300">WACC must be greater than Terminal growth.</span> : null}
      </div>
      {dcfMutation.isError ? (
        <div className="rounded-lg border border-rose-700/50 bg-rose-950/30 px-3 py-2 text-sm text-rose-300">
          Failed to run DCF: {errorMsg || 'Check permissions/login and assumptions.'}
        </div>
      ) : null}
      {serverValuation ? (
        <div className="grid grid-cols-2 gap-4 rounded-xl border border-slate-800 bg-panel p-4 md:grid-cols-4">
          <div>
            <p className="text-xs text-muted">Base Value / Share</p>
            <p className="text-lg font-semibold">{serverValuation.base.value_per_share.toFixed(2)} BRL</p>
          </div>
          <div>
            <p className="text-xs text-muted">Enterprise Value</p>
            <p className="text-lg font-semibold">{(serverValuation.base.enterprise_value / 1_000_000_000).toFixed(2)}B</p>
          </div>
          <div>
            <p className="text-xs text-muted">Equity Value</p>
            <p className="text-lg font-semibold">{(serverValuation.base.equity_value / 1_000_000_000).toFixed(2)}B</p>
          </div>
          <div>
            <p className="text-xs text-muted">Calculated At</p>
            <p className="text-sm font-medium">{new Date(serverValuation.calculated_at).toLocaleString()}</p>
          </div>
          <div className="col-span-2 md:col-span-4">
            <p className="text-xs text-muted">Assumptions Hash</p>
            <p className="font-mono text-xs text-slate-300 break-all">{serverValuation.assumptions_hash}</p>
          </div>
        </div>
      ) : null}
      <div className="grid grid-cols-2 gap-6">
        <ScenarioTable scenarios={serverValuation?.scenarios || fallbackScenarios} />
        <div className="rounded-xl border border-slate-800 bg-panel p-4">
          <SensitivityHeatmap cells={cells} />
        </div>
      </div>
    </div>
  );
}
