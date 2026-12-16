# Frontend handoff — M02 Documents RH

This guide is for a frontend engineer branching from `feature/m02-document-management` to improve PharmAssist's layout, styling, accessibility, and frontend performance, including the M02 document screens. Check `git status` and the branch before editing. Read `README.md`, `docs/architecture.md`, `docs/document-management.md`, and `docs/superpowers/specs/2026-12-14-document-explorer-design.md`; verify this guide against the current code if the branch moves.

## Product and scope

PharmAssist is a French-language pharmacy HR application with manager and employee accounts. It covers planning, absences, shift exchanges, QR attendance, compliance, and an assistant. M02 adds private HR documents stored in Supabase Storage, with metadata and authorization in the FastAPI/PostgreSQL backend. The frontend engineer's scope is the existing user interface: make it clearer, more consistent, responsive, accessible, and efficient while retaining real backend data and business behavior. Keep the established green visual identity, pharmacy logo and photography, light/dark themes, dashboard banner, role navigation, and French copy.

Do not build new HR modules, AI features, document OCR/RAG, signatures, arbitrary folders, bulk operations, or new backend rules as part of this visual pass. Product behavior beyond the recorded Explorer direction needs the owner's choice before implementation.

## Where the M02 frontend stands

| Area | Implemented now | Direction recorded in the Explorer design |
| --- | --- | --- |
| Manager Documents RH | `/documents` has an Explorer area with employee/category navigation, search, status/date filters, paginated file table, detail pane, upload/replacement, requests, review, archive, and a review tab. | One coherent Explorer workspace with clear command bar, folder location, file actions, and consolidated review/request workspace. |
| Employee Mes documents | `/documents` renders the same feature in employee mode; API limits files to the signed-in employee and those marked visible. Employee uploads await review and can answer requests. | Keep own categories/documents and requests obvious, with no manager controls or internal/archive navigation. |
| Annuaire profile | `/employees?employe=<id>` shows profile/portrait/account actions and embeds that employee's document explorer below professional facts. | Keep the embedded explorer scoped to that employee, full width and responsive; linking to the full Documents RH workspace should preserve employee context. |
| Current interaction | Folder, filter, selection, review and upload state live mainly in one `Documents.tsx` component. The selected file shows metadata; “Ouvrir l'aperçu” opens the authenticated file endpoint in a new tab. | Split cohesive feature components as useful; add an in-pane preview if approved and practical; preserve selection/query state correctly after mutations. |

The design spec includes more ideas than the code currently implements. In particular, folder state is local React state initialized from `employe`; it is not yet synchronized with browser history/query parameters. The file pane is a details pane, not an embedded PDF/image preview. The review tab has pending/rejected file views and a requests panel, rather than the full consolidated workflow described in the design. The main document list has no folder-specific exclusion of archived rows unless a status is selected; treat folder semantics and pagination as a real data contract, not a CSS issue. These are candidates for the frontend pass; identify any required API changes before promising them.

The backend feature is described in `docs/document-management.md`. That document also records outstanding operational work such as malware scanning and retention policy. The frontend must not imply those controls already exist.

## Frontend code map

| File | What to inspect |
| --- | --- |
| `frontend/src/app/App.tsx` | Authenticated shell, manager/employee route trees, theme and sidebar behavior |
| `frontend/src/app/Navigation.tsx` | Manager “Documents RH” and employee “Mes documents” links; existing brand and navigation |
| `frontend/src/features/documents/Documents.tsx` | M02 document UI, local types, query building, mutations, Explorer/review views and upload form |
| `frontend/src/features/employees/Team.tsx` | Employee directory, selected profile, photo editing, embedded `<Documents manager dossierEmployeeId={...} />` |
| `frontend/src/services/api.ts` | Same-origin JSON/Blob API helper, cookies, CSRF header, HTTP error handling |
| `frontend/src/hooks/useAction.ts` | Shared mutation/query invalidation for other HR features; document mutations currently invalidate their own query groups inside `Documents.tsx` |
| `frontend/src/types/domain.ts`, `frontend/src/features/attendance/types.ts` | Shared HR and attendance frontend contracts; document types currently live in `Documents.tsx` |
| `frontend/src/components/ui.tsx` | Shared loading, feedback, cards, headers and metrics |
| `frontend/src/styles.css`, `frontend/src/workspace.css` | Theme tokens, base styles, workspace shell, document and profile styles |

Keep the document feature's state, types, query helpers and components in its feature directory when splitting it. Reuse the same document service/query contract in both standalone and embedded views. Avoid duplicating document logic in `Team.tsx`.

## Backend connection and security contract

The browser calls `/api/...` on the same origin. Vite proxies `/api` to FastAPI on port 8000. Pass paths without `/api` to `api()`, for example `api('/documents/folders')`. The wrapper sends the HttpOnly session cookie and `X-PharmAssist: 1`, encodes JSON bodies and sends a `File`/`Blob` as a raw body with its MIME type. It throws `ApiError` on failed HTTP responses; handle 401, 403, 404, 409, 413 and 422 feedback honestly. Backend authorization is the security boundary; hiding a manager button is only presentation.

The Supabase project URL, service-role key and private `hr-documents` bucket belong to the backend. The browser does not call Supabase Storage directly or receive a service-role key. File previews/downloads use the authenticated backend endpoint. Do not persist sensitive file bytes, signed links or document metadata in localStorage. A manager sees all documents; an employee sees only own records marked `employee_visible=true`. Manager uploads are approved immediately; employee uploads enter `PENDING_REVIEW`. A rejected replacement does not remove the previously approved version. Document review does not approve an absence or attendance correction.

### M02 endpoints

