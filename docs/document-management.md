# M02 — Documents RH

## Setup

Migration `0014_documents` adds `documents` and `document_requests`. Apply with Alembic after backing up configured database. No migration was applied during implementation.

Create **private** Supabase Storage bucket `hr-documents` (or set `SUPABASE_DOCUMENTS_BUCKET`). Configure backend-only `SUPABASE_URL` (HTTPS project URL) and `SUPABASE_SERVICE_ROLE_KEY` (service role key). `DOCUMENT_MAX_BYTES` defaults to 10 MiB. Current `.env` lacks Storage credentials. No frontend secret or direct bucket access is used. Service role bypasses Storage policies: keep bucket private, restrict privileged key to backend, and use backend authorization for every operation. Docker Compose passes variables to backend.

No bucket was created against live Supabase. Existing DB connection stores metadata. Storage and DB are separate: upload registration deletes uploaded object if DB work fails. If cleanup fails, object may remain orphaned; reconcile bucket keys against `documents.storage_key` operationally.

## Model and authorization

`Document` owns one immutable file reference, metadata, SHA-256 checksum, status, uploader/reviewer, optional employee, request, absence and attendance correction IDs. `DocumentRequest` represents missing/replacement needs. Employee folders and categories derive from existing employee records and document metadata; no folder table. Version chain uses `previous_document_id` and unique successor constraint. Approved predecessor stays valid while new submission awaits review or is rejected. Successful replacement archives nearest earlier approved version. Manager uploads are approved immediately. Employee submissions await review. Requests close only on approval. Document approval never changes an absence or attendance correction decision.

Managers see all documents. Employees see only documents with own `employee_id` **and** `employee_visible=true`. Employees cannot set manager-upload visibility, archive, request, or review. Backend enforces scope in list, detail, history and file retrieval. Existing session cookie authenticates calls. Sensitive file accesses are audited without logging file content or Storage URL. Existing employee notification feed receives requests and review decisions. Manager queue surfaces new submissions; existing notification model has no manager inbox.

Contract and qualification entities do not exist in this repository. Their category is available, but no foreign key can target a nonexistent record. `absence_id` and `attendance_correction_id` are explicit, employee-checked links. API supports filtering by those IDs. Current leave UI does not expose relational absence IDs, so record-level attachment controls are deferred. No existing document attachments required migration.

## API and interface

Routes use `/api/documents`:

- `GET /folders`, `GET /`, `GET /requests`, `GET /{id}`, `GET /{id}/file` (optional `download=true`).
- `POST /` takes one raw PDF/JPEG/PNG/WebP body. Metadata query: `title`, `category`, `filename`, optional `employee_id`, `previous_id`, `request_id`, `absence_id`, `attendance_correction_id`, `employee_visible`. Employee identity always comes from session.
- `POST /requests`, `POST /requests/{id}/cancel` (manager).
- `POST /{id}/review?approve=true|false` (manager; rejection needs JSON `reason`), `POST /{id}/archive` (manager).

Manager **Documents RH** offers virtual folder explorer, search/filters, file actions, history, and consolidated **Suivi documentaire** review/request view. Employee **Mes documents** offers authorized files, statuses, requests, uploads and replacements. Employee dossier embeds document view. Search matches title, filename, employee name and category case-insensitively. Results paginate at 30; upload date and status filters available.

## File safety and outstanding work

Backend bounds request size, validates declared MIME, signature, extension, image decode, PDF EOF and safe filename, and generates random keys. Authenticated backend serves files with no-store, nosniff and CSP sandbox headers. These checks **do not detect malware**. Production upload needs malware scanning or quarantine before approved manager files are considered safe. Retention periods, deletion policy, privacy access process and backup/recovery rules need pharmacy policy and legal review; M02 does not invent them. OCR, AI review, RAG, document generation and signatures remain deferred.

No tests, lint, type checks, build, live Storage call or migration execution were run, per request.
