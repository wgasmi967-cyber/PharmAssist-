import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, expect, test, vi } from 'vitest';
import { Team } from './Team';

afterEach(() => { vi.unstubAllGlobals(); vi.restoreAllMocks(); });

test('compliance employee link opens the affected employee and can restore full team', async () => {
  vi.spyOn(HTMLElement.prototype, 'getBoundingClientRect').mockReturnValue({ width: 600, height: 300, top: 0, left: 0, right: 600, bottom: 300, x: 0, y: 0, toJSON: () => ({}) });
  vi.stubGlobal('ResizeObserver', class { observe() {} unobserve() {} disconnect() {} });
  vi.stubGlobal('fetch', vi.fn(async (input: RequestInfo | URL) => new Response(JSON.stringify(
    String(input).endsWith('/employees') ? [
      { id: 1, nom: 'Sophie Martin', role: 'PDE', qualifie: true, heures_semaine: 35, jours_conge_restants: 12, disponibilites: ['lundi'] },
      { id: 3, nom: 'Marie Leroy', role: 'Préparatrice', qualifie: false, heures_semaine: 35, jours_conge_restants: 15, disponibilites: ['lundi'] },
    ] : []
  ))));
  render(<QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
    <MemoryRouter initialEntries={['/team?employe=3']}><Team /></MemoryRouter>
  </QueryClientProvider>);
  expect(await screen.findByRole('heading', { name: 'Marie Leroy' })).toBeInTheDocument();
  expect(screen.queryByRole('heading', { name: 'Sophie Martin' })).not.toBeInTheDocument();
  await userEvent.click(screen.getByRole('link', { name: 'Voir toute l’équipe' }));
  expect(await screen.findByRole('heading', { name: 'Sophie Martin' })).toBeInTheDocument();
});
