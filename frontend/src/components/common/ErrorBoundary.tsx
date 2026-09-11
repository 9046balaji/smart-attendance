import { Component, type ErrorInfo, type ReactNode } from 'react';

/**
 * Two problems this rewrite fixes, both of which produced "the page returns
 * 200 but renders nothing":
 *
 * 1. THE BOUNDARY NEVER RESET. `hasError` was set once and never cleared, so
 *    after any render error the app stayed on the error screen for the rest of
 *    the session. Navigating elsewhere did nothing. Now `resetKey` (the route
 *    path) clears the error whenever it changes, so moving to another page
 *    recovers automatically.
 *
 * 2. IT DESTROYED THE WHOLE APP. The only instance wrapped <Routes>, so one
 *    bad page took out the sidebar and header too — leaving the user with no
 *    navigation and no way back except a manual reload. `variant="inline"`
 *    renders inside the content area so the shell survives, and AppLayout now
 *    mounts one of these around the outlet.
 */

interface ErrorBoundaryProps {
  children: ReactNode;
  title?: string;
  description?: string;
  onReset?: () => void;
  /** Changing this value clears the error. Pass the route path. */
  resetKey?: string | number;
  /** 'page' fills the viewport (app root); 'inline' sits inside the shell. */
  variant?: 'page' | 'inline';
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
    return { hasError: true, error };
  }

  public componentDidCatch(error: Error, errorInfo: ErrorInfo): void {
    this.setState({ errorInfo });
    console.error('Unhandled render error caught by ErrorBoundary:', error, errorInfo);
  }

  public componentDidUpdate(previous: ErrorBoundaryProps): void {
    // Recover on navigation. Without this the boundary latches on for the rest
    // of the session and every subsequent page looks broken too.
    if (this.state.hasError && previous.resetKey !== this.props.resetKey) {
      this.handleReset();
    }
  }

  private handleReset = (): void => {
    this.setState({ hasError: false, error: null, errorInfo: null });
    this.props.onReset?.();
  };

  public render(): ReactNode {
    const { hasError, error, errorInfo } = this.state;
    const { variant = 'page' } = this.props;

    if (!hasError) return this.props.children;

    return (
      <div
        role="alert"
        className={
          variant === 'inline'
            ? 'w-full py-s8'
            : 'min-h-screen bg-ground p-s6'
        }
      >
        <div className="mx-auto max-w-2xl rounded-card border border-critical-line bg-surface p-s6 shadow-e2">
          <h1 className="font-display text-xl font-bold text-content">
            {this.props.title ?? 'This page could not be displayed'}
          </h1>
          <p className="mt-s2 text-sm text-content-2">
            {this.props.description ??
              'The page failed while rendering. The rest of the app is still usable — pick another page from the sidebar, or try again.'}
          </p>

          <div className="mt-s4 rounded-control border border-critical-line bg-critical-soft px-s4 py-s3 font-data text-xs text-critical">
            {error?.message ?? 'Unknown error'}
          </div>

          <details className="mt-s3 rounded-control border border-line bg-surface-2 p-s3 text-xs text-content-2">
            <summary className="cursor-pointer select-none text-content">Technical details</summary>
            <pre className="mt-s3 overflow-x-auto whitespace-pre-wrap break-words font-data text-[11px] leading-relaxed">
              {error?.stack ?? 'No stack trace available.'}
              {errorInfo?.componentStack ? `\n\nComponent stack:\n${errorInfo.componentStack}` : ''}
            </pre>
          </details>

          <div className="mt-s6 flex flex-wrap gap-s3">
            <button
              type="button"
              onClick={this.handleReset}
              className="inline-flex items-center justify-center rounded-control bg-accent px-s4 py-s2 text-sm font-semibold text-accent-text transition-colors duration-micro ease-out hover:bg-accent-hover"
            >
              Try again
            </button>
            <button
              type="button"
              onClick={() => window.location.reload()}
              className="inline-flex items-center justify-center rounded-control border border-line bg-surface-2 px-s4 py-s2 text-sm font-medium text-content-2 transition-colors duration-micro ease-out hover:border-line-strong hover:text-content"
            >
              Reload app
            </button>
          </div>
        </div>
      </div>
    );
  }
}
