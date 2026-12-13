import { Component, ReactNode } from "react";

interface Props {
  children: ReactNode;
  fallback?: ReactNode;
  name?: string;
}

interface State {
  hasError: boolean;
  error: Error | null;
}

export class ErrorBoundary extends Component<Props, State> {
  state: State = { hasError: false, error: null };

  static getDerivedStateFromError(error: Error): State {
    return { hasError: true, error };
  }

  componentDidCatch(error: Error, errorInfo: React.ErrorInfo) {
    console.error(`ErrorBoundary [${this.props.name || 'Unknown'}] caught:`, error, errorInfo);
  }

  render() {
    if (this.state.hasError) {
      if (this.props.fallback) {
        return this.props.fallback;
      }
      return (
        <div style={{
          padding: 24,
          textAlign: 'center',
          color: 'var(--accent-red)',
          background: 'color-mix(in srgb, var(--accent-red) 10%, transparent)',
          border: '1px solid color-mix(in srgb, var(--accent-red) 35%, transparent)',
          borderRadius: 8,
          margin: 16
        }}>
          <h3>Error in {this.props.name || 'Component'}</h3>
          <pre style={{ textAlign: 'left', fontSize: '0.7rem', overflow: 'auto', maxHeight: 200 }}>
            {this.state.error?.message}
            {this.state.error?.stack}
          </pre>
        </div>
      );
    }
    return this.props.children;
  }
}