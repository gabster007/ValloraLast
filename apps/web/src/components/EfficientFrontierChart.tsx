import ReactECharts from 'echarts-for-react';

export default function EfficientFrontierChart({
  points,
  frontierLine = [],
  optimal = null
}: {
  points: Array<{ risk: number; return: number; sharpe: number }>;
  frontierLine?: Array<{ risk: number; return: number; sharpe?: number }>;
  optimal?: { risk: number; return: number; sharpe: number } | null;
}) {
  return (
    <ReactECharts
      style={{ height: 320 }}
      option={{
        backgroundColor: 'transparent',
        title: { text: 'Efficient Frontier', textStyle: { color: '#e2e8f0' } },
        tooltip: {
          trigger: 'item',
          formatter: (p: { value: [number, number, number] }) => `Risk: ${p.value[0].toFixed(2)}%<br/>Return: ${p.value[1].toFixed(2)}%<br/>Sharpe: ${p.value[2].toFixed(2)}`
        },
        xAxis: { name: 'Risk %', type: 'value', axisLabel: { color: '#94a3b8' } },
        yAxis: { name: 'Return %', type: 'value', axisLabel: { color: '#94a3b8' } },
        series: [
          {
            type: 'scatter',
            symbolSize: 6,
            itemStyle: { color: '#38bdf8' },
            data: points.map((p) => [p.risk, p.return, p.sharpe])
          },
          {
            type: 'line',
            smooth: true,
            showSymbol: false,
            lineStyle: { color: '#f59e0b', width: 2 },
            data: frontierLine.map((p) => [p.risk, p.return])
          },
          {
            type: 'scatter',
            symbolSize: 15,
            itemStyle: { color: '#22c55e' },
            data: optimal ? [[optimal.risk, optimal.return, optimal.sharpe]] : []
          }
        ],
        grid: { top: 40, left: 50, right: 20, bottom: 40 }
      }}
    />
  );
}
