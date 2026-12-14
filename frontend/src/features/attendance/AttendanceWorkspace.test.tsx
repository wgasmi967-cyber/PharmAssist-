import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, expect, test, vi } from 'vitest';
import { Attendance } from './Attendance';
import { monthISO, todayISO } from './types';

afterEach(() => vi.unstubAllGlobals());

const record = {
  id: 7, employee_id: 3, employee: 'Marie Leroy', day: todayISO(), planned_shift: null,
  planned_start: null, planned_end: null, clock_in_at: todayISO() + 'T08:00:00Z',
  clock_out_at: todayISO() + 'T12:00:00Z', original_clock_in_at: null, original_clock_out_at: null,
  elapsed_minutes: 240, variance_minutes: null, status: 'pending_review', anomalies: ['unscheduled'],
  validated_at: null, history: [],
};
const normal = { ...record, id: 8, employee_id: 5, employee: 'Julie Bernard', anomalies: [], status: 'validated' };
const sheet = {
  employee_id: 3, employee: 'Marie Leroy', attendance_ids: [7], actual_seconds: 18000,
  planned_seconds: 14400, positive_difference_seconds: 3600, negative_difference_seconds: 0,
  pending_count: 0, open_count: 0, incomplete_count: 0, missing_shift_count: 0,
  approved_absences: [], planned_reference: 'current_published', contractual_reference: 'unavailable',
  approved_additional_seconds: 0, additional_hours: [],
};

function renderManager(fetchMock: ReturnType<typeof vi.fn>) {
  vi.stubGlobal('fetch', fetchMock);
  render(<QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
    <MemoryRouter><Attendance manager /></MemoryRouter>
  </QueryClientProvider>);
}

test('manager sees missing attendance without a record and can filter normal records', async () => {
  const fake = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = String(input);
    if (init?.method === 'POST') return Response.json({ succes: true });
    if (url.includes('/attendance/exceptions?')) return Response.json({
      period: 'week', period_start: todayISO(), period_end: '9999-12-31', timezone: 'Africa/Tunis',
      exceptions: [
        { attendance_id: 7, employee_id: 3, employee: 'Marie Leroy', day: todayISO(), planned_shift: null,
          planned_start: null, planned_end: null, status: 'pending_review', reasons: ['unscheduled'] },
        { attendance_id: null, employee_id: 3, employee: 'Marie Leroy', day: todayISO(), planned_shift: todayISO() + '/matin',
          planned_start: todayISO() + 'T07:00:00Z', planned_end: todayISO() + 'T11:00:00Z', status: 'incomplete', reasons: ['missing_start'] },
      ],
    });
    if (url.endsWith('/attendance/correction-requests')) return Response.json({ proposals: [] });
    if (url.endsWith('/employees')) return Response.json([{ id: 3, nom: 'Marie Leroy' }, { id: 5, nom: 'Julie Bernard' }]);
    return Response.json({ records: [record, normal] });
  });
  renderManager(fake);
  expect(await screen.findByText(/Présence attendue sans pointage/)).toBeInTheDocument();
  expect(screen.getAllByText(/Hors planning/).length).toBeGreaterThan(0);
  await userEvent.selectOptions(screen.getByLabelText('Filtre'), 'normal');
  expect(screen.getByRole('heading', { name: /Julie Bernard.*Validé/ })).toBeInTheDocument();
  expect(screen.queryByRole('heading', { name: /Marie Leroy.*À examiner/ })).not.toBeInTheDocument();
  await userEvent.click(screen.getByRole('button', { name: 'Valider les pointages normaux du mois' }));
  await userEvent.click(screen.getByRole('button', { name: 'Confirmer la validation' }));
  await waitFor(() => expect(fake.mock.calls.some(([url, init]) => String(url).includes('/validate-normal') && init?.method === 'POST')).toBe(true));
});

test('timesheet shows source durations and submits partial additional-hours decision in seconds', async () => {
  const fake = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = String(input);
    if (url.endsWith('/attendance/additional-hours') && init?.method === 'POST') return Response.json({ succes: true });
    if (url.includes('/attendance/timesheets?')) return Response.json({
      period: url.includes('period=day') ? 'day' : 'week', period_start: todayISO(),
      period_end: '9999-12-31', timezone: 'Africa/Tunis', employees: [sheet],
    });
    if (url.includes('/attendance/additional-hours?')) return Response.json({ decisions: [] });
    if (url.endsWith('/attendance/correction-requests')) return Response.json({ proposals: [] });
    if (url.endsWith('/employees')) return Response.json([{ id: 3, nom: 'Marie Leroy' }]);
    if (url.includes('/attendance/exceptions?')) return Response.json({ period_start: todayISO(), period_end: '9999-12-31', timezone: 'Africa/Tunis', exceptions: [] });
    return Response.json({ records: [record] });
  });
  renderManager(fake);
  await userEvent.click(screen.getByRole('button', { name: 'Feuilles de temps' }));
  await userEvent.click(await screen.findByRole('button', { name: 'Voir' }));
  expect(await screen.findByText('Contractuel')).toBeInTheDocument();
  const review = await screen.findByRole('heading', { name: 'Décision sur les heures additionnelles' });
  const card = review.closest('section')!;
  await userEvent.clear(within(card).getByLabelText('Durée approuvée (minutes, décimales possibles)'));
  await userEvent.type(within(card).getByLabelText('Durée approuvée (minutes, décimales possibles)'), '30');
  await userEvent.type(within(card).getByLabelText('Justification'), 'Registre contrôlé');
  await userEvent.click(within(card).getByRole('button', { name: 'Enregistrer la décision' }));
  await waitFor(() => expect(fake.mock.calls.some(([url, init]) => String(url).endsWith('/attendance/additional-hours')
    && init?.method === 'POST' && JSON.parse(String(init.body)).approved_seconds === 1800)).toBe(true));
});

