import { Link } from 'react-router-dom';
import '../DashboardPage.css';

function DashboardPage() {
  return (
    <div className="dashboard-page">
      <header className="dashboard-header">
        <h1 className="dashboard-title">Vallora Dashboard</h1>
        <nav className="dashboard-nav">
          <Link to="/quantitative" className="nav-link">Quantitative Analysis</Link>
          <Link to="/wallet" className="nav-link">Wallet</Link>
          <Link to="/investor-profile" className="nav-link">Investor Profile</Link>
          <Link to="/fundamental" className="nav-link">Fundamental Analysis</Link>
          <Link to="/technical" className="nav-link">Technical Analysis</Link>
          <Link to="/b3chat" className="nav-link">B3 Chat</Link>
          <Link to="/" className="nav-link">Logout</Link>
        </nav>
      </header>
      <main className="dashboard-content">
        <p className="dashboard-welcome">Welcome! Manage your investments and explore insights.</p>
        {/* Add dynamic content or charts here later */}
      </main>
    </div>
  );
}

export default DashboardPage;