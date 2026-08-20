import { Component, type ErrorInfo, type ReactNode } from 'react';

interface ErrorBoundaryProps {
  children: ReactNode;
  title?: string;
  description?: string;
  onReset?: () => void;
}

interface ErrorBoundaryState {
  hasError: boolean;
  error: Error | null;
  errorInfo: ErrorInfo | null;
}

export class ErrorBoundary extends Component<ErrorBoundaryProps, ErrorBoundaryState> {
  public state: ErrorBoundaryState = {
    hasError: false,
    error: null,
    errorInfo: null,
  };

  public static getDerivedStateFromError(error: Error): Partial<ErrorBoundaryState> {
    return {
      hasError: true,
      error,
    };
  }

  public componentDidCatch(error: Error, errorInfo: ErrorInfo): void {
    this.setState({ errorInfo });
    console.error('Unhandled render error caught by ErrorBoundary:', error, errorInfo);
  }

  private handleReset = (): void => {
    this.setState({ hasError: false, error: null, errorInfo: null });
    this.props.onReset?.();
  };

  public render(): ReactNode {
    const { hasError, error, errorInfo } = this.state;

    if (!hasError) {
      return this.props.children;
    }

    return (
      <div className="min-h-screen bg-[#0a0f1e] p-6 md:p-10">
        <div className="mx-auto max-w-2xl glass rounded-2xl border border-red-400/30 p-6 md:p-8">
          <h1 className="font-sora text-2xl text-white">{this.props.title ?? 'Something went wrong'}</h1>
          <p className="mt-3 text-sm text-gray-300">
            {this.props.description ?? 'An unexpected runtime error occurred. You can try reloading this section.'}
          </p>

          <div className="mt-5 rounded-lg border border-red-400/30 bg-red-500/10 px-4 py-3 text-sm text-red-200">
            {error?.message ?? 'Unknown error'}
          </div>

          <details className="mt-4 rounded-lg border border-white/10 bg-white/5 p-3 text-xs text-gray-300">
            <summary className="cursor-pointer select-none text-gray-200">Technical details</summary>
            <pre className="mt-3 overflow-x-auto whitespace-pre-wrap break-words text-[11px] leading-relaxed">
              {error?.stack ?? 'No stack trace available.'}
              {errorInfo?.componentStack ? `\n\nComponent stack:\n${errorInfo.componentStack}` : ''}
            </pre>
          </details>

          <div className="mt-6 flex flex-wrap gap-3">
            <button
              type="button"
              onClick={this.handleReset}
              className="inline-flex items-center justify-center rounded-lg border border-cyan-500/50 bg-cyan-500/15 px-4 py-2 text-sm font-medium text-[#0ea5e9] transition-colors hover:bg-cyan-500/25 cursor-pointer"
            >
              Try again
            </button>
            <button
              type="button"
              onClick={() => window.location.reload()}
              className="inline-flex items-center justify-center rounded-lg border border-white/20 bg-white/5 px-4 py-2 text-sm font-medium text-gray-200 transition-colors hover:bg-white/10"
            >
              Reload app
            </button>
          </div>
        </div>
      </div>
    );
  }
}

