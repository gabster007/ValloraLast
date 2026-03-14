export interface StatementRow {
  line_code: string;
  line_name: string;
  value: number;
  currency: string;
}

export default function StatementTable({ rows }: { rows: StatementRow[] }) {
  return (
    <div className="overflow-x-auto rounded-xl border border-slate-800 bg-panel">
      <table className="min-w-full text-sm">
        <thead className="border-b border-slate-800 text-left text-muted">
          <tr>
            <th className="px-4 py-3">Code</th>
            <th className="px-4 py-3">Account</th>
            <th className="px-4 py-3">Value</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((row) => (
            <tr key={`${row.line_code}-${row.line_name}`} className="border-b border-slate-900">
              <td className="px-4 py-3">{row.line_code}</td>
              <td className="px-4 py-3">{row.line_name}</td>
              <td className="px-4 py-3">{row.value.toLocaleString('en-US')} {row.currency}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
