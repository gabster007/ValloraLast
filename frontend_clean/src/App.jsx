import { useState, useEffect } from 'react';
import { BrowserRouter as Router, Routes, Route, Navigate } from 'react-router-dom';
import { Client, Account } from 'appwrite';
import LandingPage from './components/LandingPage.jsx';
import FundamentalAnalysis from './components/FundamentalAnalysis.jsx';
import B3Chat from './components/B3Chat.jsx';
import QuantitativeAnalysis from './components/QuantitativeAnalysis.jsx';
import Wallet from './components/Wallet.jsx';
import LoginPage from './components/LoginPage.jsx';
import DashboardPage from './components/DashboardPage.jsx';
import InvestorProfilePage from './components/InvestorProfilePage.jsx';
import './index.css';

// Initialize Appwrite client
const client = new Client()
  .setEndpoint(import.meta.env.VITE_APPWRITE_ENDPOINT)
  .setProject(import.meta.env.VITE_APPWRITE_PROJECT_ID);
const account = new Account(client);

function ProtectedRoute({ children }) {
  const [isAuthenticated, setIsAuthenticated] = useState(null);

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

  if (isAuthenticated === null) {
    return <div className="min-h-screen bg-dark-bg p-4 sm:p-8 flex items-center justify-center">Loading...</div>;
  }

  return isAuthenticated ? children : <Navigate to="/login" replace />;
}

function App() {
  return (
    <Router>
      <div className="min-h-screen bg-dark-bg p-4 sm:p-8">
        <div className="max-w-7xl mx-auto">
          <Routes>
            <Route path="/" element={<LandingPage />} />
            <Route path="/login" element={<LoginPage />} />
            <Route
              path="/dashboard"
              element={
                <ProtectedRoute>
                  <DashboardPage />
                </ProtectedRoute>
              }
            />
            <Route
              path="/investor-profile"
              element={
                <ProtectedRoute>
                  <InvestorProfilePage />
                </ProtectedRoute>
              }
            />
            <Route
              path="/fundamental"
              element={
                <ProtectedRoute>
                  <div className="p-4">
                    <h1 className="text-4xl font-bold text-text-light mb-8 text-center tracking-tight">
                      Fundamental Analysis
                    </h1>
                    <FundamentalAnalysis />
                  </div>
                </ProtectedRoute>
              }
            />
            <Route
              path="/technical"
              element={
                <ProtectedRoute>
                  <div className="container mx-auto p-4 text-center mt-10">
                    <h1 className="text-2xl font-bold text-text-light">
                      Technical Analysis - Under Development
                    </h1>
                  </div>
                </ProtectedRoute>
              }
            />
            <Route
              path="/quantitative"
              element={
                <ProtectedRoute>
                  <div className="p-4">
                    <h1 className="text-4xl font-bold text-text-light mb-8 text-center tracking-tight">
                      Quantitative Analysis
                    </h1>
                    <QuantitativeAnalysis />
                  </div>
                </ProtectedRoute>
              }
            />
            <Route
              path="/b3chat"
              element={
                <ProtectedRoute>
                  <B3Chat />
                </ProtectedRoute>
              }
            />
            <Route
              path="/wallet"
              element={
                <ProtectedRoute>
                  <div className="p-4">
                    <h1 className="text-4xl font-bold text-text-light mb-8 text-center tracking-tight">
                      Carteira
                    </h1>
                    <Wallet />
                  </div>
                </ProtectedRoute>
              }
            />
          </Routes>
        </div>
      </div>
    </Router>
  );
}

export default App;