import ReactECharts from 'echarts-for-react';

interface PriceChartProps {
  title: string;
  points: Array<{ date: string; value: number }>;
  height?: number;
}

export default function PriceChart({ title, points, height = 320 }: PriceChartProps) {
  return (
    <ReactECharts
      style={{ height }}
      option={{
        backgroundColor: 'transparent',
        title: { text: title, textStyle: { color: '#e2e8f0', fontSize: height < 180 ? 12 : 16 } },
        tooltip: { trigger: 'axis', axisPointer: { type: 'cross' } },
        toolbox: {
          right: 8,
          feature: {
            dataZoom: { yAxisIndex: 'none' },
            restore: {},
            saveAsImage: {}
          },
          iconStyle: { borderColor: '#94a3b8' }
        },
        dataZoom: [{ type: 'inside' }, { type: 'slider', height: 18, bottom: 4 }],
        xAxis: { type: 'category', data: points.map((p) => p.date), axisLabel: { color: '#94a3b8', hideOverlap: true } },
        yAxis: { type: 'value', axisLabel: { color: '#94a3b8' }, scale: true },
        series: [{ type: 'line', smooth: true, showSymbol: false, data: points.map((p) => p.value), areaStyle: {}, lineStyle: { color: '#38bdf8' } }],
        grid: { top: 42, left: 45, right: 20, bottom: 40 }
      }}
    />
  );
}
