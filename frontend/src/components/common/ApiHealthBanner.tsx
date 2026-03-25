import { AlertTriangle, RefreshCw } from 'lucide-react';
import { Button } from '@/components/ui/Button';
import { useApiHealth } from '@/hooks/useApiHealth';

export const ApiHealthBanner = (): JSX.Element | null => {
  const { isHealthy, isChecking, lastChecked, retryCheck } = useApiHealth();

  if (isHealthy) {
    return null;
  }

  const handleRetry = (): void => {
    void retryCheck();
  };

  return (
    <div className="px-4 md:px-6 lg:px-8 pt-3">
      <div className="glass w-full rounded-xl border border-amber-300/45 bg-amber-500/10 px-4 py-3 backdrop-blur-xl">
        <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
          <div className="flex min-w-0 items-start gap-3">
            <AlertTriangle className="mt-0.5 h-5 w-5 shrink-0 text-amber-300" aria-hidden="true" />
            <div>
              <p className="text-sm font-medium text-amber-100">Backend unavailable — some data may be outdated.</p>
              {lastChecked ? (
                <p className="mt-1 text-xs text-amber-200/80">Last checked {lastChecked.toLocaleTimeString()}</p>
              ) : null}
            </div>
          </div>

          <Button
            type="button"
            variant="secondary"
            size="sm"
            onClick={handleRetry}
            disabled={isChecking}
            className="w-full border border-amber-300/30 text-amber-100 hover:bg-amber-500/15 sm:w-auto"
          >
            <RefreshCw className={`mr-2 h-4 w-4 ${isChecking ? 'animate-spin' : ''}`} aria-hidden="true" />
            {isChecking ? 'Checking...' : 'Retry'}
          </Button>
        </div>
      </div>
    </div>
  );
};

ApiHealthBanner.displayName = 'ApiHealthBanner';
