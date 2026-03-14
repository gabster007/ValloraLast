import ReactECharts from 'echarts-for-react';

interface CompetitionChartProps {
  title: string;
  series: Array<{ user_id: string; user_label?: string; points: Array<{ date: string; return_percent: number }> }>;
}

export default function CompetitionChart({ title, series }: CompetitionChartProps) {
  const xAxis = Array.from(new Set(series.flatMap((s) => s.points.map((p) => p.date)))).sort();
  return (
    <ReactECharts
      style={{ height: 340 }}
      option={{
        backgroundColor: 'transparent',
        title: { text: title, textStyle: { color: '#e2e8f0' } },
        tooltip: { trigger: 'axis' },
        legend: { textStyle: { color: '#94a3b8' } },
        xAxis: { type: 'category', data: xAxis, axisLabel: { color: '#94a3b8' } },
        yAxis: { type: 'value', axisLabel: { color: '#94a3b8', formatter: '{value}%' } },
        series: series.map((s) => ({
          type: 'line',
          name: s.user_label || s.user_id.slice(0, 8),
          smooth: true,
          data: xAxis.map((d) => {
            const point = s.points.find((p) => p.date === d);
            return point ? point.return_percent : null;
          })
        }))
      }}
    />
  );
}
