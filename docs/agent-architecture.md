# Agent and audit architecture

Flow: authenticated chat → composed role prompt → provider → tool schema validation
and authorization → HR service → transaction → response. Errors escaping the chat
handler roll back all business changes and their audit records.

Prompt version 3 shares behavioral policy between roles. Runtime context includes
role, employee, organization and UTC date. Operational data is fetched on demand.
History retains at most twelve incoming messages, each capped at 8,000 characters.
This is conversational context, never authoritative operational state.

Execution allows five tool rounds and twenty total calls. Provider calls retain
the existing 60-second timeout. Repeated identical writes within one run reuse
their first result; reads remain fresh. Round/call exhaustion reports incomplete
work. No automatic write retries are introduced.

Audit migration 0002 creates audit_events separately from resettable legacy actions.
Records include authenticated actor, source, timestamp, operation, selected arguments
and result fields. Read tools, simulations, login, PDFs and infrastructure events
are excluded. Absence decisions include replacement and balance effects when returned.
User provisioning and resets also emit events. No account role-edit API currently exists.
Records commit with business changes, so rolled-back attempts are not durable audit events.

To extend tools, update schemas, dispatch map, backend authorization and services;
add the operation to the audit mutation list if appropriate. Test failure and role
boundaries. Keep prompts independent of full repository snapshots.

Release 01 exposes exchange options and explicit request creation to employees.
Employees can consult their own exchanges and attendance. Managers can consult
pharmacy records. Exchange decisions, QR issuance, attendance events and review
commands use the authenticated application screens. Exchange and attendance
services write their own transactional audit events. QR tokens never enter chat.

## Remaining limitations

Write intent still uses prompt policy: backend confirmation of proposed operations
is not implemented. Cross-request idempotency and durable pending operations are
also absent. Provider output is not a guarantee of truthful natural-language claims.
The final summary remains model-generated. Existing prototype rules are preserved;
this change does not certify legal compliance or repair their baseline-data behavior.
Do not treat this implementation as a complete production autonomy boundary.
