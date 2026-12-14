import { useState, type FormEvent } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Link } from 'react-router-dom';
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
  const cache = useQueryClient();
  const [view, setView] = useState<'explorer' | 'review'>('explorer');
  const [folder, setFolder] = useState<number | 'internal' | 'archives' | null>(dossierEmployeeId ?? null);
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
  const effectiveStatus = view === 'review' ? 'PENDING_REVIEW' : folder === 'archives' ? 'ARCHIVED' : status;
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
  return <section className="documents-workspace">
    {!dossierEmployeeId && <h1>{manager ? 'Documents RH' : 'Mes documents'}</h1>}
    {manager && !dossierEmployeeId && <div className="planning-switch" role="group" aria-label="Vue documentaire">
      <button aria-pressed={view === 'explorer'} onClick={() => setView('explorer')}>Explorateur de documents</button>
      <button aria-pressed={view === 'review'} onClick={() => { setView('review'); setPage(1); }}>Suivi documentaire</button>
    </div>}
    <LoadState pending={folders.isPending || requests.isPending} error={folders.error || requests.error} />
    {view === 'explorer' && manager && !dossierEmployeeId && <Card title="Dossiers">
      <div className="document-folders">
        <button onClick={() => { setFolder(null); setCategory(''); setPage(1); }}>Documents RH</button>
        {folders.data?.employees.map(person => <button key={person.id} onClick={() => { setFolder(person.id); setCategory(''); setPage(1); }}>{person.name}</button>)}
        <button onClick={() => { setFolder('internal'); setCategory(''); setPage(1); }}>Documents internes</button>
        <button onClick={() => { setFolder('archives'); setCategory(''); setPage(1); }}>Archives</button>
      </div>
      {typeof folder === 'number' && <div className="document-folders">{Object.entries(categories).filter(([key]) => key !== 'INTERNE').map(([key, label]) =>
        <button key={key} aria-pressed={category === key} onClick={() => { setCategory(key); setPage(1); }}>{label}</button>)}</div>}
    </Card>}
    {view === 'explorer' && <nav className="document-breadcrumb" aria-label="Fil d’Ariane">
      <button onClick={() => { setFolder(null); setCategory(''); }}>Documents RH</button>
      {folder !== null && <span> / {typeof folder === 'number' ? employee?.name : folder === 'internal' ? 'Documents internes' : 'Archives'}</span>}
      {category && <span> / {categories[category]}</span>}
    </nav>}
    {view === 'explorer' && <Card title="Rechercher et filtrer">
      <div className="document-filters">
        <label>Recherche<input type="search" value={search} onChange={event => { setSearch(event.target.value); setPage(1); }} /></label>
        <label>Statut<select value={status} onChange={event => { setStatus(event.target.value); setPage(1); }}>
          <option value="">Tous</option>{Object.entries(statuses).map(([key, label]) => <option key={key} value={key}>{label}</option>)}
        </select></label>
        <label>Depuis<input type="date" value={dateFrom} onChange={event => setDateFrom(event.target.value)} /></label>
        <label>Jusqu’au<input type="date" value={dateTo} onChange={event => setDateTo(event.target.value)} /></label>
      </div>
    </Card>}
    <Card title={view === 'review' ? 'Documents à examiner' : 'Documents'}>
      <LoadState pending={documents.isPending} error={documents.error} />
      {documents.data?.documents.length === 0 && <p>Aucun document.</p>}
      <div className="document-list">{documents.data?.documents.map(doc => <article key={doc.id}>
        <button className="document-title" onClick={() => { setSelection(doc); setReplacement(undefined); }}>{doc.title}</button>
        <small>{doc.employee_name || 'Pharmacie'} · {categories[doc.category]} · v{doc.version} · {statuses[doc.status]}</small>
        <small>{new Date(doc.uploaded_at).toLocaleDateString('fr-FR')} · {doc.original_filename}</small>
      </article>)}</div>
      {!!documents.data?.total && <div className="actions"><button disabled={page === 1} onClick={() => setPage(page - 1)}>Précédent</button>
        <span>Page {page} · {documents.data.total} documents</span>
        <button disabled={page * 30 >= documents.data.total} onClick={() => setPage(page + 1)}>Suivant</button></div>}
    </Card>
    {selection && <Card title="Détails du document">
      <p><strong>{selection.title}</strong> · {statuses[selection.status]} · v{selection.version}</p>
      {selection.rejection_reason && <p>Motif de rejet : {selection.rejection_reason}</p>}
      {manager && selection.employee_id && <Link to={`/employees?employe=${selection.employee_id}`}>Voir dossier employé</Link>}
      {selection.document_request_id && <p>Demande associée : #{selection.document_request_id}</p>}
      <div className="actions"><a className="button" href={`/api/documents/${selection.id}/file`} target="_blank" rel="noopener noreferrer">Aperçu</a>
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
      <h3>Historique des versions</h3><LoadState pending={history.isPending} error={history.error} />
      {history.data?.history.map(item => <p key={item.id}>v{item.version} · {statuses[item.status]} · {new Date(item.uploaded_at).toLocaleDateString('fr-FR')}</p>)}
    </Card>}
    {manager && view === 'review' && <Card title="Documents rejetés">
      <LoadState pending={rejected.isPending} error={rejected.error} />
      {rejected.data?.documents.length === 0 && <p>Aucun document rejeté.</p>}
      {rejected.data?.documents.map(doc => <p key={doc.id}><button onClick={() => setSelection(doc)}>{doc.title}</button> · {doc.employee_name}</p>)}
      {!!rejected.data?.total && rejected.data.total > 100 && <p>{rejected.data.total} documents rejetés. Affichage des 100 plus récents.</p>}
    </Card>}
    {(manager && (view === 'review' || typeof folder === 'number') || !manager) && <Card title={manager ? 'Demandes documentaires' : 'Documents demandés'}>
      {manager && view === 'review' && <label>Employé pour nouvelle demande<select value={typeof folder === 'number' ? folder : ''}
        onChange={event => setFolder(event.target.value ? Number(event.target.value) : null)}>
        <option value="">Choisir un employé</option>{folders.data?.employees.map(person =>
          <option key={person.id} value={person.id}>{person.name}</option>)}</select></label>}
      {manager && typeof folder === 'number' && <button onClick={() => setNewRequest(!newRequest)}>Demander un document</button>}
      {newRequest && <form className="document-form" onSubmit={event => { event.preventDefault(); requestDocument.mutate(); }}>
        <label>Catégorie<select value={requestCategory} onChange={event => setRequestCategory(event.target.value)}>
          {Object.entries(categories).filter(([key]) => key !== 'INTERNE').map(([key, label]) => <option key={key} value={key}>{label}</option>)}
        </select></label><label>Consignes<textarea required value={requestDescription} onChange={event => setRequestDescription(event.target.value)} /></label>
        <button className="primary" disabled={!requestDescription.trim() || requestDocument.isPending}>Envoyer la demande</button>
      </form>}
      <Feedback error={requestDocument.error || cancel.error} />
      {requests.data?.requests.filter(item => !dossierEmployeeId || item.employee_id === dossierEmployeeId).map(item => <article className="document-request" key={item.id}>
        <strong>{categories[item.category]} · {item.employee_name}</strong><p>{item.description}</p><small>{item.status === 'OPEN' ? 'En attente' : item.status === 'COMPLETED' ? 'Terminée' : 'Annulée'}</small>
        {item.status === 'OPEN' && <div className="actions">
          {!manager && <button onClick={() => { setRespondTo(item); setReplacement(undefined); }}>Répondre</button>}
          {manager && <button onClick={() => cancel.mutate(item.id)}>Annuler</button>}
        </div>}
      </article>)}
    </Card>}
    {(manager || !manager) && <Card title="Dépôt">
      {manager && folder !== 'internal' && typeof folder !== 'number' && !dossierEmployeeId
        ? <p>Choisissez un dossier employé ou « Documents internes ».</p>
        : <Upload key={`${folder}-${respondTo?.id}-${replacement?.id}`} manager={manager}
            employeeId={typeof folder === 'number' ? folder : dossierEmployeeId}
            requestId={activeRequest?.id} previousId={replacement?.id}
            initialCategory={activeRequest?.category || replacement?.category || (folder === 'internal' ? 'INTERNE' : undefined)}
            onDone={() => { setRespondTo(undefined); setReplacement(undefined); refresh(); }} />}
    </Card>}
  </section>;
}
