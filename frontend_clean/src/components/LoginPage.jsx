import { useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { Client, Account, Databases, ID } from 'appwrite';
import '../LoginPage.css';
import ErrorBoundary from './ErrorBoundary';

// Initialize Appwrite client
const client = new Client()
  .setEndpoint(import.meta.env.VITE_APPWRITE_ENDPOINT) // e.g., 'https://fra.cloud.appwrite.io/v1'
  .setProject(import.meta.env.VITE_APPWRITE_PROJECT_ID);
const account = new Account(client);

// Generate a valid document ID (max 36 chars, alphanumeric, hyphen, underscore)
const generateValidDocumentId = () => {
  const timestamp = Date.now().toString(36); // Base-36 timestamp
  const random = Math.random().toString(36).substr(2, 8); // 8 random chars
  return `${timestamp}-${random}`.substring(0, 36); // Ensure max 36 chars
};

function LoginPage() {
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [error, setError] = useState('');
  const [isLogin, setIsLogin] = useState(true);
  const [showPassword, setShowPassword] = useState(false); // Password visibility toggle
  const [rememberMe, setRememberMe] = useState(false); // Remember Me checkbox
  const [isLoading, setIsLoading] = useState(false); // Loading state
  const navigate = useNavigate();

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError('');
    setIsLoading(true);
    try {
      console.log('Attempting', isLogin ? 'login' : 'signup', 'with', email);
      let session;
      if (isLogin) {
        session = await account.createEmailPasswordSession(email, password);
        console.log('Login session created:', session);
      } else {
        const user = await account.create(ID.unique(), email, password, email);
        if (user) setError('Signup successful! Please check your email to verify your account.');
        session = await account.createEmailPasswordSession(email, password);
        console.log('Signup and session created:', session);
      }

      const database = new Databases(client, import.meta.env.VITE_APPWRITE_DATABASE_ID);
      const documentId = generateValidDocumentId();
      await database.createDocument(
        import.meta.env.VITE_APPWRITE_USERS_COLLECTION_ID,
        documentId,
        { email, createdAt: new Date().toISOString() },
        ['role:member']
      );
      console.log('Profile created with ID:', documentId, 'navigating to /dashboard');
      navigate('/dashboard');
    } catch (err) {
      console.error('Authentication or profile error:', err);
      if (err.code === 429) { // Rate limit exceeded
        setError('Rate limit exceeded. Please wait a few minutes and try again.');
      } else if (err.message.includes('Invalid `documentId`')) {
        setError('Invalid document ID generated. Please try again or contact support.');
      } else if (err.message.includes('missing scope (account)')) {
        setError('Authentication failed. Please ensure you are not already logged in or try again.');
      } else {
        setError(err.message || 'An unexpected error occurred. Please check your credentials and try again.');
      }
    } finally {
      setIsLoading(false);
    }
  };

  return (
    <ErrorBoundary>
      <div className="login-page">
        <header className="header">
          <img src="/logo.png" alt="Vallora Logo" className="logo" />
          <nav className="nav">
            <Link to="/" className="nav-link">Home</Link>
          </nav>
        </header>
        <main className="main-content">
          <section className="login-section">
            <h1 className="login-title">{isLogin ? 'Login' : 'Sign Up'}</h1>
            <form onSubmit={handleSubmit} className="login-form">
              <div className="form-group">
                <input
                  type="email"
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  placeholder="Email Address"
                  required
                  className="input-field"
                />
              </div>
              <div className="form-group password-field">
                <input
                  type={showPassword ? 'text' : 'password'}
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  placeholder="Password"
                  required
                  className="input-field"
                />
                <button
                  type="button"
                  className="toggle-password"
                  onClick={() => setShowPassword(!showPassword)}
                >
                  {showPassword ? 'Hide' : 'Show'}
                </button>
              </div>
              <div className="form-options">
                <label className="remember-me">
                  <input
                    type="checkbox"
                    checked={rememberMe}
                    onChange={(e) => setRememberMe(e.target.checked)}
                  />
                  Remember Me
                </label>
                <Link to="/forgot-password" className="forgot-password">
                  Forgot Password?
                </Link>
              </div>
              {error && <p className="error-message">{error}</p>}
              <button type="submit" className="login-button" disabled={isLoading}>
                {isLoading ? 'Loading...' : isLogin ? 'Login' : 'Sign Up'}
              </button>
              <p className="toggle-link">
                {isLogin ? 'Need an account? ' : 'Already have an account? '}
                <button
                  type="button"
                  className="toggle-link-button"
                  onClick={() => setIsLogin(!isLogin)}
                >
                  {isLogin ? 'Sign Up' : 'Login'}
                </button>
              </p>
            </form>
          </section>
        </main>
        <footer className="footer">
          <p>© 2025 Vallora. Todos os direitos reservados.</p>
          <p>Contato: <a href="mailto:support@vallora.com" className="footer-link">support@vallora.com</a></p>
        </footer>
      </div>
    </ErrorBoundary>
  );
}

export default LoginPage;