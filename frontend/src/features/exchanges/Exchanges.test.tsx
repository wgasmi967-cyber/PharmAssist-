import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, expect, test, vi } from 'vitest';
import { Exchanges } from './Exchanges';

afterEach(() => vi.unstubAllGlobals());

test('employee selects two published assignments and sees the pending request', async () => {
  const offered = '2026-11-30/matin', requested = '2026-11-30/apres_midi';
  const rows: unknown[] = [];
  vi.stubGlobal('fetch', vi.fn(async (url: string, init?: RequestInit) => {
    if (url.endsWith('/options')) return Response.json({
      employee_id: 3, assignments: [
        { key: offered, employee_id: 3, employee: 'Marie Leroy' },
        { key: requested, employee_id: 5, employee: 'Julie Bernard' },
      ],
    });
    if (init?.method === 'POST') {
      expect(JSON.parse(String(init.body))).toEqual({ offered, requested, recipient_id: 5, reason: '' });
      rows.push({ id: 1, requester: 'Marie Leroy', recipient: 'Julie Bernard', offered, requested,
        status: 'pending_acceptance', created_at: '2026-11-30T06:00:00Z',
        expires_at: '2026-11-30T07:00:00Z', actions: ['cancel'] });
      return Response.json({ succes: true });
    }
    return Response.json({ exchanges: rows });
  }));
  render(<QueryClientProvider client={new QueryClient()}><Exchanges manager={false} /></QueryClientProvider>);
  const user = userEvent.setup();
  await user.selectOptions(await screen.findByLabelText('Mon créneau', {}, { timeout: 5000 }), offered);
  await user.selectOptions(screen.getByLabelText('Créneau du collègue'), `5/${requested}`);
  await user.click(screen.getByRole('button', { name: 'Demander l’échange' }));
  expect(await screen.findByRole('heading', { name: /En attente du collègue/ })).toBeInTheDocument();
  expect(screen.queryByRole('button', { name: 'Approuver' })).not.toBeInTheDocument();
}, 15000);
