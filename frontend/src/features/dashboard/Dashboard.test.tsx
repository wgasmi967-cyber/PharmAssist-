import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, expect, test, vi } from 'vitest';
import { Dashboard } from './Dashboard';

afterEach(() => vi.unstubAllGlobals());

function setup(configured = true, failCompliance = false) {
  let history = [{ role: 'assistant', content: 'Conversation existante' }];
  const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = String(input);
    if (url.endsWith('/chat') && init?.method === 'POST') {
      history = [...history, { role: 'assistant', content: 'Analyse terminée' }];
      return new Response(JSON.stringify({ response: 'Analyse terminée', actions: [] }));
    }
    if (url.endsWith('/compliance') && failCompliance) return new Response(JSON.stringify({ detail: 'Contrôle indisponible' }), { status: 503 });
    const data = url.endsWith('/dashboard') ? {
      pharmacy: { nom: 'Pharmacie test', ville: 'Paris', horaires: '9–19' },
      metrics: { heures_planifiees_semaine: 187, heures_legales_semaine: 210 },
      employees: 6, pde: 3, compliance_score: 70, staffing: [],
    } : url.endsWith('/compliance') ? {
      rapport: { date_analyse: '28/11/2026 10:00', score_conformite: 70, total_verifications: 2, conformes: 0, violations_critiques: 1, violations_mineures: 1 },
      violations_critiques: [], violations_mineures: [], points_conformes: [],
      regles: [
        { id: 'pde', libelle: 'Présence d’un pharmacien PDE', niveau: 'rouge', source: 'current', verifications: [
          { code: 'PDE_ABSENT', message: 'Aucun PDE le lundi matin', niveau: 'rouge', type: 'violation', details: { jour: 'lundi', shift: 'matin', equipe_presente: ['Marie Leroy'] }, employees: [{ id: 3, nom: 'Marie Leroy' }], shifts: [{ jour: 'lundi', shift: 'matin' }] },
        ] },
        { id: 'conges', libelle: 'Soldes de congés', niveau: 'vert', source: 'current', verifications: [] },
        { id: 'couverture', libelle: 'Couverture hebdomadaire', niveau: 'orange', source: 'baseline', verifications: [
          { code: 'COUVERTURE_INSUFFISANTE', message: 'Couverture de référence insuffisante', niveau: 'orange', type: 'violation', details: { taux: 94 }, employees: [], shifts: [] },
        ] },
      ],
    } : url.endsWith('/chat/status') ? { configured, model: 'test-model' }
      : url.endsWith('/chat/history') ? history : {};
    return new Response(JSON.stringify(data));
  });
  vi.stubGlobal('fetch', fetchMock);
  render(<QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
    <MemoryRouter><Dashboard user={{ username: 'manager', role: 'manager', employee: null, must_change_password: false }} /></MemoryRouter>
  </QueryClientProvider>);
  return fetchMock;
}

test('dashboard shows rule severity and direct employee/shift links instead of score or staffing chart', async () => {
  setup();
  expect(await screen.findByRole('heading', { name: 'Centre de conformité' })).toBeInTheDocument();
  expect(screen.queryByText(/Score conformité|Effectif par jour|Couverture des effectifs|Règles conformes|Règles en avertissement|Règles critiques|Heures planifiées vs légales/)).not.toBeInTheDocument();
  expect(screen.getByRole('link', { name: 'Consulter les règles' })).toHaveAttribute('href', '/compliance');
  expect(await screen.findByText('Critique')).toBeInTheDocument();
  expect(screen.getByText('Avertissement')).toBeInTheDocument();
  expect(screen.getByText('Conforme')).toBeInTheDocument();
  await userEvent.click(screen.getByText('Présence d’un pharmacien PDE'));
  await userEvent.click(screen.getByText('Couverture hebdomadaire'));
  expect(screen.getByText(/Données de référence/)).toBeInTheDocument();
  const critical = screen.getByText('Aucun PDE le lundi matin').closest('article')!;
  expect(within(critical).getByRole('link', { name: 'Marie Leroy' })).toHaveAttribute('href', '/employees?employe=3');
  expect(within(critical).getByRole('link', { name: 'lundi · Matin' })).toHaveAttribute('href', '/planning?jour=lundi&shift=matin');
});

test('all five contextual actions stay available with existing history and call existing chat', async () => {
  const fetchMock = setup();
  const user = userEvent.setup();
  await screen.findByText('Conversation existante');
  const labels = ['Analyser le planning', 'Expliquer les violations de conformité', 'Identifier les conflits', 'Proposer des solutions', 'Résumer les absences'];
  for (const label of labels) {
    await user.click(screen.getByRole('button', { name: label }));
    await waitFor(() => expect(screen.getByRole('button', { name: label })).toBeEnabled());
  }
  const posts = fetchMock.mock.calls.filter(([, init]) => init?.method === 'POST');
  expect(posts).toHaveLength(5);
  for (const [, init] of posts) {
    const body = JSON.parse(String(init?.body));
    expect(body.message).toContain('tableau de bord');
    expect(body.message).toContain('sans modifier');
  }
  expect(JSON.parse(String(posts[1][1]?.body)).message).toContain('violations courantes');
  expect(JSON.parse(String(posts[3][1]?.body)).message).toContain('simulation sans remplacer le planning actuel');
  expect(JSON.parse(String(posts[4][1]?.body)).message).toContain('absences enregistrées');
}, 20000);

test('compliance errors stay visible and inactive agent disables contextual actions', async () => {
  setup(false, true);
  expect(await screen.findByRole('alert')).toHaveTextContent('Contrôle indisponible');
  expect(screen.getByRole('button', { name: 'Analyser le planning' })).toBeDisabled();
});
