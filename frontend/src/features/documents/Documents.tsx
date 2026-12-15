import { useState, type FormEvent } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Link, useSearchParams } from 'react-router-dom';
import { api } from '../../services/api';
import { Card, Feedback, LoadState } from '../../components/ui';

type Document = { id: number; employee_id: number | null; employee_name: string | null; title: string;
  original_filename: string; category: string; status: string; uploaded_at: string; version: number;
  previous_document_id: number | null; employee_visible: boolean; document_request_id: number | null;
  rejection_reason: string | null };
type Request = { id: number; employee_id: number; employee_name: string; category: string;
  description: string; status: string; requested_at: string };
type Folder = { id: number; name: string };
const categories: Record<string, string> = {
  IDENTITE: 'Identité', CONTRATS: 'Contrats', QUALIFICATIONS: 'Qualifications',
  JUSTIFICATIFS: 'Justificatifs', ATTESTATIONS: 'Attestations', AUTRES: 'Autres documents', INTERNE: 'Documents internes',
};
const statuses: Record<string, string> = {
  PENDING_REVIEW: 'En attente de validation', APPROVED: 'Approuvé', REJECTED: 'Rejeté', ARCHIVED: 'Archivé',
};
const query = (values: Record<string, string | number | undefined | null>) => {
  const params = new URLSearchParams();
  Object.entries(values).forEach(([key, value]) => { if (value !== undefined && value !== null && value !== '') params.set(key, String(value)); });
  return params.toString();
};

function Upload({ manager, employeeId, requestId, previousId, initialCategory, onDone }: {
  manager: boolean; employeeId?: number; requestId?: number; previousId?: number;
  initialCategory?: string; onDone: () => void;
}) {
  const [file, setFile] = useState<File>();
  const [title, setTitle] = useState('');
  const [category, setCategory] = useState(initialCategory || 'IDENTITE');
  const [visible, setVisible] = useState(false);
  const [error, setError] = useState('');
  const mutation = useMutation({ mutationFn: () => api('/documents?' + query({ title, category, filename: file?.name,
    employee_id: manager ? employeeId : undefined, request_id: requestId, previous_id: previousId,
    employee_visible: manager ? String(visible) : undefined }), 'POST', file), onSuccess: () => {
    setFile(undefined); setTitle(''); onDone();
  } });
  function submit(event: FormEvent) {
    event.preventDefault(); setError('');
    if (!file || !title.trim()) return;
    if (!['application/pdf', 'image/jpeg', 'image/png', 'image/webp'].includes(file.type) || file.size > 10 * 1024 * 1024) {
      setError('PDF, JPEG, PNG ou WebP de 10 Mo maximum.'); return;
    }
    mutation.mutate();
  }
  return <form className="document-form" onSubmit={submit}>
    <h3>{previousId ? 'Remplacer le document' : requestId ? 'Répondre à la demande' : 'Ajouter un document'}</h3>
    <label>Titre<input value={title} maxLength={200} required onChange={event => setTitle(event.target.value)} /></label>
    {!requestId && !previousId && <label>Catégorie<select value={category} onChange={event => setCategory(event.target.value)}>
      {Object.entries(categories).filter(([key]) => key === 'INTERNE' ? manager && !employeeId : !!employeeId || !manager).map(([key, label]) =>
        <option key={key} value={key}>{label}</option>)}</select></label>}
    <label>Fichier<input key={`${requestId}-${previousId}-${mutation.isSuccess}`} type="file" required
      accept=".pdf,.jpg,.jpeg,.png,.webp" onChange={event => setFile(event.target.files?.[0])} /></label>
    {manager && employeeId && <label><input type="checkbox" checked={visible} onChange={event => setVisible(event.target.checked)} /> Visible par l’employé</label>}
    <button className="primary" disabled={!file || mutation.isPending}>Envoyer</button>
    {error && <p className="error" role="alert">{error}</p>}
    <Feedback error={mutation.error} pending={mutation.isPending} message={mutation.isSuccess ? 'Document enregistré.' : undefined} />
  </form>;
}

