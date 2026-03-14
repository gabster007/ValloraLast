interface MetricCardProps {
  label: string;
  value: string;
  change?: string;
}

export default function MetricCard({ label, value, change }: MetricCardProps) {
  return (
    <div className="rounded-xl border border-slate-800 bg-panel p-4">
      <div className="text-xs uppercase tracking-wide text-muted">{label}</div>
      <div className="mt-2 text-2xl font-semibold">{value}</div>
      {change ? <div className="mt-2 text-sm text-success">{change}</div> : null}
    </div>
  );
}
