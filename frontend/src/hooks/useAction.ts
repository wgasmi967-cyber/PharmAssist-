import { useMutation, useQueryClient } from '@tanstack/react-query';
import { api } from '../services/api';
import type { Outcome } from '../types/domain';

export function useAction<T extends Outcome = Outcome>() {
  const cache = useQueryClient();
  return useMutation({
    mutationFn: async ({ path, body, method = 'POST' }: { path: string; body?: unknown; method?: string }) => {
      const result = await api<T>(path, method, body);
      if (result.succes === false || result.erreur) throw new Error(result.erreur ?? 'Action refusée');
      return result;
    },
    onSuccess: () => cache.invalidateQueries(),
  });
}
