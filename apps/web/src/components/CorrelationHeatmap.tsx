import ReactECharts from 'echarts-for-react';

export default function CorrelationHeatmap({ title, matrix }: { title: string; matrix: Record<string, Record<string, number>> }) {
  const labels = Object.keys(matrix || {});
  const data: Array<[number, number, number]> = [];
  labels.forEach((r, i) => {
    labels.forEach((c, j) => {
      data.push([j, i, Number(matrix[r]?.[c] ?? 0)]);
    });
  });
  return (
    <ReactECharts
      style={{ height: 320 }}
      option={{
        backgroundColor: 'transparent',
        title: { text: title, textStyle: { color: '#e2e8f0' } },
        tooltip: { position: 'top' },
        xAxis: { type: 'category', data: labels, axisLabel: { color: '#94a3b8' } },
        yAxis: { type: 'category', data: labels, axisLabel: { color: '#94a3b8' } },
        visualMap: { min: -1, max: 1, calculable: true, orient: 'horizontal', left: 'center', bottom: 0, textStyle: { color: '#94a3b8' } },
        series: [{
          type: 'heatmap',
          data,
          label: { show: true, formatter: (p: { value: [number, number, number] }) => p.value[2].toFixed(2), color: '#fff', fontSize: 10 },
          emphasis: { itemStyle: { shadowBlur: 10, shadowColor: 'rgba(0,0,0,0.5)' } }
        }],
        grid: { top: 40, left: 60, right: 20, bottom: 48 }
      }}
    />
  );
}
