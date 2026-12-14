export type Period = 'day' | 'week' | 'month';
export type AttendanceStatus = 'clocked_in' | 'pending_review' | 'incomplete' | 'validated';
export type AttendanceRecord = {
  id: number; employee_id: number; employee: string; day: string; planned_shift: string | null;
  planned_start: string | null; planned_end: string | null;
  clock_in_at: string | null; clock_out_at: string | null;
  original_clock_in_at: string | null; original_clock_out_at: string | null;
  elapsed_minutes: number | null; variance_minutes: number | null;
  status: AttendanceStatus; anomalies: string[]; validated_at: string | null;
  history: { action: string; at: string; reason?: string; before?: Record<string, string | null>; after?: Record<string, string | null> }[];
};
export type AttendanceException = {
  attendance_id: number | null; employee_id: number; employee: string; day: string;
  planned_shift: string | null; planned_start: string | null; planned_end: string | null;
  status: AttendanceStatus; reasons: string[];
};
export type ExceptionsResponse = {
  period: Period; period_start: string; period_end: string; timezone: string;
  exceptions: AttendanceException[];
};
export type AdditionalDecision = {
  id: number; employee_id: number; day: string; eligible_seconds: number; approved_seconds: number;
  reason: string; reviewer_id: number; created_at: string; superseded_at: string | null;
  current: boolean; overtime_classification: 'requires_policy_review';
};
export type EmployeeTimesheet = {
  employee_id: number; employee: string; attendance_ids: number[];
  actual_seconds: number; planned_seconds: number | null;
  positive_difference_seconds: number | null; negative_difference_seconds: number | null;
  pending_count: number; open_count: number; incomplete_count: number; missing_shift_count: number;
  approved_absences: { date: string; type: string }[];
  planned_reference: string; contractual_reference?: 'unavailable';
  approved_additional_seconds: number; additional_hours: AdditionalDecision[];
};
export type TimesheetsResponse = {
  period: Period; period_start: string; period_end: string; timezone: string;
  employees: EmployeeTimesheet[];
};
export type CorrectionRequest = {
  id: number; employee_id: number; record_id: number | null; result_record_id: number | null;
  day: string; planned_shift: string | null;
  kind: 'missing_start' | 'missing_finish' | 'incorrect_times';
  clock_in_at: string; clock_out_at: string;
  before: { clock_in_at: string | null; clock_out_at: string | null };
  planned_start: string | null; planned_end: string | null;
  reason: string; status: 'pending' | 'approved' | 'rejected'; created_at: string;
  decided_at: string | null; reviewer_id: number | null; decision_reason: string | null;
};
export type MonthEmployee = {
  employee_id: number; timesheet: EmployeeTimesheet; issues: string[];
  source_hash: string; validated: boolean; attendance_ids: number[];
};
export type MonthStatus = {
  month: string; employees: MonthEmployee[];
  closing: { version: number; closed_at: string; reopened_at: string | null } | null;
};
export type FinalizedMonth = {
  month: string; version: number; closed_at: string; reopened_at: string | null;
  employees: { employee_id: number; timesheet: EmployeeTimesheet; sessions: {
    id: number; day: string; planned_shift: string | null;
    planned_start: string | null; planned_end: string | null;
    clock_in_at: string | null; clock_out_at: string | null;
    original_clock_in_at: string | null; original_clock_out_at: string | null;
    validated_at: string | null; validator_id: number | null;
  }[];
    validated_at: string; validator_id: number; source_hash: string }[];
};
export type PreparedAction = {
  id: string; operation: string; arguments: Record<string, unknown>;
  expires_at: string; created_at: string; executed_at: string | null; result: Record<string, unknown> | null;
};

export const reasonLabels: Record<string, string> = {
  unscheduled: 'Hors planning', missing_start: 'Arrivée manquante', missing_finish: 'Départ manquant',
  early_arrival: 'Arrivée en avance', late_arrival: 'Arrivée tardive',
  early_departure: 'Départ anticipé', late_departure: 'Départ tardif',
  approved_absence_conflict: 'Conflit avec une absence approuvée',
  reported_discrepancy: 'Écart signalé', planned_duration_excess: 'Durée supérieure au planning',
  planned_duration_shortfall: 'Durée inférieure au planning',
};
export const issueLabels: Record<string, string> = {
  attendance_incomplete: 'Pointage incomplet', correction_pending: 'Correction en attente',
  attendance_unvalidated: 'Pointage non validé', expected_shift_missing: 'Présence attendue manquante',
  additional_hours_undecided: 'Durée additionnelle à décider',
};
export const actionLabels: Record<string, string> = {
  correct_record: 'Corriger un pointage', correct_missing: 'Corriger une présence manquante',
  validate_records: 'Valider des pointages', validate_normal: 'Valider les pointages normaux',
  decide_correction: 'Décider une demande de correction',
  decide_additional_hours: 'Décider les heures additionnelles',
  validate_month: 'Valider des feuilles mensuelles', close_month: 'Clôturer un mois',
  reopen_month: 'Rouvrir un mois',
};

export function formatSeconds(value: number | null | undefined): string {
  if (value == null) return 'Indisponible';
  const sign = value < 0 ? '-' : '';
  const seconds = Math.abs(value);
  const hours = Math.floor(seconds / 3600);
  const minutes = Math.floor(seconds % 3600 / 60);
  const remainder = seconds % 60;
  return `${sign}${hours} h ${String(minutes).padStart(2, '0')} min${remainder ? ` ${String(remainder).padStart(2, '0')} s` : ''}`;
}
export function displayTime(value: string | null | undefined): string {
  return value ? new Date(value).toLocaleString('fr-FR') : '—';
}
export function todayISO(): string {
  const now = new Date();
  return `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, '0')}-${String(now.getDate()).padStart(2, '0')}`;
}
export function monthISO(previous = false): string {
  const now = new Date();
  const month = new Date(now.getFullYear(), now.getMonth() - (previous ? 1 : 0), 1);
  return `${month.getFullYear()}-${String(month.getMonth() + 1).padStart(2, '0')}-01`;
}
export function periodPath(name: 'timesheets' | 'exceptions', period: Period, day: string, employeeId?: number): string {
  const params = new URLSearchParams({ period, date: day });
  if (employeeId) params.set('employee_id', String(employeeId));
  return `/attendance/${name}?${params}`;
}