All paths in this table have `/api` in the browser. The exact route and service implementations are `backend/app/api/documents.py` and `backend/app/services/documents.py`; storage behavior is in `backend/app/services/document_storage.py`.

| Method and path | Contract and UI use |
| --- | --- |
| `GET /documents/folders` | `{ employees: [{ id, name }], categories: string[] }`; employees are restricted by role. Folder rows are virtual, derived from employee records and category metadata. |
| `GET /documents` | `{ documents, total, page }`; query accepts `search`, `employee_id`, `category`, `status`, `date_from`, `date_to`, `page` (default 1), `page_size` (default 30, max 100), `absence_id`, `attendance_correction_id`. Results are ordered by upload time descending. Filtering/search is server-side. |
| `GET /documents/requests` | `{ requests }`; manager sees all, employee sees own requests. Request statuses are `OPEN`, `COMPLETED`, `CANCELLED`. |
| `GET /documents/{id}` | `{ document, history }`; history is the version chain, subject to the caller's visibility. |
| `GET /documents/{id}/file?download=false\|true` | Authorized file bytes. Default opens inline, `download=true` requests attachment. Use same-origin links or authenticated fetch with proper blob handling. |
| `POST /documents?title=...&category=...&filename=...` | One raw PDF/JPEG/PNG/WebP file body, max size from backend setting (default 10 MiB). Optional query fields: `employee_id`, `previous_id`, `request_id`, `absence_id`, `attendance_correction_id`, `employee_visible`. Employee identity is set by backend. Response is serialized document metadata. No multipart body. |
| `POST /documents/requests` | Manager: JSON `{ employee_id, category, description }`; creates a request and employee notification. |
| `POST /documents/requests/{id}/cancel` | Manager: cancel an open request. |
| `POST /documents/{id}/review?approve=true\|false` | Manager: JSON `{ reason: string \| null }`. Rejection requires a nonblank reason; approval can close an associated request and archive an earlier approved version. |
| `POST /documents/{id}/archive` | Manager: archive an existing document. |

Categories are `IDENTITE`, `CONTRATS`, `QUALIFICATIONS`, `JUSTIFICATIFS`, `ATTESTATIONS`, `AUTRES`, and manager-only internal `INTERNE`. Document statuses are `PENDING_REVIEW`, `APPROVED`, `REJECTED`, `ARCHIVED`. The API serializes fields including `employee_id`, `employee_name`, `title`, `original_filename`, `category`, `mime_type`, `file_size`, `version`, `previous_document_id`, `document_request_id`, `employee_visible`, `status`, upload/review timestamps and `rejection_reason`. Check `serialize()` for the full current response; do not infer status or version from filename/title.

The current leave UI does not expose relational absence IDs, so attaching a document directly to a particular absence from that screen is deferred. Contract and qualification database entities are absent; document categories are labels, not linked HR records.

### Adjacent APIs used by these screens

- `GET /auth/me` returns role/employee identity. `App.tsx` chooses the appropriate route tree. Account creation/reset/enablement is manager-only under `/auth/accounts`; the account UI is in `frontend/src/features/auth/Accounts.tsx`.
- `GET /employees` is manager-only and supplies employee IDs, names, roles, weekly hours, leave balance, availability and `has_photo`. There is no employee CRUD API in this checkout.
- `GET`, `PUT`, `DELETE /employees/{id}/photo` support private portrait display/upload/removal; the upload body is the image bytes, not multipart form data.
- `GET /notifications` and `POST /notifications/read` are employee-scoped. Document requests and review outcomes appear in the existing notification feed.

For other modules, route declarations are in `backend/app/api/`, validation in `backend/app/schemas/`, and workflow logic in `backend/app/services/`. Consult these before altering an existing feature's forms or data display. The live `/docs` page exposes OpenAPI request shapes, but service code determines permissions and side effects.

## Styling and implementation direction

- Preserve the existing dashboard banner, four KPI cards, compliance rule presentation, sidebar labels/collapsed preference/drawer, account circle, dark-mode control, pharmacy SVG logo, and real team photo. Keep employee account management under **Employés** and alerts under **Conformité**; avoid a duplicate **Équipe** section.
- Use the current color/spacing tokens and typography in both themes. Make document commands visually distinct: primary upload, secondary request/review, quiet navigation and file actions. Keep selected/focus, pending, disabled, empty, error and success states visible.
- Make Explorer usable on desktop, narrower windows and phones. The design spec calls for folder navigation, central file list and optional details/preview. On smaller widths, use an accessible folder drawer and full-width details; avoid horizontal page overflow. Keep the embedded employee dossier scoped to that employee.
- Keep keyboard navigation, labelled controls, focus management for dialogs, French status text alongside colors, and reduced-motion behavior. Document filenames and table rows must remain readable at narrow widths.
- Use server filters and `total` for pagination. Do not fetch one page and present client-filtered rows as the complete folder. Keep TanStack Query keys/invalidation coherent across the Documents RH page and embedded dossier; clear or refresh a selected document after review, archive, upload or scope change.
- Optimize measured frontend bottlenecks only. Avoid duplicate document requests, repeated file downloads for unselected rows, oversized media, and unnecessary dependencies. Load file bytes only when the user opens a preview or download.

## Handoff expectations

Before a substantial redesign, show the owner the options and trade-offs and match the approved preview. For routine implementation details, use the recorded Explorer design and existing architecture. Make focused changes on the frontend branch. Do not commit unless asked. Report exact files changed, behavior changed, checks actually run, and any remaining API or product decision. The M02 handoff previously asked for no tests/builds during implementation; follow the owner's current instruction on verification rather than claiming checks that were not run.
