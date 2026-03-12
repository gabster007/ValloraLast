import { useState, useEffect } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { Line, Doughnut, Scatter } from 'react-chartjs-2';
import { Chart as ChartJS, CategoryScale, LinearScale, PointElement, LineElement, ArcElement, Title, Tooltip, Legend, Filler } from 'chart.js';
import { Client, Account } from 'appwrite';
import '../LandingPage.css';
import logo from '../assets/logo.png';

// Register Chart.js components including Filler
ChartJS.register(CategoryScale, LinearScale, PointElement, LineElement, ArcElement, Title, Tooltip, Legend, Filler);

// Initialize Appwrite client
const client = new Client()
  .setEndpoint(import.meta.env.VITE_APPWRITE_ENDPOINT)
  .setProject(import.meta.env.VITE_APPWRITE_PROJECT_ID);
const account = new Account(client);

function LandingPage() {
  const [isAuthenticated, setIsAuthenticated] = useState(false);
  const navigate = useNavigate();
  const quotes = [
    { author: 'Aswath Damodaran', text: '“Valuation is not a science or an art, but a craft.”' },
    { author: 'Aswath Damodaran', text: '“You don’t have to be right about everything, just the big things.”' },
    { author: 'Aswath Damodaran', text: '“The most dangerous number in valuation is one. Diversify your assumptions.”' },
    { author: 'Warren Buffett', text: '“Price is what you pay. Value is what you get.”' },
    { author: 'Warren Buffett', text: '“Be fearful when others are greedy and greedy when others are fearful.”' },
    { author: 'Warren Buffett', text: '“It\'s far better to buy a wonderful company at a fair price than a fair company at a wonderful price.”' },
    { author: 'Warren Buffett', text: '“Rule No. 1: Never lose money. Rule No. 2: Never forget rule No. 1.”' },
    { author: 'Benjamin Graham', text: '“The individual investor should act consistently as an investor and not as a speculator.”' },
    { author: 'Benjamin Graham', text: '“In the short run, the market is a voting machine, but in the long run it is a weighing machine.”' },
    { author: 'Benjamin Graham', text: '“The essence of investment management is the management of risks, not the management of returns.”' },
    { author: 'Peter Lynch', text: '“Know what you own, and know why you own it.”' },
    { author: 'Peter Lynch', text: '“The stock market is filled with individuals who know the price of everything, but the value of nothing.”' },
    { author: 'Peter Lynch', text: '“Far more money has been lost by investors trying to anticipate corrections, than lost in the corrections themselves.”' },
    { author: 'Jim Simons', text: '“We’re not smarter than the next person, we just do our work.”' },
    { author: 'Jim Simons', text: '“Luck plays a meaningful role in everyone’s lives.”' },
    { author: 'Jim Simons', text: '“Patterns are there. The question is, are they significant?”' },
    { author: 'Takashi Kotegawa', text: '“Never forget to set a stop-loss.”' },
    { author: 'Takashi Kotegawa', text: '“Do not become attached to your trades; trade the chart, not your emotions.”' },
    { author: 'Takashi Kotegawa', text: '“Patience and discipline are more important than intelligence in trading.”' },
    { author: 'Michael Burry', text: '“The greatest risk in investing is not the volatility of prices, but whether you will suffer a permanent loss of capital.”' },
    { author: 'Michael Burry', text: '“If you are going to be a great investor, you have to fit the style to who you are.”' },
    { author: 'Michael Burry', text: '“It is in the nature of stock markets to go up and down, but what matters is to stick to your convictions when you see value.”' },
    { author: 'Charlie Munger', text: '“All intelligent investing is value investing.”' },
    { author: 'Charlie Munger', text: '“The big money is not in the buying and the selling, but in the waiting.”' },
    { author: 'Charlie Munger', text: '“Invert, always invert: Turn a situation or problem upside down. Look at it backward.”' },
    { author: 'John Templeton', text: '“The four most dangerous words in investing are: \'This time it\'s different.\'' },
    { author: 'John Templeton', text: '“Bull markets are born on pessimism, grown on skepticism, mature on optimism, and die on euphoria.”' },
    { author: 'Jesse Livermore', text: '“The stock market is never obvious. It is designed to fool most of the people, most of the time.”' },
    { author: 'Jesse Livermore', text: '“The desire for constant action irrespective of underlying conditions is responsible for many losses in Wall Street.”' },
    { author: 'Ray Dalio', text: '“He who lives by the crystal ball will eat shattered glass.”' },
    { author: 'Ray Dalio', text: '“The biggest mistake investors make is to believe that what happened in the recent past is likely to persist.”' }
  ];

  const [currentQuoteIndex, setCurrentQuoteIndex] = useState(0);

  useEffect(() => {
    const interval = setInterval(() => {
      setCurrentQuoteIndex((prevIndex) => Math.floor(Math.random() * quotes.length));
    }, 10000); // Change quote every 10 seconds randomly
    return () => clearInterval(interval); // Cleanup on unmount
  }, [quotes.length]);

  // Sample data for charts
  const lineChartData = {
    labels: ['Jan 2025', 'Feb 2025', 'Mar 2025', 'Apr 2025', 'May 2025', 'Jun 2025'],
    datasets: [
      {
        label: 'Portfolio Value (%)',
        data: [100, 105, 110, 107, 115, 120],
        borderColor: '#14213D',
        backgroundColor: 'rgba(20, 33, 61, 0.2)',
        fill: true,
        tension: 0.2,
        pointRadius: 4,
      },
      {
        label: 'IBOVESPA (%)',
        data: [100, 102, 108, 104, 112, 118],
        borderColor: '#c77c03',
        backgroundColor: 'rgba(199, 124, 3, 0.2)',
        fill: true,
        tension: 0.2,
        pointRadius: 4,
      },
    ],
  };

  const doughnutChartData = {
    labels: ['Stocks', 'Cash', 'Bonds'],
    datasets: [
      {
        data: [60, 30, 10],
        backgroundColor: ['#14213D', '#c77c03', '#E5E5E5'],
        borderColor: '#ffffff',
        borderWidth: 2,
        cutout: '70%', // Makes it more like a donut
      },
    ],
  };

  const scatterChartData = {
    datasets: [
      {
        label: 'Risk vs Return',
        data: [
          { x: 5, y: 10, label: 'Stock A' },
          { x: 10, y: 15, label: 'Stock B' },
          { x: 15, y: 5, label: 'Stock C' },
          { x: 8, y: 12, label: 'Portfolio' },
        ],
        backgroundColor: (context) => {
          const index = context.dataIndex;
          return index === 3 ? '#14213D' : `hsl(${index * 60 % 360}, 70%, 50%)`;
        },
        pointRadius: 6,
        pointHoverRadius: 8,
        pointStyle: 'circle',
      },
    ],
  };

  const lineChartOptions = {
    responsive: true,
    maintainAspectRatio: false,
    plugins: {
      legend: { position: 'top', labels: { color: '#1E2A44', usePointStyle: true, font: { size: 14 } } },
      title: { display: true, text: 'Portfolio vs IBOVESPA Performance', color: '#1E2A44', font: { size: 18 } },
      tooltip: { mode: 'index', intersect: false, callbacks: { label: (context) => `${context.dataset.label}: ${context.parsed.y}%` } },
    },
    scales: {
      x: { title: { display: true, text: 'Month', color: '#1E2A44' }, ticks: { color: '#212529' } },
      y: { title: { display: true, text: 'Value (%)', color: '#1E2A44' }, ticks: { color: '#212529', callback: (value) => `${value}%` } },
    },
    elements: { point: { hoverRadius: 6 } },
  };

  const doughnutChartOptions = {
    responsive: true,
    maintainAspectRatio: false,
    plugins: {
      legend: { position: 'top', labels: { color: '#1E2A44', usePointStyle: true, font: { size: 14 } } },
      title: { display: true, text: 'Asset Allocation', color: '#1E2A44', font: { size: 18 } },
      tooltip: { callbacks: { label: (context) => `${context.label}: ${context.parsed}%` } },
    },
    animation: { animateRotate: true, animateScale: true },
  };

  const scatterChartOptions = {
    responsive: true,
    maintainAspectRatio: false,
    plugins: {
      legend: { position: 'top', labels: { color: '#1E2A44', usePointStyle: true, font: { size: 14 } } },
      title: { display: true, text: 'Risk vs Return', color: '#1E2A44', font: { size: 18 } },
      tooltip: { mode: 'nearest', intersect: true, callbacks: { label: (context) => `${context.raw.label}: Risk ${context.raw.x}%, Return ${context.raw.y}%` } },
    },
    scales: {
      x: { title: { display: true, text: 'Risk (%)', color: '#1E2A44' }, ticks: { color: '#212529', callback: (value) => `${value}%` }, beginAtZero: true },
      y: { title: { display: true, text: 'Return (%)', color: '#1E2A44' }, ticks: { color: '#212529', callback: (value) => `${value}%` }, beginAtZero: true },
    },
  };

  useEffect(() => {
    const checkAuth = async () => {
      try {
        await account.get();
        setIsAuthenticated(true);
      } catch (err) {
        setIsAuthenticated(false);
      }
    };
    checkAuth();
  }, []);

  const handleProtectedClick = (path) => {
    if (!isAuthenticated) {
      navigate('/login');
    } else {
      navigate(path);
    }
  };

  return (
    <div className="landing-page">
      <header className="header">
        <img src={logo} alt="Vallora Logo" className="logo" />
        <nav className="nav">
          <Link to="/" className="nav-link">Home</Link>
          <a href="#" onClick={() => handleProtectedClick('/fundamental')} className="nav-link">Análise Fundamentalista</a>
          <a href="#" onClick={() => handleProtectedClick('/technical')} className="nav-link">Análise Técnica</a>
          <a href="#" onClick={() => handleProtectedClick('/quantitative')} className="nav-link">Análise Quantitativa</a>
          <a href="#" onClick={() => handleProtectedClick('/wallet')} className="nav-link">Carteira</a>
          <a href="#" onClick={() => handleProtectedClick('/b3chat')} className="nav-link">B3Chat</a>
          {isAuthenticated ? (
            <a href="#" onClick={async () => { await account.deleteSession('current'); setIsAuthenticated(false); }} className="nav-link">Logout</a>
          ) : (
            <Link to="/login" className="nav-link">Login</Link>
          )}
        </nav>
      </header>
      <main className="main-content">
        <section className="hero-section">
          <h1 className="hero-title">Bem-vindo à Vallora</h1>
          <p className="hero-subtitle">Plataforma. Inteligente. Performance.</p>
          <div className="hero-buttons">
            <button onClick={() => handleProtectedClick('/quantitative')} className="hero-button">Começar Agora</button>
            <button onClick={() => handleProtectedClick('/wallet')} className="hero-button secondary">Gerenciar Carteira</button>
          </div>
        </section>
        <section className="features-section">
          <div className="feature-card">
            <h2>Análise Fundamentalista</h2>
            <p>Avalie empresas com indicadores financeiros detalhados.</p>
            <button onClick={() => handleProtectedClick('/fundamental')} className="feature-link">Explorar</button>
          </div>
          <div className="feature-card">
            <h2>Análise Técnica</h2>
            <p>Identifique tendências de mercado com gráficos e padrões.</p>
            <button onClick={() => handleProtectedClick('/technical')} className="feature-link">Explorar</button>
          </div>
          <div className="feature-card">
            <h2>Análise Quantitativa</h2>
            <p>Utilize modelos matemáticos para decisões baseadas em dados.</p>
            <button onClick={() => handleProtectedClick('/quantitative')} className="feature-link">Explorar</button>
          </div>
          <div className="feature-card">
            <h2>Gerenciamento de Carteira</h2>
            <p>Acompanhe e otimize seus investimentos em tempo real.</p>
            <button onClick={() => handleProtectedClick('/wallet')} className="feature-link">Explorar</button>
          </div>
        </section>
        <section className="charts-section">
          <h2 className="charts-title">Insights Visuais</h2>
          <div className="charts-container">
            <div className="chart-card">
              <Line data={lineChartData} options={lineChartOptions} />
            </div>
            <div className="chart-card">
              <Doughnut data={doughnutChartData} options={doughnutChartOptions} />
            </div>
            <div className="chart-card">
              <Scatter data={scatterChartData} options={scatterChartOptions} />
            </div>
          </div>
        </section>
        <section className="valuation-section">
          <h2 className="valuation-title">Métodos de Valuation</h2>
          <div className="valuation-container">
            <div className="valuation-card">
              <h3>Discounted Cash Flow (DCF)</h3>
              <p>Estime o valor presente de fluxos de caixa futuros, ajustando por risco e taxa de desconto.</p>
            </div>
            <div className="valuation-card">
              <h3>Dividend Discount Model (Gordon Model)</h3>
              <p>Calcule o valor de uma ação com base em dividendos esperados e uma taxa de crescimento constante.</p>
            </div>
            <div className="valuation-card">
              <h3>Benjamin Graham Formula</h3>
              <p>Use a fórmula clássica de Graham para avaliar ações com base em lucros e crescimento.</p>
            </div>
          </div>
        </section>
        <section className="why-choose-us-section">
          <h2 className="why-choose-us-title">Por que Escolher a Vallora?</h2>
          <div className="why-choose-us-container">
            <div className="why-choose-us-card">
              <h3>Insights Precisos</h3>
              <p>Obtenha análises detalhadas com dados em tempo real.</p>
            </div>
            <div className="why-choose-us-card">
              <h3>Ferramentas Gratuitas</h3>
              <p>Acesse todas as ferramentas de valuation sem taxas.</p>
            </div>
            <div className="why-choose-us-card">
              <h3>Suporte Constante</h3>
              <p>Estamos aqui para ajudar em cada passo do seu investimento.</p>
            </div>
          </div>
          <div className="cta-button">
            <button onClick={() => handleProtectedClick('/quantitative')} className="hero-button">Experimente Agora</button>
          </div>
        </section>
        <section className="quotes-section">
          <h2 className="quotes-title">Sabedoria de Investidores</h2>
          <div className="quote-container">
            <button className="quote-button" aria-label={`${quotes[currentQuoteIndex].author} - ${quotes[currentQuoteIndex].text}`}>
              <span className="quote-author">{quotes[currentQuoteIndex].author}</span>
              <span className="quote-text">{quotes[currentQuoteIndex].text}</span>
            </button>
          </div>
        </section>
        <footer className="footer">
          <p>© 2025 Vallora. Todos os direitos reservados.</p>
          <p>Contato: <a href="mailto:support@vallora.com" className="footer-link">support@vallora.com</a></p>
        </footer>
      </main>
    </div>
  );
}

export default LandingPage;