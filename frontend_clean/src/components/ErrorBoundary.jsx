import { Component } from 'react';

  class ErrorBoundary extends Component {
    state = { hasError: false, error: null };

    static getDerivedStateFromError(error) {
      return { hasError: true, error };
    }

    render() {
      if (this.state.hasError) {
        return (
          <div className="error-boundary">
            <h2 className="error-title">Something Went Wrong</h2>
            <p className="error-message">{this.state.error.message}</p>
            <button
              className="error-retry"
              onClick={() => this.setState({ hasError: false, error: null })}
            >
              Try Again
            </button>
          </div>
        );
      }
      return this.props.children;
    }
  }

  export default ErrorBoundary;