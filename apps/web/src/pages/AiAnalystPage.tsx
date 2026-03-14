import { useMemo, useState } from 'react';
import { useMutation } from '@tanstack/react-query';
import ReactECharts from 'echarts-for-react';
import { runAiAnalyst } from '../api/client';

const defaultQuestion = `Gerar relatório completo com:
- Market & Industry Summary
- Fundamental & Technical Analysis
- Investment & Trading Strategy
- Executive Summary em português
- Fair value chart (DCF, Graham, DDM) versus preço de mercado
Usar apenas dados locais da base Vallora.`;

export default function AiAnalystPage() {
  const [symbol, setSymbol] = useState('PETR4');
  const [fiscalYear, setFiscalYear] = useState(2024);
  const [question, setQuestion] = useState(defaultQuestion);

  const query = useMutation({
    mutationFn: () =>
      runAiAnalyst({
        symbol: symbol.toUpperCase(),
        fiscal_year: fiscalYear,
        question,
        local_only: true,
        language: 'pt-BR',
      }),
  });

  const chartOption = useMemo(() => {
    const points = query.data?.chart.price_points || [];
    const fair = query.data?.chart.fair_value_lines;
    const dates = points.map((p) => p.date);
    const prices = points.map((p) => p.price);
    const constantLine = (value: number | null | undefined) => dates.map(() => (value == null ? null : value));
    return {
      tooltip: { trigger: 'axis' },
      legend: { textStyle: { color: '#cbd5e1' } },
      grid: { left: 50, right: 20, top: 24, bottom: 40 },
      xAxis: { type: 'category', data: dates, axisLabel: { color: '#94a3b8' } },
      yAxis: { type: 'value', axisLabel: { color: '#94a3b8' } },
      series: [
        { name: 'Preço Mercado', type: 'line', data: prices, smooth: true, lineStyle: { width: 2, color: '#38bdf8' } },
        { name: 'DCF', type: 'line', data: constantLine(fair?.dcf), lineStyle: { type: 'dashed', color: '#f59e0b' } },
        { name: 'Graham', type: 'line', data: constantLine(fair?.graham), lineStyle: { type: 'dashed', color: '#22c55e' } },
        { name: 'DDM', type: 'line', data: constantLine(fair?.ddm), lineStyle: { type: 'dashed', color: '#a78bfa' } },
      ],
    };
  }, [query.data]);

  return (
    <div className="space-y-5">
      <h2 className="text-2xl font-semibold">AI Analyst</h2>
      <div className="rounded-xl border border-slate-800 bg-panel p-4 text-sm">
        <p className="mb-2 text-muted">
          Este agente usa sua API e sua base local da Vallora. Se faltar dado local, ele declara explicitamente.
        </p>
        <div className="grid grid-cols-1 gap-3 md:grid-cols-3">
          <input value={symbol} onChange={(e) => setSymbol(e.target.value.toUpperCase())} className="rounded-lg border border-slate-700 bg-slate-900 px-3 py-2" placeholder="Ticker (ex: PETR4)" />
          <input type="number" value={fiscalYear} onChange={(e) => setFiscalYear(Number(e.target.value))} className="rounded-lg border border-slate-700 bg-slate-900 px-3 py-2" min={2010} max={2100} />
          <button type="button" onClick={() => query.mutate()} disabled={query.isPending} className="rounded-lg border border-slate-700 px-3 py-2 text-sm">
            {query.isPending ? 'Gerando relatório...' : 'Gerar relatório AI'}
          </button>
        </div>
        <textarea value={question} onChange={(e) => setQuestion(e.target.value)} className="mt-3 h-40 w-full rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-sm" />
      </div>

      {query.isError ? (
        <div className="rounded-lg border border-rose-700/40 bg-rose-950/20 p-3 text-sm text-rose-300">
          Falha ao gerar relatório AI. Verifique autenticação e `OPENAI_API_KEY` no backend.
        </div>
      ) : null}

      {query.data ? (
        <>
          <div className="rounded-xl border border-slate-800 bg-panel p-4 text-xs">
            <p><strong>Policy:</strong> {query.data.source_policy.note}</p>
            <p>Local only: {String(query.data.source_policy.local_only_enforced)} | Local data: {String(query.data.source_policy.used_local_data)} | External data: {String(query.data.source_policy.used_external_data)}</p>
          </div>
          <div className="rounded-xl border border-slate-800 bg-panel p-4">
            <h3 className="mb-2 text-sm font-medium">Fair Value vs Market Price</h3>
            <ReactECharts style={{ height: 360 }} option={chartOption} />
          </div>
          <div className="rounded-xl border border-slate-800 bg-panel p-4">
            <h3 className="mb-2 text-sm font-medium">Investment Report</h3>
            <div className="prose prose-invert max-w-none" dangerouslySetInnerHTML={{ __html: query.data.report_html }} />
          </div>
        </>
      ) : null}
    </div>
  );
}
