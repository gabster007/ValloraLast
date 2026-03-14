import ReactECharts from 'echarts-for-react';

interface Series {
  name: string;
  points: Array<{ date: string; return_percent: number }>;
}

export default function ReturnComparisonChart({ title, series }: { title: string; series: Series[] }) {
  const dates = Array.from(new Set(series.flatMap((s) => s.points.map((p) => p.date)))).sort();
  return (
    <ReactECharts
      style={{ height: 340 }}
      option={{
        backgroundColor: 'transparent',
        title: { text: title, textStyle: { color: '#e2e8f0' } },
        tooltip: { trigger: 'axis', axisPointer: { type: 'cross' } },
        legend: { textStyle: { color: '#94a3b8' } },
        xAxis: { type: 'category', data: dates, axisLabel: { color: '#94a3b8', hideOverlap: true } },
        yAxis: { type: 'value', axisLabel: { color: '#94a3b8', formatter: '{value}%' } },
        dataZoom: [{ type: 'inside' }, { type: 'slider', height: 18, bottom: 4 }],
        series: series.map((s) => ({
          type: 'line',
          name: s.name,
          smooth: true,
          showSymbol: false,
          data: dates.map((d) => {
            const p = s.points.find((x) => x.date === d);
            return p ? p.return_percent : null;
          })
        })),
        grid: { top: 48, left: 45, right: 20, bottom: 42 }
      }}
    />
  );
}
