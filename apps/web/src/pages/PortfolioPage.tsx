import { useEffect, useMemo, useState } from 'react';
import { useMutation, useQueries, useQuery, useQueryClient } from '@tanstack/react-query';
import { addPosition, createWallet, deletePosition, deleteWallet, getWalletPerformance, listWallets } from '../api/client';
import CorrelationHeatmap from '../components/CorrelationHeatmap';
import DonutChart from '../components/DonutChart';
import EfficientFrontierChart from '../components/EfficientFrontierChart';
import PriceChart from '../components/PriceChart';
import ReturnComparisonChart from '../components/ReturnComparisonChart';

type Position = { id: string; symbol: string; quantity: number; avg_cost: number; opened_at: string };
type Wallet = { id: string; name: string; base_currency: string; positions: Position[] };

type WalletPerf = {
  wallet_id: string;
  invested_total: number;
  market_value_total: number;
  pnl_total: number;
  pnl_percent: number;
  benchmark_symbol: string;
  benchmark_series: Array<{ date: string; value: number; return_percent: number }>;
  cdi_series: Array<{ date: string; value: number; return_percent: number }>;
  portfolio_series: Array<{ date: string; value: number; return_percent: number }>;
  asset_series: Record<string, Array<{ date: string; value: number; return_percent: number }>>;
  correlation_matrix: Record<string, Record<string, number>>;
  sector_correlation_matrix: Record<string, Record<string, number>>;
  rebalance_suggestions: Array<{ symbol: string; action: string; current_weight_percent: number; target_weight_percent: number }>;
  sector_allocation: Array<{ sector: string; value: number; weight_percent: number }>;
  ticker_allocation: Array<{ symbol: string; value: number; weight_percent: number }>;
  max_drawdown_percent: number | null;
  annualized_return_percent: number | null;
  annualized_volatility_percent: number | null;
  sharpe_ratio: number | null;
  sortino_ratio: number | null;
  efficient_frontier: Array<{ risk: number; return: number; sharpe: number }>;
  efficient_frontier_line: Array<{ risk: number; return: number; sharpe?: number }>;
  optimal_portfolio: { risk: number; return: number; sharpe: number } | null;
  positions: Array<{
    symbol: string;
    quantity: number;
    avg_cost: number;
    current_price: number | null;
    invested_value: number;
    market_value: number | null;
    pnl_value: number | null;
    pnl_percent: number | null;
  }>;
};

const tabItems = [
  { key: 'overview', label: 'Overview' },
  { key: 'risk', label: 'Risk & Allocation' }
] as const;

type PortfolioTab = (typeof tabItems)[number]['key'];

