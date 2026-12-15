# M02 Explorer and employee dossier design

Status: proposed; written design and any visual preview require user approval before product implementation.

## Intent and agreed direction

The user chose Windows Explorer style over Google Drive style. They require the selected employee's folder and documents below that employee's profile in Annuaire. They also requested better buttons and layout. The original M02 specification already requires virtual employee/category folders, internal documents, archives and one consolidated review/request workspace.

The aim is to make location, files and available actions apparent at a glance, with browsing and review contained in a coherent workspace. French labels, existing pharmacy identity, role authorization, backend data and module boundaries remain constraints.

## Approaches

- **Chosen: Windows Explorer layout.** Expandable folder navigation, breadcrumb/address bar, file table and optional preview/details pane. Hierarchy stays visible on desktop. Narrow screens need a folder drawer and full-width preview.
- **Alternative considered: Google Drive layout.** Folder tiles and drill-down pages offer more space, but require more navigation between hierarchy levels. User chose Explorer instead.
- Current flat folder buttons and vertically stacked CRUD cards fail the requested hierarchy and browsing experience.

## Scope and constraints

Redesign Documents RH, its employee variant, and employee profile presentation. Reuse existing employee directory navigation, portraits, accounts link, document APIs, React Query and CSS theme tokens. Employee profile photo actions remain available through a compact editor. No new dependencies, storage provider, database entity or migration is required for the visual redesign. Small scoped API query additions are allowed only when needed for correct folder/search behavior.

No changes to legal rules, attendance calculations, leave decisions or AI. No new arbitrary folders, bulk operations, drag-to-move, document editing or sharing. Do not commit. Do not run tests or builds under the user's existing instruction; state this limitation in delivery.

## Dedicated Documents RH workspace

Use a single bordered Explorer surface rather than nested cards. Page header contains title, short location context, two views (Explorateur and Suivi documentaire), and a prominent **Ajouter un document** action.

Inside Explorer:

1. Command bar: **Retour**, **Dossier parent**, breadcrumb, and **Rechercher dans ce dossier** input. Back follows folder navigation history; browser Back follows address state.
2. Secondary commands: filter toggle, refresh, preview toggle. **Demander un document** is secondary and manager-only, enabled in an employee context. Global manager upload/request opens a dialog with employee/internal destination selection.
3. Left: collapsible folder navigation. Desktop width approximately 220 px, adapting to available container space.
4. Center: folder rows or file table. Columns: Nom, Statut, Date d'ajout, Type, Taille. Employee column appears only for cross-employee search/review. Row actions use labelled buttons or an accessible overflow disclosure.
5. Right: optional document preview/details pane, approximately 300–360 px where space permits. Pane opens after file selection and can close without losing folder or filters.
6. Footer: accurate result total and pagination where documents are listed. No fabricated folder counts.

```text
Documents RH                          [Ajouter un document]
[Explorateur] [Suivi documentaire]
┌──────────────────────────────────────────────────────────────────┐
│ Retour  Parent  Documents RH > Employés > Ahmed    [Rechercher…]  │
│ Demander un document           Filtres  Actualiser  Volet aperçu │
├──────────────────┬──────────────────────────┬────────────────────┤
│ Documents RH     │ Tous les documents       │ Diplôme.pdf    [×] │
│ ▾ Employés       │ d'Ahmed                  │                    │
│   ▾ Ahmed        │ Nom      Statut    Date  │ Aperçu PDF/image   │
│     Identité     │ Contrat  Approuvé  …     │                    │
│     Contrats     │ Diplôme  En attente …    │ Détails / Versions │
│     Qualifications                          │ Télécharger        │
│     Justificatifs│                          │ Autres actions     │
│     Attestations │                          │                    │
│     Autres       │                          │                    │
│   ▸ Sarra        │                          │                    │
│ Documents internes                          │                    │
│ Archives         │                          │                    │
└──────────────────┴──────────────────────────┴────────────────────┘
```

The sketch illustrates hierarchy and layout only. Exact visual density is subject to preview/approval. Example names and file rows are illustrative, never production seed data.

## Folder and navigation behavior

- Documents RH root displays three folder rows: Employés, Documents internes, Archives.
- Employés displays employee folders automatically from existing records.
- Selecting an employee shows category folder shortcuts and a table labelled **Tous les documents de [nom]**. This table aggregates that employee's categories. Selecting a category narrows the table and updates breadcrumb; no physical files move.
- The six fixed employee categories match existing M02 metadata. Folder discovery never depends on a physical file key or employee name.
- Internal folder lists internal documents. Archives lists archived documents and identifies their original employee/category.
- Normal folder listings exclude archived files by default; explicit status filters and Archives disclose them. An approved predecessor and pending/rejected successor may both appear with version/status labels, preserving current backend review semantics.
- Search is scoped to current folder. Root search spans authorized dossiers and includes employee name. A visible scope label explains results. Existing filename/title/category/name matching remains server-side, with debounced input and paginated results. Navigating folders resets selection, search, filters and page; changing a filter resets page and selection.
- Store navigable location in query parameters and preserve unrelated route parameters, especially `employe` on directory routes. Refresh and browser Back restore location. Reject/reset invalid IDs or categories with useful feedback; do not silently broaden scope.

## Employee selection in Annuaire

Keep existing employee links and URL (`/employees?employe=<id>`). On selection:

