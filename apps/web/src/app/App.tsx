import { useEffect, useState } from 'react';
import { Link, Navigate, Route, Routes, useLocation } from 'react-router-dom';
import { useQueryClient } from '@tanstack/react-query';
import AiAnalystPage from '../pages/AiAnalystPage';
import CompanyPage from '../pages/CompanyPage';
import CompetitionPage from '../pages/CompetitionPage';
import DashboardPage from '../pages/DashboardPage';
import LoginPage from '../pages/LoginPage';
import PortfolioPage from '../pages/PortfolioPage';
import ValuationPage from '../pages/ValuationPage';
import WatchlistPage from '../pages/WatchlistPage';
import { getCurrentUser, isAuthConfigured, signOutCurrent } from '../lib/auth';

const navItems = [
  { to: '/', label: 'Dashboard' },
  { to: '/portfolio', label: 'Portfolios' },
  { to: '/competition', label: 'Competition' },
  { to: '/company/PETR4', label: 'Company Analysis' },
  { to: '/valuation/PETR4', label: 'Valuation' },
  { to: '/watchlist', label: 'Browse Stocks' },
  { to: '/ai-analyst', label: 'AI Analyst' },
];

export default function App() {
  const location = useLocation();
  const queryClient = useQueryClient();
  const [user, setUser] = useState<{ id: string; email: string | null } | null>(null);
  const [loadingUser, setLoadingUser] = useState(true);
  const [sidebarCollapsed, setSidebarCollapsed] = useState(false);

  useEffect(() => {
    getCurrentUser()
      .then(setUser)
      .finally(() => setLoadingUser(false));
  }, [location.pathname]);

  useEffect(() => {
    queryClient.clear();
  }, [user?.id, queryClient]);

  async function handleLogout() {
    await signOutCurrent();
    setUser(null);
  }

  const authConfigured = isAuthConfigured();
  const mustLogin = authConfigured && !loadingUser && !user && location.pathname !== '/login';
  const loggedOnLoginPage = authConfigured && !loadingUser && !!user && location.pathname === '/login';

  return (
    <div className="min-h-screen bg-bg text-white">
      <div className={`grid min-h-screen ${sidebarCollapsed ? 'grid-cols-[72px_1fr]' : 'grid-cols-[260px_1fr]'}`}>
        <aside className="border-r border-slate-800 bg-panel/70 p-4">
          <div className="flex items-center justify-between">
            <h1 className={`font-semibold tracking-tight text-accent ${sidebarCollapsed ? 'text-lg' : 'text-xl'}`}>{sidebarCollapsed ? 'V' : 'Vallora'}</h1>
            <button type="button" onClick={() => setSidebarCollapsed((v) => !v)} className="rounded border border-slate-700 px-2 py-1 text-xs">
              {sidebarCollapsed ? '>' : '<'}
            </button>
          </div>
          {!sidebarCollapsed ? <p className="mt-2 text-sm text-muted">Financial Intelligence Platform</p> : null}
          <nav className="mt-8 space-y-2">
            {navItems.map((item) => (
              <Link key={item.to} to={item.to} className="block rounded-lg px-3 py-2 text-sm text-slate-200 transition hover:bg-slate-800">
                {sidebarCollapsed ? item.label.slice(0, 1) : item.label}
              </Link>
            ))}
          </nav>
        </aside>
        <main className="p-8">
          {mustLogin ? <Navigate to="/login" replace /> : null}
          {loggedOnLoginPage ? <Navigate to="/" replace /> : null}
          <div className="mb-4 flex items-center justify-end gap-2">
            {user ? (
              <>
                <span className="text-xs text-muted">{user.email || user.id.slice(0, 8)}</span>
                <button type="button" onClick={handleLogout} className="rounded border border-slate-700 px-2 py-1 text-xs">Logout</button>
              </>
            ) : (
              <Link to="/login" className="rounded border border-slate-700 px-2 py-1 text-xs">Login</Link>
            )}
          </div>
          <Routes>
            <Route path="/" element={<DashboardPage />} />
            <Route path="/portfolio" element={<PortfolioPage />} />
            <Route path="/competition" element={<CompetitionPage />} />
            <Route path="/login" element={<LoginPage />} />
            <Route path="/company/:symbol" element={<CompanyPage />} />
            <Route path="/valuation/:symbol" element={<ValuationPage />} />
            <Route path="/watchlist" element={<WatchlistPage />} />
            <Route path="/ai-analyst" element={<AiAnalystPage />} />
          </Routes>
        </main>
      </div>
    </div>
  );
}