export default function PortfolioPage() {
  const queryClient = useQueryClient();
  const [walletName, setWalletName] = useState('Main Wallet');
  const [selectedWalletId, setSelectedWalletId] = useState('');
  const [activeTab, setActiveTab] = useState<PortfolioTab>('overview');

  const [symbol, setSymbol] = useState('PETR4');
  const [quantity, setQuantity] = useState(100);
  const [avgCost, setAvgCost] = useState(30.0);
  const [boughtAt, setBoughtAt] = useState(new Date().toISOString().slice(0, 10));

  const walletsQuery = useQuery({ queryKey: ['wallets'], queryFn: () => listWallets(), retry: 0 });
  const wallets = useMemo(() => (((walletsQuery.data?.items || []) as Wallet[]) || []), [walletsQuery.data]);

  useEffect(() => {
    if (!selectedWalletId && wallets.length) setSelectedWalletId(wallets[0].id);
  }, [selectedWalletId, wallets]);

  const selectedWallet = wallets.find((w) => w.id === selectedWalletId) || wallets[0];
  const walletCardPerfQueries = useQueries({
    queries: wallets.map((w) => ({
      queryKey: ['wallet-card-performance', w.id],
      queryFn: () => getWalletPerformance(w.id, '1y', '^BVSP'),
      retry: 0
    }))
  });
  const walletCardPerf = useMemo(() => {
    const map = new Map<string, WalletPerf>();
    wallets.forEach((w, idx) => {
      const d = walletCardPerfQueries[idx]?.data as WalletPerf | undefined;
      if (d) map.set(w.id, d);
    });
    return map;
  }, [walletCardPerfQueries, wallets]);

  const perfQuery = useQuery({
    queryKey: ['wallet-performance-selected', selectedWallet?.id],
    queryFn: () => (selectedWallet ? getWalletPerformance(selectedWallet.id, '1y', '^BVSP') : Promise.resolve(null)),
    enabled: !!selectedWallet,
    retry: 0
  });
  const perf = perfQuery.data as WalletPerf | null;

  const createWalletMutation = useMutation({
    mutationFn: () => createWallet({ name: walletName, base_currency: 'BRL' }),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ['wallets'] })
  });

  const addPositionMutation = useMutation({
    mutationFn: () =>
      selectedWallet
        ? addPosition(selectedWallet.id, {
            symbol,
            quantity: Number(quantity),
            avg_cost: Number(avgCost),
            bought_at: new Date(boughtAt).toISOString()
          })
        : Promise.resolve(null),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['wallets'] });
      if (selectedWallet) queryClient.invalidateQueries({ queryKey: ['wallet-performance-selected', selectedWallet.id] });
      queryClient.invalidateQueries({ queryKey: ['wallet-card-performance'] });
    }
  });

  const deleteWalletMutation = useMutation({
    mutationFn: (walletId: string) => deleteWallet(walletId),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['wallets'] });
      queryClient.invalidateQueries({ queryKey: ['wallet-card-performance'] });
    }
  });

  const deletePositionMutation = useMutation({
    mutationFn: ({ walletId, positionId }: { walletId: string; positionId: string }) => deletePosition(walletId, positionId),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['wallets'] });
      if (selectedWallet) queryClient.invalidateQueries({ queryKey: ['wallet-performance-selected', selectedWallet.id] });
      queryClient.invalidateQueries({ queryKey: ['wallet-card-performance'] });
    }
  });

  const overviewSeries = useMemo(() => {
    if (!perf) return [];
    const all = [
      { name: 'Portfolio', points: perf.portfolio_series || [] },
      { name: 'IBOV', points: perf.benchmark_series || [] },
      { name: 'CDI', points: perf.cdi_series || [] },
      ...Object.entries(perf.asset_series || {}).slice(0, 4).map(([sym, points]) => ({ name: sym, points }))
    ];
    return all;
  }, [perf]);

  const hasOptimizerView = (perf?.efficient_frontier?.length || 0) > 0;

  return (
    <div className="space-y-6">
      <h2 className="text-2xl font-semibold">Portfolio Analyzer</h2>

      <div className="rounded-xl border border-slate-800 bg-panel p-4">
        <h3 className="mb-2 text-sm font-medium">Create Wallet</h3>
        <div className="flex gap-2">
          <input value={walletName} onChange={(e) => setWalletName(e.target.value)} className="w-full rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-sm" />
          <button type="button" onClick={() => createWalletMutation.mutate()} className="rounded-lg border border-slate-700 px-3 py-2 text-sm">Add Wallet</button>
        </div>
      </div>

      <div className="grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-3">
        {wallets.map((wallet) => {
          const wperf = walletCardPerf.get(wallet.id);
          const isSelected = selectedWallet?.id === wallet.id;
          const chartPoints = isSelected ? (wperf?.portfolio_series || []).map((p) => ({ date: p.date, value: p.return_percent })) : [];
          return (
            <button
              key={wallet.id}
              type="button"
              onClick={() => setSelectedWalletId(wallet.id)}
              className={`rounded-xl border p-4 text-left transition ${isSelected ? 'border-accent bg-panel' : 'border-slate-800 bg-panel/70 hover:border-slate-700'}`}
            >
              <div className="flex items-start justify-between">
                <div>
                  <h4 className="font-medium">{wallet.name}</h4>
                  <p className="text-xs text-muted">{wallet.base_currency}</p>
                </div>
                <button
                  type="button"
                  onClick={(e) => {
                    e.stopPropagation();
                    deleteWalletMutation.mutate(wallet.id);
                  }}
                  className="rounded-lg border border-rose-800 px-2 py-1 text-xs text-rose-300"
                >
                  Delete
                </button>
              </div>
              <div className="mt-2 text-sm">
                <div>Return: {wperf ? `${wperf.pnl_percent.toFixed(2)}%` : '...'}</div>
                <div>Value: {wperf ? wperf.market_value_total.toFixed(2) : '...'}</div>
              </div>
              {isSelected ? (
                <div className="mt-2 rounded border border-slate-800 p-1">
                  {chartPoints.length ? <PriceChart title="1Y Return %" points={chartPoints} height={140} /> : <div className="p-3 text-xs text-muted">No data</div>}
                </div>
              ) : null}
            </button>
          );
        })}
      </div>

      {selectedWallet ? (
        <div className="space-y-4 rounded-xl border border-slate-800 bg-panel p-4">
          <div className="flex items-center justify-between">
            <h3 className="text-lg font-medium">Wallet: {selectedWallet.name}</h3>
            <div className="flex gap-2">
              {tabItems.map((tab) => (
                <button key={tab.key} type="button" onClick={() => setActiveTab(tab.key)} className={`rounded px-3 py-1 text-sm ${activeTab === tab.key ? 'bg-slate-800 text-white' : 'text-muted hover:bg-slate-900'}`}>
                  {tab.label}
                </button>
              ))}
            </div>
          </div>

          <div className="grid grid-cols-4 gap-2">
            <input value={symbol} onChange={(e) => setSymbol(e.target.value.toUpperCase())} className="rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-sm" placeholder="Symbol" />
            <input value={quantity} onChange={(e) => setQuantity(Number(e.target.value))} type="number" className="rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-sm" placeholder="Qty" />
            <input value={avgCost} onChange={(e) => setAvgCost(Number(e.target.value))} type="number" step="0.01" className="rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-sm" placeholder="Price Paid" />
            <input value={boughtAt} onChange={(e) => setBoughtAt(e.target.value)} type="date" className="rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-sm" />
          </div>
          <button type="button" onClick={() => addPositionMutation.mutate()} className="rounded-lg border border-slate-700 px-3 py-2 text-sm">Add Position</button>

          {perf && activeTab === 'overview' ? (
            <>
              <div className="grid grid-cols-4 gap-3 text-sm">
                <div className="rounded border border-slate-800 p-3">P/L Return: {perf.pnl_percent.toFixed(2)}%</div>
                <div className="rounded border border-slate-800 p-3">Market Value: R$ {perf.market_value_total.toFixed(2)}</div>
                <div className="rounded border border-slate-800 p-3">Invested: R$ {perf.invested_total.toFixed(2)}</div>
                <div className="rounded border border-slate-800 p-3">Max Drawdown: {perf.max_drawdown_percent != null ? `${perf.max_drawdown_percent.toFixed(2)}%` : 'N/A'}</div>
                <div className="rounded border border-slate-800 p-3">Ann. Return: {perf.annualized_return_percent != null ? `${perf.annualized_return_percent.toFixed(2)}%` : 'N/A'}</div>
                <div className="rounded border border-slate-800 p-3">Ann. Vol: {perf.annualized_volatility_percent != null ? `${perf.annualized_volatility_percent.toFixed(2)}%` : 'N/A'}</div>
                <div className="rounded border border-slate-800 p-3">Sharpe: {perf.sharpe_ratio != null ? perf.sharpe_ratio.toFixed(2) : 'N/A'}</div>
                <div className="rounded border border-slate-800 p-3">Sortino: {perf.sortino_ratio != null ? perf.sortino_ratio.toFixed(2) : 'N/A'}</div>
              </div>
              <div className="rounded border border-slate-800 p-2">
                <ReturnComparisonChart title="Portfolio Performance vs IBOV vs CDI + Assets" series={overviewSeries} />
              </div>
              <div className="rounded border border-slate-800 p-2">
                <PriceChart
                  title="Portfolio Drawdown (%)"
                  points={(perf.portfolio_series || []).map((p, idx, arr) => {
                    const maxUntilNow = Math.max(...arr.slice(0, idx + 1).map((x) => x.value));
                    const dd = maxUntilNow > 0 ? ((p.value / maxUntilNow) - 1.0) * 100.0 : 0.0;
                    return { date: p.date, value: dd };
                  })}
                />
              </div>
            </>
          ) : null}

          {perf && activeTab === 'risk' ? (
            <div className="grid grid-cols-2 gap-4">
              <div className="rounded border border-slate-800 p-2">
                <CorrelationHeatmap title="Ticker Correlation" matrix={perf.correlation_matrix || {}} />
              </div>
              <div className="rounded border border-slate-800 p-2">
                <CorrelationHeatmap title="Sector Correlation" matrix={perf.sector_correlation_matrix || {}} />
              </div>
              <div className="rounded border border-slate-800 p-2">
                <DonutChart
                  title="Allocation by Sector"
                  data={(perf.sector_allocation || []).map((s) => ({ name: String(s.sector), value: Number(s.weight_percent) }))}
                />
              </div>
              <div className="rounded border border-slate-800 p-2">
                <DonutChart
                  title="Allocation by Ticker"
                  data={(perf.ticker_allocation || []).map((s) => ({ name: String(s.symbol), value: Number(s.weight_percent) }))}
                />
              </div>
              <div className="rounded border border-slate-800 p-3">
                <h4 className="mb-2 text-sm font-medium">Rebalancing</h4>
                {perf.rebalance_suggestions?.length ? (
                  <div className="space-y-2 text-sm">
                    {perf.rebalance_suggestions.slice(0, 8).map((item) => (
                      <div key={item.symbol} className="rounded border border-slate-800 px-3 py-2">
                        <div className="flex items-center justify-between gap-3">
                          <span className="font-medium">{item.symbol}</span>
                          <span className={item.action === 'buy' ? 'text-emerald-400' : 'text-amber-400'}>
                            {String(item.action).toUpperCase()}
                          </span>
                        </div>
                        <div className="mt-1 text-xs text-muted">
                          Current {item.current_weight_percent.toFixed(2)}% | Target {item.target_weight_percent.toFixed(2)}%
                        </div>
                      </div>
                    ))}
                  </div>
                ) : (
                  <p className="text-sm text-muted">No rebalancing suggestions yet.</p>
                )}
              </div>
              <div className="rounded border border-slate-800 p-2">
                {hasOptimizerView ? (
                  <>
                    <EfficientFrontierChart
                      points={perf.efficient_frontier || []}
                      frontierLine={perf.efficient_frontier_line || []}
                      optimal={perf.optimal_portfolio || null}
                    />
                    <p className="px-2 pb-2 text-xs text-muted">
                      Simulated optimizer view. Useful when your wallet has enough assets and history to compare possible weight mixes.
                    </p>
                  </>
                ) : (
                  <div className="p-3 text-sm text-muted">
                    Efficient frontier is hidden for this wallet because there is not enough clean history or diversification yet to make the simulation meaningful.
                  </div>
                )}
              </div>
            </div>
          ) : null}

          <table className="min-w-full text-sm">
            <thead className="text-left text-muted">
              <tr>
                <th className="py-2">Symbol</th>
                <th className="py-2">Quantity</th>
                <th className="py-2">Price Paid</th>
                <th className="py-2">Current</th>
                <th className="py-2">P/L</th>
                <th className="py-2">Actions</th>
              </tr>
            </thead>
            <tbody>
              {(perf?.positions || []).map((p) => (
                <tr key={p.symbol} className="border-t border-slate-800">
                  <td className="py-2">{p.symbol}</td>
                  <td className="py-2">{p.quantity}</td>
                  <td className="py-2">{p.avg_cost}</td>
                  <td className="py-2">{p.current_price != null ? p.current_price.toFixed(2) : 'N/A'}</td>
                  <td className={`py-2 ${p.pnl_percent != null && p.pnl_percent >= 0 ? 'text-emerald-400' : 'text-rose-400'}`}>
                    {p.pnl_percent != null ? `${p.pnl_percent.toFixed(2)}%` : 'N/A'}
                  </td>
                  <td className="py-2">
                    {selectedWallet.positions?.filter((raw) => raw.symbol === p.symbol).map((raw) => (
                      <button key={raw.id} type="button" onClick={() => deletePositionMutation.mutate({ walletId: selectedWallet.id, positionId: raw.id })} className="mr-2 rounded-lg border border-rose-800 px-2 py-1 text-xs text-rose-300">Delete lot</button>
                    ))}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : null}
    </div>
  );
}
