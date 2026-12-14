import { QueryClient } from '@tanstack/react-query';
import { describe, expect, it } from 'vitest';
import { invalidateActionQueries } from './useAction';

describe('action query refresh', () => {
  it.each([
    ['/absences', ['absences', 'portal', 'notifications', 'attendance-timesheets', 'attendance-month-status']],
    ['/attendance/manual', ['attendance', 'attendance-timesheets', 'attendance-month-status']],
    ['/exchanges/1/approve', ['exchanges', 'exchange-options', 'planning', 'attendance-timesheets']],
  ])('%s refreshes dependent views without refetching identity or accounts', async (path, affected) => {
    const client = new QueryClient();
    const unrelated = ['me', 'employee-accounts', 'chat-history', 'chat-status'];
    for (const key of [...affected, ...unrelated]) client.setQueryData([key], {});
    await invalidateActionQueries(client, path);
    for (const key of affected) expect(client.getQueryState([key])?.isInvalidated).toBe(true);
    for (const key of unrelated) expect(client.getQueryState([key])?.isInvalidated).toBe(false);
    client.clear();
  });

  it('clearing chat refreshes only its history', async () => {
    const client = new QueryClient();
    client.setQueryData(['chat-history'], []);
    client.setQueryData(['portal'], {});
    await invalidateActionQueries(client, '/chat/history');
    expect(client.getQueryState(['chat-history'])?.isInvalidated).toBe(true);
    expect(client.getQueryState(['portal'])?.isInvalidated).toBe(false);
    client.clear();
  });
});