export function Documents({ manager, dossierEmployeeId }: { manager: boolean; dossierEmployeeId?: number }) {
  const [searchParams] = useSearchParams();
  const initialEmployee = Number(searchParams.get('employe')) || null;
  const cache = useQueryClient();
  const [view, setView] = useState<'explorer' | 'review'>('explorer');
  const [folder, setFolder] = useState<number | 'internal' | 'archives' | null>(dossierEmployeeId ?? initialEmployee);
  const [category, setCategory] = useState('');
  const [search, setSearch] = useState('');
  const [status, setStatus] = useState('');
  const [dateFrom, setDateFrom] = useState('');
  const [dateTo, setDateTo] = useState('');
  const [page, setPage] = useState(1);
  const [selection, setSelection] = useState<Document>();
  const [respondTo, setRespondTo] = useState<Request>();
  const [replacement, setReplacement] = useState<Document>();
  const [newRequest, setNewRequest] = useState(false);
  const [reason, setReason] = useState('');
  const [requestDescription, setRequestDescription] = useState('');
  const [requestCategory, setRequestCategory] = useState('IDENTITE');
  const folders = useQuery({ queryKey: ['document-folders'], queryFn: () => api<{ employees: Folder[] }>('/documents/folders') });
  const requests = useQuery({ queryKey: ['document-requests'], queryFn: () => api<{ requests: Request[] }>('/documents/requests') });
  const effectiveStatus = view === 'review' ? status || 'PENDING_REVIEW' : folder === 'archives' ? 'ARCHIVED' : status;
  const params = query({ search, employee_id: view === 'review' ? undefined : typeof folder === 'number' ? folder : dossierEmployeeId,
    category: view === 'review' ? undefined : category || (folder === 'internal' ? 'INTERNE' : undefined), status: effectiveStatus,
    date_from: dateFrom ? `${dateFrom}T00:00:00Z` : undefined, date_to: dateTo ? `${dateTo}T00:00:00Z` : undefined, page });
  const documents = useQuery({ queryKey: ['documents', params], queryFn: () => api<{ documents: Document[]; total: number }>(`/documents?${params}`) });
  const rejected = useQuery({ queryKey: ['documents-rejected'], enabled: manager && view === 'review',
    queryFn: () => api<{ documents: Document[]; total: number }>('/documents?status=REJECTED&page_size=100') });
  const history = useQuery({ queryKey: ['document-history', selection?.id], enabled: !!selection,
    queryFn: () => api<{ history: Document[] }>(`/documents/${selection?.id}`) });
  const refresh = () => { cache.invalidateQueries({ queryKey: ['documents'] }); cache.invalidateQueries({ queryKey: ['documents-rejected'] }); cache.invalidateQueries({ queryKey: ['document-requests'] });
    cache.invalidateQueries({ queryKey: ['document-history'] }); };
  const decision = useMutation({ mutationFn: ({ id, approve }: { id: number; approve: boolean }) =>
    api<Document>(`/documents/${id}/review?approve=${approve}`, 'POST', { reason }), onSuccess: document => {
      setSelection(document); setReason(''); refresh();
    } });
  const archive = useMutation({ mutationFn: (id: number) => api<{ status: string }>(`/documents/${id}/archive`, 'POST'),
    onSuccess: result => { setSelection(previous => previous ? { ...previous, status: result.status } : previous); refresh(); } });
  const cancel = useMutation({ mutationFn: (id: number) => api(`/documents/requests/${id}/cancel`, 'POST'), onSuccess: refresh });
  const requestDocument = useMutation({ mutationFn: () => api('/documents/requests', 'POST', {
    employee_id: typeof folder === 'number' ? folder : dossierEmployeeId,
    category: requestCategory, description: requestDescription }), onSuccess: () => {
      setNewRequest(false); setRequestDescription(''); refresh();
    } });
  const employee = folders.data?.employees.find(person => person.id === folder);
  const activeRequest = respondTo || (replacement?.document_request_id
    ? requests.data?.requests.find(item => item.id === replacement.document_request_id && item.status === 'OPEN') : undefined);
  const chooseFolder = (next: number | 'internal' | 'archives' | null, nextCategory = '') => {
    setFolder(next); setCategory(nextCategory); setPage(1); setSelection(undefined); setRespondTo(undefined); setReplacement(undefined);
  };
  return <section className={`documents-workspace${dossierEmployeeId ? ' is-embedded' : ''}`}>
    {!dossierEmployeeId && <header className="documents-heading"><div><p className="eyebrow">Gestion documentaire</p><h1>{manager ? 'Documents RH' : 'Mes documents'}</h1>
      <p>Retrouvez les dossiers, consultez les fichiers et suivez leur validation.</p></div>
      {manager && <div className="document-heading-actions"><button className="primary" onClick={() => setNewRequest(true)}>Demander un document</button></div>}
    </header>}
    {manager && !dossierEmployeeId && <div className="document-view-tabs" role="tablist" aria-label="Espace documentaire">
      <button role="tab" aria-selected={view === 'explorer'} onClick={() => setView('explorer')}>Explorateur</button>
      <button role="tab" aria-selected={view === 'review'} onClick={() => { setView('review'); setStatus('PENDING_REVIEW'); setPage(1); setSelection(undefined); }}>Suivi documentaire</button>
    </div>}
    <LoadState pending={folders.isPending || requests.isPending} error={folders.error || requests.error} />
    <section className="document-explorer" aria-label="Explorateur de documents">
      {view === 'explorer' && <aside className="document-tree" aria-label="Dossiers">
        <p className="document-tree-label">Dossiers</p>
        {!dossierEmployeeId && manager && <>
          <button className={!folder ? 'selected' : ''} onClick={() => chooseFolder(null)}><span aria-hidden="true">▣</span> Documents RH</button>
          <details open={typeof folder === 'number'}>
            <summary>Employés</summary>
            {folders.data?.employees.map(person => <div className="tree-employee" key={person.id}>
              <button className={folder === person.id && !category ? 'selected' : ''} onClick={() => chooseFolder(person.id)}>{person.name}</button>
              {folder === person.id && <div className="tree-categories">
                <button className={!category ? 'selected' : ''} onClick={() => chooseFolder(person.id)}>Tous les documents</button>
                {Object.entries(categories).filter(([key]) => key !== 'INTERNE').map(([key, label]) =>
                  <button className={category === key ? 'selected' : ''} key={key} onClick={() => chooseFolder(person.id, key)}>{label}</button>)}
              </div>}
            </div>)}
          </details>
          <button className={folder === 'internal' ? 'selected' : ''} onClick={() => chooseFolder('internal')}><span aria-hidden="true">▤</span> Documents internes</button>
          <button className={folder === 'archives' ? 'selected' : ''} onClick={() => chooseFolder('archives')}><span aria-hidden="true">▱</span> Archives</button>
        </>}
        {dossierEmployeeId && <>
          <button className={!category ? 'selected' : ''} onClick={() => chooseFolder(dossierEmployeeId)}>Tous les documents</button>
          {Object.entries(categories).filter(([key]) => key !== 'INTERNE').map(([key, label]) =>
            <button className={category === key ? 'selected' : ''} key={key} onClick={() => chooseFolder(dossierEmployeeId, key)}>{label}</button>)}
        </>}
        {!manager && <>{Object.entries(categories).filter(([key]) => key !== 'INTERNE').map(([key, label]) =>
          <button className={category === key ? 'selected' : ''} key={key} onClick={() => chooseFolder(null, key)}>{label}</button>)}</>}
      </aside>}
      <div className="document-main-pane">
        <div className="document-commandbar">
          <nav className="document-breadcrumb" aria-label="Fil d’Ariane">
            {!dossierEmployeeId && <button onClick={() => chooseFolder(null)}>Documents RH</button>}
            {folder !== null && <span>{dossierEmployeeId ? employee?.name : typeof folder === 'number' ? `Employés / ${employee?.name}` : folder === 'internal' ? 'Documents internes' : 'Archives'}</span>}
            {category && <span> / {categories[category]}</span>}
            {folder === null && category && <span>{categories[category]}</span>}
          </nav>
          <label className="document-search">Rechercher<input type="search" value={search} onChange={event => { setSearch(event.target.value); setPage(1); }} /></label>
        </div>
        <div className="document-filterbar">
          {manager && typeof folder === 'number' && <button onClick={() => { setRequestCategory(category || 'IDENTITE'); setNewRequest(true); }}>Demander un document</button>}
          {(manager || !manager) && (folder === 'internal' || typeof folder === 'number' || dossierEmployeeId || !manager) && <button className="primary" onClick={() => setRespondTo({ id: 0, employee_id: dossierEmployeeId || (typeof folder === 'number' ? folder : 0), employee_name: employee?.name || '', category: category || 'IDENTITE', description: '', status: 'OPEN', requested_at: '' })}>Ajouter un document</button>}
          <label>Statut<select value={status} onChange={event => { setStatus(event.target.value); setPage(1); }}>
            <option value="">Tous</option>{Object.entries(statuses).map(([key, label]) => <option key={key} value={key}>{label}</option>)}
          </select></label>
          <details className="document-date-filter"><summary>Date d’ajout</summary><div><label>Depuis<input type="date" value={dateFrom} onChange={event => setDateFrom(event.target.value)} /></label><label>Jusqu’au<input type="date" value={dateTo} onChange={event => setDateTo(event.target.value)} /></label></div></details>
        </div>
        {view === 'review' && <div className="review-queue-tabs"><button aria-pressed={effectiveStatus === 'PENDING_REVIEW'} onClick={() => setStatus('PENDING_REVIEW')}>À examiner</button><button aria-pressed={effectiveStatus === 'REJECTED'} onClick={() => setStatus('REJECTED')}>Rejetés</button></div>}
        <LoadState pending={documents.isPending} error={documents.error} />
        <div className="document-table-scroll"><table className="document-table"><thead><tr><th>Nom</th>{manager && !dossierEmployeeId && <th>Employé</th>}<th>Statut</th><th>Date d’ajout</th><th>Format</th></tr></thead><tbody>
       {documents.data?.documents.map(doc => <tr key={doc.id} className={selection?.id === doc.id ? 'is-selected' : ''} onClick={() => { setSelection(doc); setReplacement(undefined); }}>
         <td><span className={`file-type ${doc.mime_type === 'application/pdf' ? 'pdf' : 'image'}`}>{doc.mime_type === 'application/pdf' ? 'PDF' : 'IMG'}</span><button className="document-title" onClick={event => { event.stopPropagation(); setSelection(doc); }}>{doc.title}</button><small>{doc.original_filename}</small></td>
         {manager && !dossierEmployeeId && <td>{doc.employee_name || 'Pharmacie'}</td>}<td><span className={`document-status ${doc.status.toLowerCase()}`}>{statuses[doc.status]}</span></td>
         <td>{new Date(doc.uploaded_at).toLocaleDateString('fr-FR')}</td><td>{doc.mime_type === 'application/pdf' ? 'PDF' : 'Image'}</td>
       </tr>)}
       </tbody></table>{documents.data?.documents.length === 0 && <p className="document-empty">Aucun document dans ce dossier.</p>}</div>
       {!!documents.data?.total && <div className="document-pagination"><span>{documents.data.total} document(s) · Page {page}</span><div><button disabled={page === 1} onClick={() => setPage(page - 1)}>Précédent</button><button disabled={page * 30 >= documents.data.total} onClick={() => setPage(page + 1)}>Suivant</button></div></div>}
      </div>
      {selection && <aside className="document-preview-pane" aria-label="Détails du document">
      <div className="preview-heading"><h2>Détails</h2><button aria-label="Fermer le volet de détails" onClick={() => setSelection(undefined)}>×</button></div>
      <p className="preview-file-icon">{selection.mime_type === 'application/pdf' ? 'PDF' : 'IMAGE'}</p>
      <p><strong>{selection.title}</strong><br /><small>{selection.original_filename}</small></p>
      <span className={`document-status ${selection.status.toLowerCase()}`}>{statuses[selection.status]}</span><dl className="preview-facts">
        <div><dt>Catégorie</dt><dd>{categories[selection.category]}</dd></div><div><dt>Employé</dt><dd>{selection.employee_name || 'Pharmacie'}</dd></div>
        <div><dt>Version</dt><dd>{selection.version}</dd></div><div><dt>Date d’ajout</dt><dd>{new Date(selection.uploaded_at).toLocaleDateString('fr-FR')}</dd></div>
      </dl>
      {selection.rejection_reason && <p>Motif de rejet : {selection.rejection_reason}</p>}
      {manager && selection.employee_id && <Link to={`/employees?employe=${selection.employee_id}`}>Voir dossier employé</Link>}
      {selection.document_request_id && <p>Demande associée : #{selection.document_request_id}</p>}
      <div className="preview-actions"><a className="button primary" href={`/api/documents/${selection.id}/file`} target="_blank" rel="noopener noreferrer">Ouvrir l’aperçu</a>
        <a className="button" href={`/api/documents/${selection.id}/file?download=true`}>Télécharger</a>
        {(manager || selection.status === 'REJECTED') && <button onClick={() => { setReplacement(selection); setRespondTo(undefined); }}>Remplacer</button>}
        {manager && selection.status !== 'ARCHIVED' && <button onClick={() => archive.mutate(selection.id)}>Archiver</button>}
      </div>
      {manager && selection.status === 'PENDING_REVIEW' && <div className="document-review-actions">
        <button className="primary" onClick={() => decision.mutate({ id: selection.id, approve: true })}>Approuver</button>
        <label>Motif de rejet<input value={reason} onChange={event => setReason(event.target.value)} /></label>
        <button disabled={!reason.trim()} onClick={() => decision.mutate({ id: selection.id, approve: false })}>Rejeter</button>
      </div>}
      <Feedback error={decision.error || archive.error} pending={decision.isPending || archive.isPending} />
      <details className="preview-history"><summary>Historique des versions</summary><LoadState pending={history.isPending} error={history.error} />
      {history.data?.history.map(item => <p key={item.id}>v{item.version} · {statuses[item.status]} · {new Date(item.uploaded_at).toLocaleDateString('fr-FR')}</p>)}</details>
      </aside>}
    </section>
    {manager && view === 'review' && <Card title="Documents rejetés">
      <LoadState pending={rejected.isPending} error={rejected.error} />
      {rejected.data?.documents.length === 0 && <p>Aucun document rejeté.</p>}
      {rejected.data?.documents.map(doc => <p key={doc.id}><button onClick={() => setSelection(doc)}>{doc.title}</button> · {doc.employee_name}</p>)}
      {!!rejected.data?.total && rejected.data.total > 100 && <p>{rejected.data.total} documents rejetés. Affichage des 100 plus récents.</p>}
    </Card>}
    {(manager && (view === 'review' || typeof folder === 'number') || !manager) && <section className="document-requests-panel">
      <header><h2>{manager ? 'Demandes documentaires' : 'Documents demandés'}</h2><Feedback error={cancel.error} /></header>
      {requests.data?.requests.filter(item => !dossierEmployeeId || item.employee_id === dossierEmployeeId).map(item => <article className="document-request" key={item.id}>
        <strong>{categories[item.category]} · {item.employee_name}</strong><p>{item.description}</p><small>{item.status === 'OPEN' ? 'En attente' : item.status === 'COMPLETED' ? 'Terminée' : 'Annulée'}</small>
        {item.status === 'OPEN' && <div className="actions">
          {!manager && <button onClick={() => { setRespondTo(item); setReplacement(undefined); }}>Répondre</button>}
          {manager && <button onClick={() => cancel.mutate(item.id)}>Annuler</button>}
        </div>}
      </article>)}
    </section>}
    {(respondTo || replacement || newRequest) && <div className="document-dialog-backdrop" role="presentation" onClick={event => { if (event.target === event.currentTarget) { setRespondTo(undefined); setReplacement(undefined); setNewRequest(false); } }}>
      <section className="document-dialog" role="dialog" aria-modal="true" aria-label={replacement ? 'Remplacer un document' : newRequest ? 'Demander un document' : 'Ajouter un document'}>
      <button className="document-dialog-close" aria-label="Fermer" onClick={() => { setRespondTo(undefined); setReplacement(undefined); setNewRequest(false); }}>×</button>
      {newRequest ? <form className="document-form" onSubmit={event => { event.preventDefault(); requestDocument.mutate(); }}>
        <h2>Demander un document</h2><label>Employé<select value={typeof folder === 'number' ? folder : dossierEmployeeId || ''} onChange={event => setFolder(Number(event.target.value))} disabled={!!dossierEmployeeId}>
          <option value="">Choisir un employé</option>{folders.data?.employees.map(person => <option key={person.id} value={person.id}>{person.name}</option>)}</select></label>
        <label>Catégorie<select value={requestCategory} onChange={event => setRequestCategory(event.target.value)}>{Object.entries(categories).filter(([key]) => key !== 'INTERNE').map(([key, label]) => <option key={key} value={key}>{label}</option>)}</select></label>
        <label>Consignes<textarea required value={requestDescription} onChange={event => setRequestDescription(event.target.value)} /></label>
        <button className="primary" disabled={!requestDescription.trim() || requestDocument.isPending}>Envoyer la demande</button><Feedback error={requestDocument.error} pending={requestDocument.isPending} />
      </form> : <Upload key={`${folder}-${respondTo?.id}-${replacement?.id}`} manager={manager}
            employeeId={typeof folder === 'number' ? folder : dossierEmployeeId}
            requestId={activeRequest?.id} previousId={replacement?.id}
            initialCategory={activeRequest?.category || replacement?.category || (folder === 'internal' ? 'INTERNE' : undefined)}
            onDone={() => { setRespondTo(undefined); setReplacement(undefined); refresh(); }} />}
      </section>
    </div>}
  </section>;
}
