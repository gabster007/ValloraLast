export default function ScenarioTable({ scenarios }: { scenarios: Record<string, { value_per_share: number }> }) {
  return (
    <div className="rounded-xl border border-slate-800 bg-panel p-4">
      <h3 className="mb-4 text-sm font-semibold text-muted">DCF Scenarios</h3>
      <div className="space-y-2 text-sm">
        {Object.entries(scenarios).map(([name, data]) => (
          <div key={name} className="flex items-center justify-between rounded border border-slate-800 px-3 py-2">
            <span className="capitalize">{name}</span>
            <span>{data.value_per_share.toFixed(2)} BRL</span>
          </div>
        ))}
      </div>
    </div>
  );
}
