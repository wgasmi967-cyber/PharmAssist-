import { useMutation, useQueryClient, type QueryClient } from '@tanstack/react-query';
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
    onSuccess: (_result, { path }) => {
      return invalidateActionQueries(cache, path);
    },
  });
}

export function invalidateActionQueries(cache: QueryClient, path: string) {
  const attendance = (key: string) => key === 'attendance' || key.startsWith('attendance-');
  const groups = path.startsWith('/absences')
    ? ['absences', 'portal', 'notifications', 'employees', 'planning', 'compliance', 'alerts', 'dashboard', 'exchanges', 'exchange-options', 'history']
    : path.startsWith('/exchanges')
      ? ['exchanges', 'exchange-options', 'planning', 'portal', 'notifications', 'compliance', 'dashboard', 'history']
      : path.startsWith('/notifications') ? ['notifications']
        : path.startsWith('/chat') ? ['chat-history']
          : ['/planning', '/reset'].some(prefix => path.startsWith(prefix))
            ? ['planning', 'portal', 'notifications', 'absences', 'employees', 'exchanges', 'exchange-options', 'compliance', 'alerts', 'dashboard', 'history'] : ['history'];
  const affectsAttendance = ['/attendance', '/absences', '/exchanges', '/planning', '/reset'].some(prefix => path.startsWith(prefix));
  return cache.invalidateQueries({ predicate: query => {
    const key = String(query.queryKey[0]);
    return (affectsAttendance && attendance(key)) || groups.includes(key);
  } });
}
