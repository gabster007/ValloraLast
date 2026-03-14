import ReactECharts from 'echarts-for-react';

export default function DonutChart({ title, data }: { title: string; data: Array<{ name: string; value: number }> }) {
  return (
    <ReactECharts
      style={{ height: 320 }}
      option={{
        backgroundColor: 'transparent',
        title: { text: title, textStyle: { color: '#e2e8f0', fontSize: 14 }, left: 'center' },
        tooltip: { trigger: 'item' },
        legend: { orient: 'vertical', right: 8, top: 'middle', textStyle: { color: '#94a3b8' } },
        series: [
          {
            type: 'pie',
            radius: ['46%', '72%'],
            center: ['38%', '55%'],
            itemStyle: { borderColor: '#0b1220', borderWidth: 2 },
            label: { color: '#cbd5e1', formatter: '{b}: {d}%' },
            data
          }
        ]
      }}
    />
  );
}
