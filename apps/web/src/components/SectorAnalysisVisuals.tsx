import ReactECharts from 'echarts-for-react';

type MetricRow = {
  key: string;
  label: string;
  unit: 'percent' | 'ratio' | 'currency';
  company_value: number | null;
  sector_median: number | null;
  z_score?: number | null;
};

type Category = {
  name: string;
  metrics: MetricRow[];
};

function wrapLabel(text: string, chunk = 16): string {
  const clean = String(text || '').trim();
  if (!clean) return '';
  const words = clean.split(/\s+/);
  const lines: string[] = [];
  let line = '';
  for (const w of words) {
    const next = line ? `${line} ${w}` : w;
    if (next.length <= chunk) {
      line = next;
    } else {
      if (line) lines.push(line);
      line = w;
    }
  }
  if (line) lines.push(line);
  return lines.slice(0, 3).join('\n');
}

export default function SectorAnalysisVisuals({ categories }: { categories: Category[] }) {
  const categoryBars = categories.map((cat) => {
    const companyValues = cat.metrics.map((m) => (m.company_value == null ? 0 : Number(m.company_value)));
    const sectorValues = cat.metrics.map((m) => (m.sector_median == null ? 0 : Number(m.sector_median)));
    const labels = cat.metrics.map((m) => m.label);
    return {
      name: cat.name,
      labels,
      companyValues,
      sectorValues,
    };
  });

  return (
    <div className="rounded-xl border border-slate-800 bg-panel p-3">
      <h4 className="mb-2 text-base font-semibold">Categoria: Empresa vs Mediana Setor</h4>
      <div className="space-y-3">
        {categoryBars.map((b) => (
          <div key={b.name} className="rounded-lg border border-slate-800 bg-slate-950/40 p-2">
            <p className="mb-2 text-sm text-muted">{b.name}</p>
            <ReactECharts
              style={{ height: 280 }}
              option={{
                grid: { left: 56, right: 18, top: 30, bottom: 66 },
                tooltip: { trigger: 'axis' },
                xAxis: {
                  type: 'category',
                  data: b.labels.map((l) => wrapLabel(l)),
                  axisLabel: { color: '#cbd5e1', fontSize: 12, interval: 0, rotate: 22, lineHeight: 14 },
                },
                yAxis: { type: 'value', axisLabel: { color: '#cbd5e1', fontSize: 12 } },
                legend: { data: ['Empresa', 'Setor'], textStyle: { color: '#e2e8f0', fontSize: 12 }, top: 0, right: 4 },
                series: [
                  { name: 'Empresa', type: 'bar', data: b.companyValues, itemStyle: { color: '#f59e0b' }, barMaxWidth: 24 },
                  { name: 'Setor', type: 'bar', data: b.sectorValues, itemStyle: { color: '#38bdf8' }, barMaxWidth: 24 },
                ],
              }}
            />
          </div>
        ))}
      </div>
    </div>
  );
}
