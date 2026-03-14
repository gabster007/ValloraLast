import { useMemo, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Link } from 'react-router-dom';
import { addWatchlistSymbol, createWatchlist, listCompanies, listWatchlists, removeWatchlistSymbol, runScreener } from '../api/client';

type CompanyRow = { symbol_root: string; legal_name: string; market: string };
type Watchlist = { id: string; name: string; symbols: string[]; created_at: string };

export default function WatchlistPage() {
  const queryClient = useQueryClient();
  const [search, setSearch] = useState('');
  const [cursor, setCursor] = useState<string | undefined>(undefined);
  const [watchlistName, setWatchlistName] = useState('My Watchlist');
  const [newSymbol, setNewSymbol] = useState('PETR4');
  const [minRoe, setMinRoe] = useState(10);
  const [maxRoe, setMaxRoe] = useState<number | ''>('');
  const [minPb, setMinPb] = useState<number | ''>('');
  const [maxPb, setMaxPb] = useState<number | ''>('');
  const [minPe, setMinPe] = useState<number | ''>('');
  const [maxPe, setMaxPe] = useState<number | ''>('');
  const [minDy, setMinDy] = useState<number | ''>('');
  const [sectorFilter, setSectorFilter] = useState('');
  const [marketFilter, setMarketFilter] = useState('');

  const companiesQuery = useQuery({
    queryKey: ['companies', 'watchlist', search, cursor, sectorFilter, marketFilter],
    queryFn: () => listCompanies(cursor, 120, search || undefined, sectorFilter || undefined, marketFilter || undefined),
    retry: 0
  });
  const sectorsQuery = useQuery({
    queryKey: ['company-sectors'],
    queryFn: () => listCompanies(undefined, 500),
    retry: 0
  });
  const watchlistsQuery = useQuery({
    queryKey: ['watchlists'],
    queryFn: () => listWatchlists(),
    retry: 0
  });
  const screenerQuery = useQuery({
    queryKey: ['screener', minRoe, maxRoe, minPb, maxPb, minPe, maxPe, minDy, sectorFilter],
    queryFn: () =>
      runScreener(2024, {
        min_roe: minRoe,
        max_roe: maxRoe === '' ? undefined : Number(maxRoe),
        min_pb: minPb === '' ? undefined : Number(minPb),
        max_pb: maxPb === '' ? undefined : Number(maxPb),
        min_pe: minPe === '' ? undefined : Number(minPe),
        max_pe: maxPe === '' ? undefined : Number(maxPe),
        min_dividend_yield: minDy === '' ? undefined : Number(minDy),
        sector: sectorFilter || undefined,
        limit: 20
      }),
    retry: 0
  });

  const rows = useMemo(() => (companiesQuery.data?.items || []) as CompanyRow[], [companiesQuery.data]);
  const sectors = useMemo(() => {
    const items = (sectorsQuery.data?.items || []) as Array<Record<string, unknown>>;
    return Array.from(new Set(items.map((i) => String(i.sector || '').trim()).filter(Boolean))).sort((a, b) => a.localeCompare(b));
  }, [sectorsQuery.data]);
  const watchlists = (watchlistsQuery.data || []) as Watchlist[];
  const selectedWatchlist = watchlists[0];

  const createWatchlistMutation = useMutation({
    mutationFn: () => createWatchlist(watchlistName),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ['watchlists'] })
  });
  const addSymbolMutation = useMutation({
    mutationFn: () => (selectedWatchlist ? addWatchlistSymbol(selectedWatchlist.id, newSymbol) : Promise.resolve(null)),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ['watchlists'] })
  });
  const removeSymbolMutation = useMutation({
    mutationFn: ({ watchlistId, symbol }: { watchlistId: string; symbol: string }) => removeWatchlistSymbol(watchlistId, symbol),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ['watchlists'] })
  });

  return (
    <div className="space-y-6">
      <h2 className="text-2xl font-semibold">Watchlist & Screener</h2>
      <div className="grid grid-cols-2 gap-4 rounded-xl border border-slate-800 bg-panel p-4">
        <div className="space-y-2">
          <h3 className="text-sm font-medium">Create Watchlist</h3>
          <input value={watchlistName} onChange={(e) => setWatchlistName(e.target.value)} className="w-full rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-sm" />
          <button type="button" onClick={() => createWatchlistMutation.mutate()} className="rounded-lg border border-slate-700 px-3 py-2 text-sm">
            Create
          </button>
          {selectedWatchlist ? (
            <>
              <h4 className="mt-3 text-sm font-medium">{selectedWatchlist.name}</h4>
              <div className="flex gap-2">
                <input value={newSymbol} onChange={(e) => setNewSymbol(e.target.value.toUpperCase())} className="w-full rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-sm" />
                <button type="button" onClick={() => addSymbolMutation.mutate()} className="rounded-lg border border-slate-700 px-3 py-2 text-sm">Add</button>
              </div>
              <div className="space-y-1">
                {selectedWatchlist.symbols.map((s) => (
                  <div key={s} className="flex items-center justify-between rounded border border-slate-800 px-2 py-1 text-xs">
                    <span>{s}</span>
                    <button type="button" onClick={() => removeSymbolMutation.mutate({ watchlistId: selectedWatchlist.id, symbol: s })} className="text-rose-300">
                      Remove
                    </button>
                  </div>
                ))}
              </div>
            </>
          ) : null}
        </div>
        <div className="space-y-2">
          <h3 className="text-sm font-medium">Screener (ROE)</h3>
          <div className="grid grid-cols-2 gap-2">
            <input type="number" value={minRoe} onChange={(e) => setMinRoe(Number(e.target.value))} placeholder="Min ROE %" className="w-full rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-sm" />
            <input type="number" value={maxRoe} onChange={(e) => setMaxRoe(e.target.value === '' ? '' : Number(e.target.value))} placeholder="Max ROE %" className="w-full rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-sm" />
            <input type="number" value={minPe} onChange={(e) => setMinPe(e.target.value === '' ? '' : Number(e.target.value))} placeholder="Min P/E" className="w-full rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-sm" />
            <input type="number" value={maxPe} onChange={(e) => setMaxPe(e.target.value === '' ? '' : Number(e.target.value))} placeholder="Max P/E" className="w-full rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-sm" />
            <input type="number" value={minPb} onChange={(e) => setMinPb(e.target.value === '' ? '' : Number(e.target.value))} placeholder="Min P/B" className="w-full rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-sm" />
            <input type="number" value={maxPb} onChange={(e) => setMaxPb(e.target.value === '' ? '' : Number(e.target.value))} placeholder="Max P/B" className="w-full rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-sm" />
            <input type="number" value={minDy} onChange={(e) => setMinDy(e.target.value === '' ? '' : Number(e.target.value))} placeholder="Min DY %" className="w-full rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-sm" />
            <select value={sectorFilter} onChange={(e) => setSectorFilter(e.target.value)} className="w-full rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-sm">
              <option value="">All sectors</option>
              {sectors.map((s) => (<option key={s} value={s}>{s}</option>))}
            </select>
          </div>
          <div className="max-h-64 overflow-auto rounded border border-slate-800 p-2 text-xs">
            {((screenerQuery.data?.items || []) as Array<Record<string, unknown>>).map((r) => (
              <div key={String(r.symbol)} className="flex items-center justify-between border-b border-slate-900 py-1">
                <span>{String(r.symbol)} - {String(r.company_name)}</span>
                <span>ROE {r.roe != null ? Number(r.roe).toFixed(2) : 'N/A'}</span>
              </div>
            ))}
          </div>
        </div>
      </div>

      <p className="text-sm text-muted">Universe search for analysis and valuation pages.</p>
      <div className="flex items-center gap-3">
        <input
          value={search}
          onChange={(e) => {
            setCursor(undefined);
            setSearch(e.target.value);
          }}
          placeholder="Search symbol or company..."
          className="w-full max-w-lg rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-sm"
        />
        <select value={sectorFilter} onChange={(e) => { setCursor(undefined); setSectorFilter(e.target.value); }} className="rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-sm">
          <option value="">All sectors</option>
          {sectors.map((s) => (<option key={s} value={s}>{s}</option>))}
        </select>
        <select value={marketFilter} onChange={(e) => { setCursor(undefined); setMarketFilter(e.target.value); }} className="rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-sm">
          <option value="">All markets</option>
          <option value="B3">B3</option>
          <option value="BOLSA">BOLSA</option>
          <option value="BALCAO">BALCAO</option>
        </select>
      </div>
      <div className="rounded-xl border border-slate-800 bg-panel">
        <table className="min-w-full text-sm">
          <thead className="border-b border-slate-800 text-left text-muted">
            <tr>
              <th className="px-4 py-3">Symbol</th>
              <th className="px-4 py-3">Company</th>
              <th className="px-4 py-3">Market</th>
              <th className="px-4 py-3">Actions</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((row) => (
              <tr key={row.symbol_root} className="border-b border-slate-900">
                <td className="px-4 py-3 font-medium">{row.symbol_root}</td>
                <td className="px-4 py-3">{row.legal_name}</td>
                <td className="px-4 py-3">{row.market}</td>
                <td className="px-4 py-3">
                  <div className="flex gap-3">
                    <Link className="text-accent hover:underline" to={`/company/${row.symbol_root}`}>Analysis</Link>
                    <Link className="text-success hover:underline" to={`/valuation/${row.symbol_root}`}>DCF</Link>
                  </div>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <div className="flex gap-3">
        <button
          type="button"
          disabled={!companiesQuery.data?.next_cursor}
          onClick={() => setCursor(companiesQuery.data?.next_cursor || undefined)}
          className="rounded-lg border border-slate-700 px-3 py-2 text-sm disabled:opacity-50"
        >
          Next Page
        </button>
      </div>
    </div>
  );
}