test('manager reviews employee correction request with a recorded reason', async () => {
  const fake = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = String(input);
    if (url.endsWith('/attendance/correction-proposals/12/approve') && init?.method === 'POST') return Response.json({ succes: true });
    if (url.endsWith('/attendance/correction-requests')) return Response.json({ proposals: [{
      id: 12, employee_id: 3, record_id: 7, result_record_id: null, day: todayISO(), planned_shift: null,
      kind: 'incorrect_times', clock_in_at: record.clock_in_at, clock_out_at: record.clock_out_at,
      before: { clock_in_at: record.clock_in_at, clock_out_at: record.clock_out_at },
      planned_start: null, planned_end: null, reason: 'Registre papier', status: 'pending',
      created_at: record.clock_in_at, decided_at: null, reviewer_id: null, decision_reason: null,
    }] });
    if (url.includes('/attendance/exceptions?')) return Response.json({
      period_start: todayISO(), period_end: '9999-12-31', timezone: 'Africa/Tunis', exceptions: [],
    });
    if (url.endsWith('/employees')) return Response.json([{ id: 3, nom: 'Marie Leroy' }]);
    return Response.json({ records: [record] });
  });
  renderManager(fake);
  const request = (await screen.findByText(/Demande #12/)).closest('article')!;
  await userEvent.type(within(request).getByLabelText('Motif de décision'), 'Registre contrôlé');
  await userEvent.click(within(request).getByRole('button', { name: 'Approuver' }));
  await userEvent.click(screen.getByRole('button', { name: 'Confirmer l’approbation' }));
  await waitFor(() => expect(fake.mock.calls.some(([url, init]) => String(url).endsWith('/attendance/correction-proposals/12/approve')
    && init?.method === 'POST' && JSON.parse(String(init.body)).reason === 'Registre contrôlé')).toBe(true));
});

test('monthly tab closes only through manager action', async () => {
  const month = monthISO(true);
  const fake = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = String(input);
    if (url.endsWith(`/attendance/months/${month}/close`) && init?.method === 'POST') return Response.json({ succes: true, version: 1 });
    if (url.endsWith(`/attendance/months/${month}`)) return Response.json({ month,
      employees: [{ employee_id: 3, timesheet: sheet, issues: [], validated: true, source_hash: 'x', attendance_ids: [7] }],
      closing: null,
    });
    if (url.endsWith('/attendance/correction-requests')) return Response.json({ proposals: [] });
    if (url.endsWith('/employees')) return Response.json([{ id: 3, nom: 'Marie Leroy' }]);
    if (url.includes('/attendance/exceptions?')) return Response.json({ period_start: todayISO(), period_end: '9999-12-31', timezone: 'Africa/Tunis', exceptions: [] });
    return Response.json({ records: [record] });
  });
  renderManager(fake);
  await userEvent.click(screen.getByRole('button', { name: 'Clôture mensuelle' }));
  const close = await screen.findByRole('button', { name: 'Clôturer le mois' });
  await waitFor(() => expect(close).toBeEnabled());
  await userEvent.click(close);
  await userEvent.click(screen.getByRole('dialog').querySelector('button.primary')!);
  await waitFor(() => expect(fake.mock.calls.some(([url, init]) => String(url).endsWith(`/attendance/months/${month}/close`) && init?.method === 'POST')).toBe(true));
});

test('employee submits own correction proposal and sees request status', async () => {
  const fake = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = String(input);
    if (url.endsWith('/attendance/correction-proposals') && init?.method === 'POST') return Response.json({ succes: true });
    if (url.endsWith('/attendance/correction-requests')) return Response.json({ proposals: [{
      id: 12, employee_id: 3, record_id: 7, result_record_id: null, day: todayISO(), planned_shift: null,
      kind: 'incorrect_times', clock_in_at: record.clock_in_at, clock_out_at: record.clock_out_at,
      before: { clock_in_at: record.clock_in_at, clock_out_at: record.clock_out_at },
      planned_start: null, planned_end: null, reason: 'Heure constatée', status: 'pending',
      created_at: record.clock_in_at, decided_at: null, reviewer_id: null, decision_reason: null,
    }] });
    return Response.json({ records: [record] });
  });
  vi.stubGlobal('fetch', fake);
  render(<QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
    <MemoryRouter><Attendance manager={false} /></MemoryRouter>
  </QueryClientProvider>);
  expect(await screen.findByText(/En attente/)).toBeInTheDocument();
  expect(screen.queryByRole('button', { name: 'Clôture mensuelle' })).not.toBeInTheDocument();
  const correction = screen.getByText('Demander une correction').closest('details')!;
  await userEvent.click(within(correction).getByText('Demander une correction'));
  await userEvent.type(within(correction).getByLabelText('Justification'), 'Heure constatée sur registre');
  await userEvent.click(within(correction).getByRole('button', { name: 'Envoyer la demande' }));
  await waitFor(() => expect(fake.mock.calls.some(([url, init]) => {
    if (!String(url).endsWith('/attendance/correction-proposals') || init?.method !== 'POST') return false;
    const body = JSON.parse(String(init.body));
    return body.record_id === 7 && body.kind === 'incorrect_times' && body.employee_id === undefined;
  })).toBe(true));
});
