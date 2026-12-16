# Backend Audit Remediation Plan

Status: items 1 and 2 implemented; remaining items await separate user requests.

Branch at time of review: `feature/m02-document-management`.

## 1. Enforce valid absence transitions — implemented

Update `LeaveService` so approval and rejection are allowed only from `En attente`.
Repeated or out-of-order decisions must return the existing business-error shape
without changing leave balances, sending notifications, or adding duplicate
history. Preserve valid approval and rejection behavior.

Add focused tests for:

- Rejected absence cannot subsequently be approved.
- Repeated rejection does not create another notification or history event.
- Pending absence can still be approved or rejected as appropriate.
- Repeated approval remains blocked and does not deduct leave twice.

## 2. Add a server-side confirmation boundary for chat writes — implemented

The current prompt instructions and per-request duplicate-call handling are not
an explicit user confirmation boundary. Recommended flow:

1. Chat prepares a proposed planning or leave action.
2. Backend issues a short-lived confirmation token bound to the authenticated
   user and proposed action.
3. The user confirms through an explicit UI action.
4. Backend revalidates current data and authorization before applying the change.

Chosen scope: all chat-triggered planning and leave mutations.

- **Recommended, safer scope:** confirmation for all chat-triggered planning and
  leave mutations.
- **Smaller scope:** confirmation only for high-impact actions, such as approving
  absences and replacing a published planning.

## 3. Align assistant date context with pharmacy timezone

Build the assistant runtime date and timezone from the configured pharmacy
timezone. Keep persisted timestamps in UTC. Add a focused test for the generated
runtime context, including a local date that differs from UTC near midnight.

## 4. Defer operational follow-ups until measured and scoped

- Profile monthly attendance status with realistic employee and attendance
  history before batching or sharing projection work.
- Treat Supabase object reconciliation as a separate document-management
  reliability task. Define how orphaned objects are detected and removed before
  implementation.

## Verification when requested

Run the focused tests for each change, then relevant broader backend checks.
Do not commit as part of this plan.
