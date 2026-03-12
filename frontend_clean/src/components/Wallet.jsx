import { useState, useEffect } from 'react';
import axios from 'axios';
import { Line, Scatter, Doughnut } from 'react-chartjs-2';
import { Chart as ChartJS, CategoryScale, LinearScale, PointElement, LineElement, ArcElement, Title, Tooltip, Legend } from 'chart.js';
import '../FundamentalAnalysis.css';

// Register Chart.js components
ChartJS.register(CategoryScale, LinearScale, PointElement, LineElement, ArcElement, Title, Tooltip, Legend);

// Custom plugin for vertical crosshair line (only for Line chart)
const crosshairPlugin = {
  id: 'crosshair',
  afterDatasetsDraw: (chart) => {
    if (chart.config.type !== 'line') return; // Apply only to Line chart
    const { ctx, tooltip, chartArea: { left, right, top, bottom }, scales: { x } } = chart;
    if (tooltip._active && tooltip._active.length) {
      const xPos = x.getPixelForValue(tooltip.dataPoints[0].dataIndex);
      ctx.save();
      ctx.beginPath();
      ctx.moveTo(xPos, top);
      ctx.lineTo(xPos, bottom);
      ctx.lineWidth = 1;
      ctx.strokeStyle = '#000000';
      ctx.setLineDash([5, 5]);
      ctx.stroke();
      ctx.restore();
    }
  }
};

