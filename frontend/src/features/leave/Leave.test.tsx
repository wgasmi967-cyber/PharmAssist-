import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, expect, test, vi } from 'vitest';
import { LeaveForm, AbsenceList } from './Leave';

function wrap(ui: React.ReactNode) {
  return render(<QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false }, mutations: { retry: false } } })}>{ui}</QueryClientProvider>);
}
afterEach(() => vi.unstubAllGlobals());

test('employee leave submits their identity and displays backend result', async () => {
  const fetch = vi.fn().mockResolvedValue(new Response(JSON.stringify({ succes: true, message: 'Demande créée' })));
  vi.stubGlobal('fetch', fetch);
  wrap(<LeaveForm employee="Marie Leroy" />);
  fireEvent.change(screen.getByLabelText('Date'), { target: { value: '2025-03-21' } });
  await userEvent.click(screen.getByRole('button', { name: 'Créer la demande' }));
  expect(await screen.findByText('Demande créée')).toBeInTheDocument();
  expect(JSON.parse(fetch.mock.calls[0][1].body)).toEqual({ employe: 'Marie Leroy', date: '2025-03-21', type_absence: 'Congé payé' });
});

test('backend rejection is shown without claiming success', async () => {
  vi.stubGlobal('fetch', vi.fn().mockResolvedValue(new Response(JSON.stringify({ succes: false, erreur: 'Solde insuffisant' }))));
  wrap(<AbsenceList manager absences={[{ employe: 'Marie Leroy', date: '2025-03-21', type: 'Congé payé', statut: 'En attente', remplacant: null }]} />);
  await userEvent.click(screen.getByRole('button', { name: 'Approuver' }));
  await waitFor(() => expect(screen.getByRole('alert')).toHaveTextContent('Solde insuffisant'));
});

test('employee absence list has no approval controls', () => {
  wrap(<AbsenceList absences={[{ employe: 'Marie Leroy', date: '2025-03-21', type: 'Congé payé', statut: 'En attente', remplacant: null }]} />);
  expect(screen.queryByRole('button', { name: 'Approuver' })).not.toBeInTheDocument();
});
