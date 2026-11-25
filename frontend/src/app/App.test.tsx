import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, expect, test, vi } from 'vitest';
import { App } from './App';

afterEach(() => vi.unstubAllGlobals());

test('employee opening manager URL is sent to own portal', async () => {
  vi.stubGlobal('fetch', vi.fn(async (url: string) => {
    const data = url.endsWith('/auth/me') ? { username: 'marie', role: 'employee', employee: 'Marie Leroy' }
      : url.endsWith('/portal') ? { employe: 'Marie Leroy', role: 'Préparatrice', solde_conges: 15, shifts_semaine: [], mes_absences: [] }
      : { notifications: [], non_lues: 0 };
    return new Response(JSON.stringify(data));
  }));
  render(<QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}><MemoryRouter initialEntries={['/employees']}><App /></MemoryRouter></QueryClientProvider>);
  expect(await screen.findByRole('heading', { name: 'Mon espace' })).toBeInTheDocument();
  expect(screen.queryByRole('link', { name: 'Équipe' })).not.toBeInTheDocument();
});
