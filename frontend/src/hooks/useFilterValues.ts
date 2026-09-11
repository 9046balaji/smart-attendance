import { useMemo } from 'react';
import { useSearchParams } from 'react-router-dom';
import type { FilterDef } from '@/components/ui/FilterBar';

/**
 * Reads the current FilterBar values out of the URL.
 *
 * Lives here rather than in FilterBar.tsx because a module exporting both a
 * component and a hook breaks React Fast Refresh.
 */
export function useFilterValues(filters: FilterDef[] = []): Record<string, string> {
  const [params] = useSearchParams();

  return useMemo(() => {
    const values: Record<string, string> = {};
    for (const filter of filters) {
      const value = params.get(filter.key);
      if (value) values[filter.key] = value;
    }
    const q = params.get('q');
    if (q) values.q = q;
    return values;
  }, [params, filters]);
}
