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
      : url.endsWith('/chat/status') ? { configured: true, model: 'test-model' }
        : url.endsWith('/chat/history') ? []
          : { notifications: [], non_lues: 0 };
    return new Response(JSON.stringify(data));
  }));
  render(<QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}><MemoryRouter initialEntries={['/employees']}><App /></MemoryRouter></QueryClientProvider>);
  expect(await screen.findByRole('heading', { name: 'Mon espace' })).toBeInTheDocument();
  expect(screen.queryByRole('link', { name: 'Équipe' })).not.toBeInTheDocument();
});

test('manager gets shared prototype header, metrics and work-area navigation', async () => {
  vi.stubGlobal('fetch', vi.fn(async (url: string) => {
    const data = url.endsWith('/auth/me') ? { username: 'manager', role: 'manager', employee: null }
      : url.endsWith('/dashboard') ? {
        pharmacy: { nom: 'Pharmacie Centrale', ville: 'Paris', horaires: '09:00–19:00' },
        metrics: { taux_couverture: 92, absences_ce_mois: 2, alertes_actives: 1 },
        employees: 8, pde: 3, compliance_score: 96, staffing: [],
      }
      : url.endsWith('/chat/status') ? { configured: true, model: 'test-model' }
        : url.endsWith('/chat/history') ? [] : {};
    return new Response(JSON.stringify(data));
  }));
  render(<QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}><MemoryRouter initialEntries={['/chat']}><App /></MemoryRouter></QueryClientProvider>);
  expect(await screen.findByRole('heading', { name: /PharmAssist — Tableau de bord RH/ })).toBeInTheDocument();
  expect(await screen.findByText('Pharmacie Centrale')).toBeInTheDocument();
  expect(screen.getByText('Taux de couverture')).toBeInTheDocument();
  expect(screen.queryByText('Score conformité')).not.toBeInTheDocument();
  expect(screen.getByRole('navigation', { name: 'Navigation principale' })).toHaveTextContent('Planning');
});

test('temporary password only shows the required password change', async () => {
  vi.stubGlobal('fetch', vi.fn(async () => new Response(JSON.stringify({
    username: 'alice', role: 'employee', employee: 'Alice', must_change_password: true,
  }))));
  render(<QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}><MemoryRouter initialEntries={['/portal']}><App /></MemoryRouter></QueryClientProvider>);
  expect(await screen.findByRole('heading', { name: 'Choisir votre mot de passe' })).toBeInTheDocument();
  expect(screen.queryByRole('navigation', { name: 'Navigation principale' })).not.toBeInTheDocument();
  expect(screen.queryByRole('heading', { name: 'Mon espace' })).not.toBeInTheDocument();
});
