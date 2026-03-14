import { useEffect, useMemo, useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import AllocationTreemap from '../components/AllocationTreemap';
import MetricCard from '../components/MetricCard';
import ReturnComparisonChart from '../components/ReturnComparisonChart';
import { getWalletPerformance, listWallets } from '../api/client';

type Wallet = { id: string; name: string };
type DashboardPerf = {
  market_value_total: number;
  pnl_percent: number;
  max_drawdown_percent: number | null;
  positions: Array<{ symbol: string }>;
  portfolio_series: Array<{ date: string; value: number; return_percent: number }>;
  benchmark_series: Array<{ date: string; value: number; return_percent: number }>;
  cdi_series: Array<{ date: string; value: number; return_percent: number }>;
  sector_allocation: Array<{ sector: string; weight_percent: number }>;
  ticker_allocation: Array<{ symbol: string; sector?: string; weight_percent: number }>;
};

export default function DashboardPage() {
  const walletsQuery = useQuery({ queryKey: ['wallets'], queryFn: () => listWallets(), retry: 0 });
  const wallets = useMemo(() => (((walletsQuery.data?.items || []) as Wallet[]) || []), [walletsQuery.data]);
  const [selectedWalletId, setSelectedWalletId] = useState('');
  const [selectedSector, setSelectedSector] = useState('');

  useEffect(() => {
    if (!selectedWalletId && wallets.length) setSelectedWalletId(wallets[0].id);
  }, [selectedWalletId, wallets]);

  const selectedWallet = wallets.find((w) => w.id === selectedWalletId) || wallets[0];

  const perfQuery = useQuery({
    queryKey: ['dashboard-wallet-performance', selectedWallet?.id],
    queryFn: () => (selectedWallet ? getWalletPerformance(selectedWallet.id, '1y', '^BVSP') : Promise.resolve(null)),
    enabled: !!selectedWallet,
    retry: 0
  });

  const perf = perfQuery.data as DashboardPerf | null;

  const chartSeries = useMemo(() => {
    if (!perf) return [];
    return [
      { name: 'Portfolio', points: perf.portfolio_series || [] },
      { name: 'IBOV', points: perf.benchmark_series || [] },
      { name: 'CDI', points: perf.cdi_series || [] }
    ];
  }, [perf]);

  const sectorData = useMemo(() => {
    if (!perf?.sector_allocation) return [];
    return perf.sector_allocation.map((s) => ({ name: String(s.sector), value: Number(s.weight_percent) }));
  }, [perf]);

  const sectorTickers = useMemo(() => {
    if (!selectedSector || !perf?.ticker_allocation) return [];
    return perf.ticker_allocation.filter((t) => String((t as { sector?: string }).sector || 'Other') === selectedSector);
  }, [perf, selectedSector]);

  return (
    <div className="space-y-6">
      <h2 className="text-2xl font-semibold">Dashboard</h2>
      <div className="rounded-xl border border-slate-800 bg-panel p-3">
        <label className="text-xs text-muted">Wallet</label>
        <select value={selectedWallet?.id || ''} onChange={(e) => setSelectedWalletId(e.target.value)} className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-sm md:w-80">
          {wallets.map((w) => (
            <option key={w.id} value={w.id}>{w.name}</option>
          ))}
        </select>
      </div>
      <div className="grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-4">
        <MetricCard label="Portfolio Value" value={perf ? `R$ ${perf.market_value_total.toFixed(2)}` : '-'} change={selectedWallet ? selectedWallet.name : 'No wallet'} />
        <MetricCard label="P/L Return" value={perf ? `${perf.pnl_percent.toFixed(2)}%` : '-'} change="Since inception" />
        <MetricCard label="Max Drawdown" value={perf?.max_drawdown_percent != null ? `${perf.max_drawdown_percent.toFixed(2)}%` : '-'} change="Observed period" />
        <MetricCard label="Wallet Positions" value={`${perf?.positions?.length || 0}`} />
      </div>
      <div className="grid grid-cols-1 gap-6 xl:grid-cols-2">
        <div className="rounded-xl border border-slate-800 bg-panel p-3">
          {perfQuery.isLoading ? <div className="p-4 text-sm text-muted">Loading chart...</div> : null}
          {!perfQuery.isLoading && chartSeries.length ? <ReturnComparisonChart title="Portfolio Performance vs IBOV vs CDI" series={chartSeries} /> : null}
          {!perfQuery.isLoading && !chartSeries.length ? <div className="p-4 text-sm text-muted">Create a wallet to see dashboard performance.</div> : null}
        </div>
        <div className="rounded-xl border border-slate-800 bg-panel p-3">
          {perfQuery.isLoading ? <div className="p-4 text-sm text-muted">Loading allocation...</div> : null}
          {!perfQuery.isLoading && sectorData.length ? <AllocationTreemap data={sectorData} onSectorClick={setSelectedSector} /> : null}
          {!perfQuery.isLoading && !sectorData.length ? <div className="p-4 text-sm text-muted">No sector allocation available.</div> : null}
        </div>
      </div>
      {selectedSector ? (
        <div className="rounded-xl border border-slate-800 bg-panel p-4">
          <h3 className="mb-2 text-sm font-medium">Sector: {selectedSector}</h3>
          {sectorTickers.length ? (
            <div className="grid grid-cols-2 gap-2 text-sm md:grid-cols-4">
              {sectorTickers.map((t) => (
                <div key={String(t.symbol)} className="rounded border border-slate-800 p-2">
                  <div className="font-medium">{String(t.symbol)}</div>
                  <div className="text-xs text-muted">{Number(t.weight_percent).toFixed(2)}%</div>
                </div>
              ))}
            </div>
          ) : (
            <p className="text-sm text-muted">No tickers for selected sector.</p>
          )}
        </div>
      ) : null}
    </div>
  );
}
