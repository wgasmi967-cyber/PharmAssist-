import { useState, type FormEvent } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Link, useSearchParams } from 'react-router-dom';
import { api } from '../../services/api';
import type { Employee } from '../../types/domain';
import { Card, Feedback, LoadState } from '../../components/ui';
import { Documents } from '../documents/Documents';

const photoPath = (id: number) => `/employees/${id}/photo`;

function Portrait({ employee, version = 0 }: { employee: Employee; version?: number }) {
  const [failed, setFailed] = useState(false);
  const initials = employee.nom.trim().split(/\s+/).slice(0, 2).map(name => name[0]).join('');
  return <span className="employee-portrait" aria-hidden="true">
    {employee.has_photo && !failed
      ? <img src={`/api${photoPath(employee.id)}?v=${version}`} alt="" loading="lazy" onError={() => setFailed(true)} />
      : initials}
  </span>;
}

function EmployeeProfile({ employee }: { employee: Employee }) {
  const cache = useQueryClient();
  const [file, setFile] = useState<File>();
  const [version, setVersion] = useState(0);
  const [formError, setFormError] = useState('');
  const changePhoto = useMutation({
    mutationFn: (image: File | null) => api(photoPath(employee.id), image ? 'PUT' : 'DELETE', image ?? undefined),
    onSuccess: (_, image) => {
      cache.setQueryData<Employee[]>(['employees'], previous => previous?.map(person =>
        person.id === employee.id ? { ...person, has_photo: image !== null } : person));
      setVersion(prev => prev + 1);
      setFile(undefined);
      return cache.invalidateQueries({ queryKey: ['employees'] });
    },
  });

  function upload(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setFormError('');
    if (!file) return;
    if (!['image/jpeg', 'image/png', 'image/webp'].includes(file.type) || file.size > 5 * 1024 * 1024) {
      setFormError('Choisissez une photo JPEG, PNG ou WebP de 5 Mo maximum.');
      return;
    }
    changePhoto.mutate(file);
  }

  return <>
    <Link to="/employees">Voir toute l’équipe</Link>
    <h1>{employee.nom}</h1>
    <div className="employee-profile-grid">
      <Card>
        <div className="profile-portrait"><Portrait key={version} employee={employee} version={version} /></div>
        <form onSubmit={upload}>
          <label>Photo de profil<input key={version} type="file" accept="image/jpeg,image/png,image/webp"
            disabled={changePhoto.isPending} onChange={event => { setFile(event.target.files?.[0]); setFormError(''); changePhoto.reset(); }} /></label>
          <small>JPEG, PNG ou WebP · 5 Mo maximum</small>
          <div className="actions">
            <button type="submit" className="primary" disabled={!file || changePhoto.isPending}>
              {employee.has_photo ? 'Remplacer la photo' : 'Ajouter la photo'}
            </button>
            {employee.has_photo && <button type="button" disabled={changePhoto.isPending}
              onClick={() => { setFormError(''); changePhoto.mutate(null); }}>Retirer la photo</button>}
          </div>
        </form>
        {formError && <p className="error" role="alert">{formError}</p>}
        <Feedback error={changePhoto.error} pending={changePhoto.isPending}
          message={changePhoto.isSuccess ? (employee.has_photo ? 'Photo enregistrée.' : 'Photo retirée.') : undefined} />
      </Card>
      <Card title="Informations professionnelles">
        <dl className="employee-facts">
          <div><dt>Fonction</dt><dd>{employee.role}</dd></div>
          <div><dt>Contrat hebdomadaire</dt><dd>{employee.heures_semaine} h / semaine</dd></div>
          <div><dt>Disponibilités</dt><dd>{employee.disponibilites.join(', ') || '—'}</dd></div>
          <div><dt>Solde de congés de référence</dt><dd>{employee.jours_conge_restants} j</dd></div>
        </dl>
        <Link className="button" to={`/employees/accounts?employe=${employee.id}`}>Gérer le compte</Link>
      </Card>
    </div>
    <Card title="Documents RH"><Documents manager dossierEmployeeId={employee.id} /></Card>
  </>;
}

export function Team() {
  const [params] = useSearchParams();
  const [search, setSearch] = useState('');
  const team = useQuery({ queryKey: ['employees'], queryFn: () => api<Employee[]>('/employees') });
  if (!team.data) return <LoadState pending={team.isPending} error={team.error} />;
  const selected = team.data.find(employee => String(employee.id) === params.get('employe'));
  if (selected) return <EmployeeProfile key={selected.id} employee={selected} />;
  const employees = team.data.filter(employee => `${employee.nom} ${employee.role}`.toLocaleLowerCase('fr')
    .includes(search.trim().toLocaleLowerCase('fr')));

  return <>
    <h1>Employés</h1>
    <div className="directory-tools">
      <label>Rechercher un employé<input type="search" value={search} onChange={event => setSearch(event.target.value)} /></label>
      <Link className="button" to="/employees/accounts">Comptes et accès</Link>
    </div>
    <Card>
      {employees.length ? <div className="table-scroll" tabIndex={0} role="region" aria-label="Annuaire des employés">
        <table className="directory-table">
          <thead><tr><th scope="col">Employé</th><th scope="col">Fonction</th><th scope="col">Contrat hebdomadaire</th></tr></thead>
          <tbody>{employees.map(employee => <tr key={employee.id}>
            <th scope="row"><Link className="directory-person" to={`/employees?employe=${employee.id}`}>
              <Portrait employee={employee} /><span>{employee.nom}</span>
            </Link></th>
            <td>{employee.role}</td><td>{employee.heures_semaine} h / semaine</td>
          </tr>)}</tbody>
        </table>
      </div> : <p>Aucun employé trouvé.</p>}
    </Card>
  </>;
}
