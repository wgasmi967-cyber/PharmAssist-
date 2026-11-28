import { render, screen } from '@testing-library/react';
import { expect, test } from 'vitest';
import { PlanningTable } from './Planning';

test('two half-day assignments render a full day and empty days remain off', () => {
  render(<PlanningTable employees={[{ id: 1, nom: 'Sophie Martin', role: 'PDE', qualifie: true, heures_semaine: 35, jours_conge_restants: 12, disponibilites: ['lundi'] }]} planning={{ lundi: { matin: ['Sophie Martin'], apres_midi: ['Sophie Martin'] } }} />);
  expect(screen.getByText('Journée')).toBeInTheDocument();
  expect(screen.getAllByText('—')).toHaveLength(5);
});

test('compliance deep link identifies the affected planning day and shift', () => {
  render(<PlanningTable focus={{ jour: 'lundi', shift: 'matin' }} employees={[{ id: 1, nom: 'Sophie Martin', role: 'PDE', qualifie: true, heures_semaine: 35, jours_conge_restants: 12, disponibilites: ['lundi'] }]} planning={{ lundi: { matin: ['Sophie Martin'], apres_midi: [] } }} />);
  expect(screen.getByRole('cell', { name: 'lundi · Matin · Sophie Martin · Planifié' })).toHaveClass('planning-focus');
});

test('morning focus does not present afternoon-only employee as assigned that morning', () => {
  render(<PlanningTable focus={{ jour: 'lundi', shift: 'matin' }} employees={[{ id: 1, nom: 'Sophie Martin', role: 'PDE', qualifie: true, heures_semaine: 35, jours_conge_restants: 12, disponibilites: ['lundi'] }]} planning={{ lundi: { matin: [], apres_midi: ['Sophie Martin'] } }} />);
  expect(screen.getByRole('cell', { name: 'lundi · Matin · Sophie Martin · Non planifié' })).toHaveTextContent('Non planifié');
});
