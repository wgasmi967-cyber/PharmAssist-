import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, expect, test, vi } from 'vitest';
import { Attendance } from './Attendance';

afterEach(() => vi.unstubAllGlobals());

const open = {
  id: 7, employee: 'Marie Leroy', day: '2026-11-30', planned_shift: '2026-11-30/matin',
  planned_start: '2026-11-30T07:00:00Z', planned_end: '2026-11-30T11:00:00Z',
  clock_in_at: '2026-11-30T07:00:00Z', clock_out_at: null, elapsed_minutes: null,
  variance_minutes: null, status: 'clocked_in', anomalies: [], history: [],
};

test('scanned QR requires explicit FINISH for the employee’s open record', async () => {
  let records: unknown[] = [open];
  const fake = vi.fn(async (url: string, init?: RequestInit) => {
    if (url.endsWith('/events')) {
      expect(JSON.parse(String(init?.body))).toEqual({ token: 'synthetic', event: 'FINISH', record_id: 7 });
      records = [{ ...open, clock_out_at: '2026-11-30T11:00:00Z', elapsed_minutes: 240, variance_minutes: 0, status: 'pending_review' }];
      return Response.json({ succes: true });
    }
    return Response.json({ records });
  });
  vi.stubGlobal('fetch', fake);
  render(<QueryClientProvider client={new QueryClient()}>
    <MemoryRouter initialEntries={['/attendance#qr=synthetic']}><Attendance manager={false} /></MemoryRouter>
  </QueryClientProvider>);
  const finish = await screen.findByRole('button', { name: 'Pointer le départ' });
  await waitFor(() => expect(finish).toBeEnabled(), { timeout: 5000 });
  expect(screen.queryByRole('button', { name: 'Pointer l’arrivée' })).not.toBeInTheDocument();
  expect(fake.mock.calls.every(([path]) => !path.endsWith('/events'))).toBe(true);
  await userEvent.click(finish);
  expect(await screen.findByText('Présence écoulée : 240 min · Écart de durée : 0 min')).toBeInTheDocument();
  expect(screen.queryByRole('button', { name: 'Pointer le départ' })).not.toBeInTheDocument();
}, 15000);