- Top: compact profile header with portrait, name, role, **Gérer le compte**, and **Modifier la photo**. Photo upload/removal opens a focused dialog with current validation and feedback, rather than a permanent tall upload form.
- Next: concise professional facts in an aligned responsive grid, retaining current labels for weekly hours, availability and reference leave balance.
- Below: full-width **Dossier documentaire de [nom]**, already open on that employee. Category navigation on left, own file table in center and document details/preview on selection. No second page title, outer card wrapper, all-employee folder tree, or internal/global archive entry inside this embedded component.
- Embedded breadcrumb starts at the employee folder. Back/parent cannot escape its fixed employee scope. An **Ouvrir dans Documents RH** link opens that employee's folder in the main workspace.
- Embedded upload and request dialogs preselect and lock employee identity. Category defaults to current category when applicable. Context cannot switch to another employee through form state or replacement selection.

```text
Retour à l'annuaire
[portrait] Ahmed Ben Ali · Pharmacien   [Modifier la photo] [Compte]
Fonction          Contrat hebdomadaire       Disponibilités …

Dossier documentaire d'Ahmed              [Ajouter] [Demander]
┌───────────────────────────────────────────────────────────────┐
│ Ahmed > Tous les documents                       Rechercher…  │
├──────────────────┬────────────────────────────────────────────┤
│ Tous les documents│ Nom                 Statut         Date   │
│ Identité         │ Contrat.pdf         Approuvé       …      │
│ Contrats         │ Diplôme.pdf         En attente     …      │
│ Qualifications   │                                            │
│ Justificatifs    │     Document sélectionné → volet aperçu    │
│ Attestations     │                                            │
│ Autres documents │                                            │
└──────────────────┴────────────────────────────────────────────┘
```

## Selection, file actions and forms

Single click selects a file and displays details; keyboard activation or explicit **Ouvrir** opens preview. Double click is optional convenience, never required. Selected row has visible background, outline/focus and accessible state.

Preview uses authorized existing file endpoint, with image or PDF renderer appropriate to MIME. On unsupported/failed preview, show a clear fallback with **Ouvrir dans un nouvel onglet** and **Télécharger**. Fetch only selected file; cancel stale requests or reset on selection change. No signed URL or credential is persisted in client storage.

Pane shows title, filename, category, employee, size, version, review status, review timestamp and rejection reason where available. **Versions** shows explicit predecessor history with status and authorized actions. Download remains directly available. **Remplacer** opens a dialog bound to selected employee/category/chain. Preserve relevant request and HR record associations; do not infer history from title.

Upload dialog contains destination, category, logical title, file selector and visible size/format guidance. Pre-fill title from filename; let user edit it. Manager-only employee visibility is labelled explicitly, defaults private for new files, and retains existing value when replacing a manager file unless manager changes it. Manager submission is approved; employee submission awaits review. Mandatory rejection reason belongs in its own focused dialog; blank reason prevents submission. Archive uses a confirmation naming selected file. Disable pending actions, preserve failed form data, show local errors and persisted success.

## Suivi documentaire and employee access

Use one review view with filters/subviews **À examiner**, **Demandes ouvertes**, **Rejetés**, and completed/cancelled requests when needed. Select row to show employee, associated request instructions, file preview and previous submissions in same details pane. Primary review action **Approuver**, secondary **Rejeter**, plus **Demander un remplacement** prefilled for employee/category. Requests never appear as empty file records.

Employee Mes documents reuses Explorer with only own visible documents/categories and an adjacent **Demandes** view. Request **Répondre** opens prefilled upload dialog. Employee replacement is available where permitted by existing workflow; no manager-only review, request, internal or archive action is rendered. Backend remains authoritative for scope.

## Visual and interaction rules

Keep PharmAssist's green semantic palette, typography and light/dark tokens. Use restrained surface contrast, slim separators, consistent SVG folder/file/action icons, 4/8 px spacing rhythm, and aligned text. File rows remain compact with readable labels and comfortable click targets. Buttons have consistent height, clear primary/secondary/quiet hierarchy and distinct hover, focus, disabled and pending states. No emoji structural icons, decorative hero or permanent stacks of forms. Existing app sidebar stays separate from document folder navigation.

Desktop supports three regions only when center remains usable. At intermediate widths preview becomes an overlay/drawer. At mobile width folder navigation opens from **Dossiers**, files become compact rows showing name/status/date, and details open full-width. Use container-aware layout so embedded explorer adapts to actual available width. Keep horizontal document columns from forcing page overflow.

Use semantic navigation/disclosures with labelled expand controls and visible focus. If ARIA tree roles are used, implement full tree keyboard behavior; otherwise use nested native disclosure/navigation controls. Row open, preview, file actions and dialogs work with keyboard. Dialogs manage focus, close with Escape and restore focus. Status text accompanies colors. Long filenames wrap/disclose full accessible names. Respect reduced motion.

## Implementation assessment and builder decisions

Current Documents.tsx combines all workflow state in one component; split cohesive explorer, file panel and dialog components within existing documents feature. Share document contracts/query helpers instead of copying routes or building parallel employee document services. Keep React Query caching/invalidation coherent across standalone and embedded instances; selected document must refresh or clear after review, archive, replacement or scope change.

Current API folders and list endpoints can provide main data, but current list has no exclude-archived or hierarchy scope flag and current folder state is local. If needed, extend existing list query with explicit scoped filtering while retaining authorization. Do not fetch one page then pretend client-side filtered results/pagination represent all documents. No invented counts or sorting across only one page. Use server's date ordering initially; sortable headings require corresponding server ordering.

Exact component decomposition, breakpoint values, icon paths and nonessential animation timings are builder decisions, within these rules. Any new product behavior outside these described flows returns to user for approval.

## Delivery evidence

Deliver approved Explorer layout and employee profile integration, report changed files and remaining limits. Existing instruction forbids running tests/builds; do not claim passing checks. Visual mockups use clearly marked representative sample data. Live application uses authorized backend responses. User approval of this written design precedes implementation plan and product changes.
