import { Component, type ErrorInfo, type ReactNode } from 'react';
import { AlertTriangle, RefreshCw } from 'lucide-react';

interface State {
  hasError: boolean;
  message: string;
}

export class ErrorBoundary extends Component<{ children: ReactNode }, State> {
  state: State = { hasError: false, message: '' };

  static getDerivedStateFromError(error: Error): State {
    return {
      hasError: true,
      message: error.message || 'An unexpected interface error occurred.',
    };
  }

  componentDidCatch(error: Error, info: ErrorInfo) {
    // Keep console logging free of tokens or request headers.
    console.error('SafeSite AI UI error boundary caught:', error.name, info.componentStack);
  }

  render() {
    if (this.state.hasError) {
      return (
        <div
          style={{
            minHeight: '100vh',
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'center',
            background: 'var(--bg-page)',
            padding: 24,
          }}
        >
          <div
            style={{
              maxWidth: 460,
              width: '100%',
              background: 'var(--bg-surface)',
              border: '1px solid var(--border)',
              borderRadius: 14,
              padding: 28,
              borderTop: '4px solid var(--orange-500)',
              boxShadow: 'var(--shadow-lg)',
            }}
          >
            <div style={{ display: 'flex', alignItems: 'center', gap: 10, marginBottom: 12 }}>
              <AlertTriangle size={22} color="var(--orange-500)" />
              <h1 style={{ fontSize: 18, margin: 0, color: 'var(--text-heading)' }}>
                Something went wrong in the UI
              </h1>
            </div>
            <p style={{ fontSize: 13.5, color: 'var(--text-secondary)', marginBottom: 20 }}>
              {this.state.message}
            </p>
            <button
              type="button"
              className="btn btn-primary"
              onClick={() => window.location.assign('/')}
            >
              <RefreshCw size={15} /> Reload Dashboard
            </button>
          </div>
        </div>
      );
    }
    return this.props.children;
  }
}
