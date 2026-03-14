import ReactECharts from 'echarts-for-react';

export default function AllocationTreemap({
  data,
  onSectorClick
}: {
  data: Array<{ name: string; value: number }>;
  onSectorClick?: (sector: string) => void;
}) {
  return (
    <ReactECharts
      style={{ height: 320 }}
      onEvents={
        onSectorClick
          ? {
              click: (params: { name?: string }) => {
                if (params?.name) onSectorClick(params.name);
              }
            }
          : undefined
      }
      option={{
        series: [
          {
            type: 'treemap',
            data,
            label: { color: '#fff' }
          }
        ]
      }}
    />
  );
}
