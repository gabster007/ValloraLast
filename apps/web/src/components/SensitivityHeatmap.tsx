import ReactECharts from 'echarts-for-react';

interface HeatmapCell {
  x: number;
  y: number;
  value: number;
}

export default function SensitivityHeatmap({ cells }: { cells: HeatmapCell[] }) {
  return (
    <ReactECharts
      style={{ height: 320 }}
      option={{
        tooltip: { position: 'top' },
        xAxis: { type: 'category', data: ['WACC-1%', 'WACC', 'WACC+1%'] },
        yAxis: { type: 'category', data: ['Growth-1%', 'Growth', 'Growth+1%'] },
        visualMap: {
          min: Math.min(...cells.map((c) => c.value)),
          max: Math.max(...cells.map((c) => c.value)),
          calculable: true,
          orient: 'horizontal',
          left: 'center',
          bottom: 0
        },
        series: [
          {
            type: 'heatmap',
            data: cells.map((c) => [c.x, c.y, c.value]),
            label: { show: true }
          }
        ]
      }}
    />
  );
}