function Wallet() {
  const [wallet, setWallet] = useState(null);
  const [walletId, setWalletId] = useState('wallet1');
  const [walletName, setWalletName] = useState('');
  const [stockTicker, setStockTicker] = useState('');
  const [stockQuantity, setStockQuantity] = useState('');
  const [stockPurchasePrice, setStockPurchasePrice] = useState('');
  const [stockPurchaseDate, setStockPurchaseDate] = useState('');
  const [walletMetrics, setWalletMetrics] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');

  const fetchWalletData = async () => {
    if (!walletId) {
      setError('ID da carteira é obrigatório.');
      return;
    }
    setLoading(true);
    setError('');
    setWallet(null);
    setWalletMetrics(null);
    try {
      const walletResponse = await axios.get(`/api/wallet/${walletId}`);
      setWallet(walletResponse.data);
      const metricsResponse = await axios.get(`/api/wallet/${walletId}/metrics/1y`);
      setWalletMetrics(metricsResponse.data);
      setLoading(false);
    } catch (err) {
      setError(`Erro ao carregar dados da carteira: ${err.response?.data?.detail || err.message}`);
      setLoading(false);
    }
  };

  const handleCreateWallet = async () => {
    if (!walletId || !walletName) {
      setError('ID e nome da carteira são obrigatórios.');
      return;
    }
    setLoading(true);
    setError('');
    try {
      const response = await axios.post(`/api/wallet/create/${walletId}/${encodeURIComponent(walletName)}`);
      setWallet(response.data);
      setLoading(false);
    } catch (err) {
      setError(`Erro ao criar carteira: ${err.response?.data?.detail || err.message}`);
      setLoading(false);
    }
  };

  const handleAddStock = async () => {
    if (!walletId || !stockTicker || !stockQuantity || !stockPurchasePrice || !stockPurchaseDate) {
      setError('Todos os campos de ação são obrigatórios, incluindo a data de compra.');
      return;
    }
    setLoading(true);
    setError('');
    try {
      const stock = {
        ticker: stockTicker.toUpperCase(),
        quantity: parseFloat(stockQuantity),
        purchase_price: parseFloat(stockPurchasePrice),
        purchase_date: stockPurchaseDate
      };
      const response = await axios.post(`/api/wallet/${walletId}/add_stock`, stock);
      setWallet(response.data);
      setStockTicker('');
      setStockQuantity('');
      setStockPurchasePrice('');
      setStockPurchaseDate('');
      setLoading(false);
      fetchWalletData();
    } catch (err) {
      setError(`Erro ao adicionar ação: ${err.response?.data?.detail || err.message}`);
      setLoading(false);
    }
  };

  // Calculate invested value and profit
  const calculatePortfolioMetrics = () => {
    if (!wallet || !walletMetrics) return { investedValue: 0, profit: 0 };
    
    const investedValue = wallet.stocks.reduce((sum, stock) => 
      sum + (stock.quantity * stock.purchase_price), 0);
    const profit = walletMetrics.total_value - investedValue;
    
    return { investedValue, profit };
  };

  const { investedValue, profit } = calculatePortfolioMetrics();

  // Time series data for line chart
  const getTimeSeriesData = () => {
    if (!walletMetrics) return { labels: [], datasets: [] };

    const allDates = [
      ...new Set([
        ...walletMetrics.cdi_series.map(p => p.date),
        ...walletMetrics.wallet_series.map(p => p.date),
        ...walletMetrics.ibovespa_series.map(p => p.date),
        ...(walletMetrics.stock_metrics || []).flatMap(s => s.series.map(p => p.date))
      ])
    ].sort();

    const interpolateSeries = (points) => {
      const dataMap = new Map(points.map(p => [p.date, p.value]));
      let lastValue = null;
      return allDates.map(date => {
        if (dataMap.has(date)) {
          lastValue = dataMap.get(date);
          return lastValue;
        }
        return lastValue !== null ? lastValue : 0;
      });
    };

    return {
      labels: allDates,
      datasets: [
        {
          label: 'Carteira',
          data: interpolateSeries(walletMetrics.wallet_series),
          borderColor: '#14213D',
          backgroundColor: 'rgba(20, 33, 61, 0.2)',
          fill: false,
          tension: 0.1,
          pointRadius: 0,
          hidden: !walletMetrics.wallet_series?.length
        },
        {
          label: 'CDI',
          data: interpolateSeries(walletMetrics.cdi_series),
          borderColor: '#16a34a',
          backgroundColor: 'rgba(22, 163, 74, 0.2)',
          fill: false,
          tension: 0.1,
          pointRadius: 0,
          hidden: !walletMetrics.cdi_series?.length
        },
        {
          label: 'IBOVESPA',
          data: interpolateSeries(walletMetrics.ibovespa_series),
          borderColor: '#c77c03',
          backgroundColor: 'rgba(199, 124, 3, 0.2)',
          fill: false,
          tension: 0.1,
          pointRadius: 0,
          hidden: !walletMetrics.ibovespa_series?.length
        },
        ...(walletMetrics.stock_metrics || []).map((stock, index) => ({
          label: stock.ticker,
          data: interpolateSeries(stock.series),
          borderColor: `hsl(${(index * 60) % 360}, 70%, 50%)`,
          backgroundColor: `hsla(${(index * 60) % 360}, 70%, 50%, 0.2)`,
          fill: false,
          tension: 0.1,
          pointRadius: 0,
          hidden: !stock.series?.length
        }))
      ].filter(dataset => dataset.data.some(v => v !== null))
    };
  };

  // Donut chart data for portfolio allocation
  const getAllocationData = () => {
    if (!wallet || !walletMetrics) return { labels: [], datasets: [] };

    const labels = wallet.stocks.map(stock => stock.ticker);
    const values = wallet.stocks.map((stock) => {
      const stockMetric = walletMetrics.stock_metrics.find(sm => sm.ticker === stock.ticker);
      return stockMetric ? stockMetric.current_value : stock.quantity * stock.purchase_price;
    });

    return {
      labels,
      datasets: [{
        data: values,
        backgroundColor: labels.map((_, index) => `hsl(${(index * 60) % 360}, 70%, 50%)`),
        borderColor: '#FFFFFF',
        borderWidth: 2
      }]
    };
  };

  const chartData = getTimeSeriesData();
  const allocationData = getAllocationData();

  // Risk-return scatter data
  const getRiskReturnData = () => {
    if (!walletMetrics || !walletMetrics.annualized_risk_return) return { labels: [], datasets: [] };

    const data = {
      labels: Object.keys(walletMetrics.annualized_risk_return),
      datasets: [{
        label: 'Risco vs Retorno',
        data: Object.entries(walletMetrics.annualized_risk_return).map(([label, values]) => ({
          x: values['Risco Anualizado'],
          y: values['Retorno Anualizado'],
          label: label
        })),
        backgroundColor: (context) => {
          const index = context.dataIndex;
          const label = Object.keys(walletMetrics.annualized_risk_return)[index];
          return label === 'portfolio' ? '#14213D' : `hsl(${((index - 1) * 60) % 360}, 70%, 50%)`;
        },
        pointRadius: 6,
        pointHoverRadius: 8,
        pointStyle: 'circle'
      }]
    };

    return data;
  };

  const riskReturnData = getRiskReturnData();

  // Chart options for Line chart
  const chartOptions = {
    responsive: true,
    maintainAspectRatio: false,
    plugins: {
      legend: {
        position: 'top',
        labels: { color: '#000000', usePointStyle: true, font: { size: 14 } }
      },
      title: {
        display: true,
        text: 'Retorno Relativo da Carteira, Ações, CDI e IBOVESPA',
        color: '#14213D',
        font: { size: 18 }
      },
      tooltip: {
        mode: 'index',
        intersect: false,
        position: 'nearest',
        callbacks: {
          label: (context) => {
            const label = context.dataset.label || '';
            const value = context.parsed.y.toFixed(2);
            return `${label}: ${value}%`;
          }
        }
      }
    },
    scales: {
      x: {
        type: 'category',
        title: {
          display: true,
          text: 'Data',
          color: '#14213D',
          font: { size: 14 }
        },
        ticks: {
          color: '#000000',
          font: { size: 12 },
          callback: (value) => {
            const label = chartData.labels[value];
            if (!label) return '';
            const date = new Date(label);
            return `${date.getDate().toString().padStart(2, '0')}/${(date.getMonth() + 1).toString().padStart(2, '0')}/${date.getFullYear()}`;
          },
          maxRotation: 0,
          autoSkip: true,
          maxTicksLimit: 12,
          autoSkipPadding: 20
        }
      },
      y: {
        title: {
          display: true,
          text: 'Retorno Real (%)',
          color: '#14213D',
          font: { size: 14 }
        },
        ticks: {
          color: '#000000',
          font: { size: 12 },
          callback: (value) => `${value}%`
        }
      }
    },
    elements: { line: { tension: 0.1 } },
    animation: { duration: 1000, easing: 'easeInOutQuad' },
    spanGaps: true,
    interaction: {
      mode: 'index',
      intersect: false
    }
  };

  // Scatter options
  const riskReturnOptions = {
    responsive: true,
    maintainAspectRatio: false,
    plugins: {
      legend: {
        position: 'top',
        labels: { color: '#000000', usePointStyle: true, font: { size: 14 } }
      },
      title: {
        display: true,
        text: 'Risco vs Retorno Anualizado',
        color: '#14213D',
        font: { size: 18 }
      },
      tooltip: {
        mode: 'nearest',
        intersect: true,
        callbacks: {
          label: (context) => {
            const label = context.raw.label;
            const valueX = context.raw.x.toFixed(2);
            const valueY = context.raw.y.toFixed(2);
            return `${label}: Risco Anualizado ${valueX}%, Retorno Anualizado ${valueY}%`;
          }
        }
      }
    },
    scales: {
      x: {
        title: {
          display: true,
          text: 'Risco Anualizado (%)',
          color: '#14213D'
        },
        ticks: {
          color: '#000000',
          callback: (value) => `${value}%`
        },
        beginAtZero: true
      },
      y: {
        title: {
          display: true,
          text: 'Retorno Anualizado (%)',
          color: '#14213D'
        },
        ticks: {
          color: '#000000',
          callback: (value) => `${value}%`
        },
        beginAtZero: true
      }
    },
    interaction: {
      mode: 'nearest',
      intersect: true
    }
  };

  // Donut chart options
  const allocationOptions = {
    responsive: true,
    maintainAspectRatio: false,
    plugins: {
      legend: {
        position: 'top',
        labels: { color: '#000000', usePointStyle: true, font: { size: 14 } }
      },
      title: {
        display: true,
        text: 'Alocação do Patrimônio',
        color: '#14213D',
        font: { size: 18 }
      },
      tooltip: {
        enabled: true,
        mode: 'index',
        intersect: true,
        callbacks: {
          label: (context) => {
            const label = context.label || '';
            const value = context.parsed || 0;
            const total = context.dataset.data.reduce((sum, val) => sum + val, 0);
            const percentage = ((value / total) * 100).toFixed(2);
            return `${label}: ${value.toLocaleString('pt-BR', { style: 'currency', currency: 'BRL' })} (${percentage}%)`;
          }
        }
      }
    },
    interaction: {
      mode: 'index',
      intersect: true
    },
    animation: {
      animateRotate: true,
      animateScale: true
    }
  };

  // Register crosshair only once
  useEffect(() => {
    ChartJS.register(crosshairPlugin);
    return () => {
      ChartJS.unregister(crosshairPlugin); // Cleanup on unmount
    };
  }, []);

  useEffect(() => {
    if (walletId) {
      fetchWalletData();
    }
  }, [walletId]);

  return (
    <div className="wallet-page">
      <div className="fundamental-analysis-container">
        <h1>Carteira</h1>
        {loading && (
          <div className="loading">
            <div className="loader"></div>
            <p>Carregando...</p>
          </div>
        )}
        {error && (
          <p className="error">{error}</p>
        )}
        <div className="wallet">
          <h2>Gerenciar Carteira</h2>
          <div className="wallet-inputs">
            <div className="input-group">
              <label>ID da Carteira</label>
              <input
                type="text"
                value={walletId}
                onChange={e => setWalletId(e.target.value)}
                placeholder="Ex: wallet2"
              />
            </div>
            <div className="input-group">
              <label>Nome da Carteira</label>
              <input
                type="text"
                value={walletName}
                onChange={e => setWalletName(e.target.value)}
                placeholder="Ex: Minha Carteira"
              />
            </div>
            <button onClick={handleCreateWallet}>Criar Carteira</button>
            <button onClick={fetchWalletData}>Carregar Carteira</button>
          </div>
          {wallet && (
            <div className="wallet-inputs">
              <div className="input-group">
                <label>Ticker</label>
                <input
                  type="text"
                  value={stockTicker}
                  onChange={e => setStockTicker(e.target.value)}
                  placeholder="Ex: GGBR3.SA"
                />
              </div>
              <div className="input-group">
                <label>Quantidade</label>
                <input
                  type="number"
                  value={stockQuantity}
                  onChange={e => setStockQuantity(e.target.value)}
                  placeholder="Ex: 100"
                />
              </div>
              <div className="input-group">
                <label>Preço de Compra (BRL)</label>
                <input
                  type="number"
                  value={stockPurchasePrice}
                  onChange={e => setStockPurchasePrice(e.target.value)}
                  placeholder="Ex: 50.00"
                />
              </div>
              <div className="input-group">
                <label>Data de Compra</label>
                <input
                  type="date"
                  value={stockPurchaseDate}
                  onChange={e => setStockPurchaseDate(e.target.value)}
                  placeholder="Ex: 2024-06-24"
                />
              </div>
              <button onClick={handleAddStock}>Adicionar Ação</button>
            </div>
          )}
          {wallet && (
            <div className="indicators-grid">
              <div className="indicator-card">
                <h3>Detalhes da Carteira</h3>
                <table className="financial-table">
                  <thead>
                    <tr>
                      <th>Nome</th>
                      <th>Ticker</th>
                      <th>Quantidade</th>
                      <th>Data Compra</th>
                      <th>Preço Compra</th>
                    </tr>
                  </thead>
                  <tbody>
                    <tr>
                      <td rowSpan={wallet.stocks.length + 1}>{wallet.name}</td>
                    </tr>
                    {wallet.stocks.map((stock, index) => (
                      <tr key={index}>
                        <td>{stock.ticker}</td>
                        <td>{stock.quantity}</td>
                        <td>{stock.purchase_date}</td>
                        <td>{stock.purchase_price.toLocaleString('pt-BR', { style: 'currency', currency: 'BRL' })}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
                {walletMetrics && (
                  <>
                    <h3 style={{ marginTop: '2rem' }}>Métricas da Carteira</h3>
                    <ul>
                      <li>
                        <span>Valor Total</span>
                        <span>{walletMetrics.total_value.toLocaleString('pt-BR', { style: 'currency', currency: 'BRL' })}</span>
                      </li>
                      <li>
                        <span>Valor Investido</span>
                        <span>{investedValue.toLocaleString('pt-BR', { style: 'currency', currency: 'BRL' })}</span>
                      </li>
                      <li>
                        <span>Lucro/Prejuízo</span>
                        <span className={profit >= 0 ? 'text-green-600' : 'text-red-600'}>
                          {profit.toLocaleString('pt-BR', { style: 'currency', currency: 'BRL' })}
                        </span>
                      </li>
                      <li>
                        <span>Retorno Total</span>
                        <span className={walletMetrics.total_return >= 0 ? 'text-green-600' : 'text-red-600'}>
                          {walletMetrics.total_return.toFixed(2)}%
                        </span>
                      </li>
                      <li>
                        <span>Retorno Anualizado</span>
                        <span className={walletMetrics.annualized_return >= 0 ? 'text-green-600' : 'text-red-600'}>
                          {walletMetrics.annualized_return.toFixed(2)}%
                        </span>
                      </li>
                      <li>
                        <span>Volatilidade</span>
                        <span>{walletMetrics.volatility.toFixed(2)}%</span>
                      </li>
                      <li>
                        <span>Sharpe Ratio</span>
                        <span>{walletMetrics.sharpe_ratio.toFixed(2)}</span>
                      </li>
                      <li>
                        <span>Treynor Ratio</span>
                        <span>{walletMetrics.treynor_ratio.toFixed(2)}</span>
                      </li>
                      <li>
                        <span>Sortino Ratio</span>
                        <span>{walletMetrics.sortino_ratio.toFixed(2)}</span>
                      </li>
                      <li>
                        <span>Jensen's Alpha</span>
                        <span>{walletMetrics.jensen_alpha.toFixed(2)}%</span>
                      </li>
                      <li>
                        <span>Tracking Error</span>
                        <span>{walletMetrics.tracking_error.toFixed(2)}%</span>
                      </li>
                      <li>
                        <span>Desempenho em % do CDI</span>
                        <span className={walletMetrics.cdi_performance_percentage >= 100 ? 'text-green-600' : 'text-red-600'}>
                          {walletMetrics.cdi_performance_percentage !== null ? `${walletMetrics.cdi_performance_percentage.toFixed(2)}%` : 'N/A'}
                        </span>
                      </li>
                      <li>
                        <span>Beta do Portfólio</span>
                        <span>{walletMetrics.portfolio_beta !== undefined ? walletMetrics.portfolio_beta.toFixed(2) : 'N/A'}</span>
                      </li>
                    </ul>
                    <h3>Métricas por Ação</h3>
                    <table className="financial-table">
                      <thead>
                        <tr>
                          <th>Ticker</th>
                          <th>Retorno Total (%)</th>
                          <th>Retorno Anualizado (%)</th>
                          <th>Volatilidade (%)</th>
                          <th>Lucro/Prejuízo (BRL)</th>
                          <th>Beta</th>
                        </tr>
                      </thead>
                      <tbody>
                        {walletMetrics.stock_metrics.map((stock) => {
                          const stockWallet = wallet.stocks.find(s => s.ticker === stock.ticker);
                          const invested = stockWallet.quantity * stockWallet.purchase_price;
                          const currentValue = stock.current_value || invested;
                          const profitLoss = currentValue - invested;
                          return (
                            <tr key={stock.ticker}>
                              <td>{stock.ticker}</td>
                              <td className={stock.total_return >= 0 ? 'text-green-600' : 'text-red-600'}>
                                {stock.total_return.toFixed(2)}
                              </td>
                              <td className={stock.annualized_return >= 0 ? 'text-green-600' : 'text-red-600'}>
                                {stock.annualized_return.toFixed(2)}
                              </td>
                              <td>{stock.volatility.toFixed(2)}</td>
                              <td className={profitLoss >= 0 ? 'text-green-600' : 'text-red-600'}>
                                {profitLoss.toLocaleString('pt-BR', { style: 'currency', currency: 'BRL' })}
                              </td>
                              <td>{stock.beta !== undefined ? stock.beta.toFixed(2) : 'N/A'}</td>
                            </tr>
                          );
                        })}
                      </tbody>
                    </table>
                    <h3>Matriz de Correlação</h3>
                    {walletMetrics.correlation_matrix && Object.keys(walletMetrics.correlation_matrix).length > 0 ? (
                      <table className="financial-table correlation-matrix">
                        <thead>
                          <tr>
                            <th></th>
                            {Object.keys(walletMetrics.correlation_matrix).map(asset => (
                              <th key={asset}>{asset}</th>
                            ))}
                          </tr>
                        </thead>
                        <tbody>
                          {Object.keys(walletMetrics.correlation_matrix).map(asset1 => (
                            <tr key={asset1}>
                              <td>{asset1}</td>
                              {Object.keys(walletMetrics.correlation_matrix).map(asset2 => (
                                <td
                                  key={`${asset1}-${asset2}`}
                                  style={{
                                    backgroundColor: getCorrelationColor(walletMetrics.correlation_matrix[asset1][asset2]),
                                    textAlign: 'center'
                                  }}
                                >
                                  {walletMetrics.correlation_matrix[asset1][asset2].toFixed(2)}
                                </td>
                              ))}
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    ) : (
                      <p className="no-data">Matriz de correlação não disponível.</p>
                    )}
                    {allocationData.datasets.length > 0 && (
                      <div className="wallet-graph" style={{ marginTop: '2rem', maxWidth: '400px', marginLeft: 'auto', marginRight: 'auto', position: 'relative', zIndex: 1 }}>
                        <Doughnut data={allocationData} options={allocationOptions} />
                      </div>
                    )}
                    {chartData.datasets.length > 0 ? (
                      <div className="wallet-graph" style={{ marginTop: '2rem', position: 'relative', zIndex: 2 }}>
                        <Line data={chartData} options={chartOptions} plugins={[crosshairPlugin]} />
                      </div>
                    ) : (
                      <p className="no-data">Nenhum dado para o gráfico.</p>
                    )}
                    {riskReturnData.datasets.length > 0 && (
                      <div className="wallet-graph" style={{ marginTop: '2rem', position: 'relative', zIndex: 2 }}>
                        <Scatter data={riskReturnData} options={riskReturnOptions} />
                      </div>
                    )}
                  </>
                )}
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}

const getCorrelationColor = (value) => {
  // Return white for diagonal elements (correlation = 1.0)
  if (value === 1.0) return '#FFFFFF';

  // Absolute value determines strength (darker for stronger correlations)
  const absValue = Math.abs(value);
  
  // Hue: Warm (orange) for positive, Cool (blue) for negative
  const hue = value >= 0 ? 30 : 220; // Orange (30) for positive, Blue (220) for negative
  
  // Saturation: Higher for stronger correlations
  const saturation = Math.min(absValue * 80 + 20, 100); // 20% to 100%
  
  // Lightness: Lower (darker) for stronger correlations
  const lightness = 50 - (absValue * 20); // 50% to 30% as correlation strengthens
  
  return `hsl(${hue}, ${saturation}%, ${lightness}%)`;
};

export default Wallet;