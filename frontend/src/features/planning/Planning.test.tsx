import { render, screen } from '@testing-library/react';
import { expect, test } from 'vitest';
import { PlanningTable, ShiftPlanningTable } from './Planning';

test('shift view lists full-day staff once and highlights the linked half-day', () => {
  render(<ShiftPlanningTable planning={{ lundi: {
    matin: ['Alice', 'Sophie'], apres_midi: ['Karim', 'Sophie'],
  } }} focus={{ jour: 'lundi', shift: 'matin' }} />);
  const cells = screen.getAllByRole('row').slice(1).map(row => row.querySelector('td'));
  expect(cells[0]).toHaveTextContent('Alice');
  expect(cells[1]).toHaveTextContent('Karim');
  expect(cells[2]).toHaveTextContent('Sophie');
  expect(screen.getAllByText('Sophie')).toHaveLength(1);
  expect(cells[0]).toHaveClass('planning-focus');
  expect(cells[2]).toHaveClass('planning-focus');
});

test('staffing warnings stay with their half-day and never become a full-day employee', () => {
  const warning = '⚠️ AUCUN PDE DISPONIBLE';
  render(<ShiftPlanningTable planning={{ lundi: { matin: [warning], apres_midi: [warning] } }} />);
  const cells = screen.getAllByRole('row').slice(1).map(row => row.querySelector('td'));
  expect(cells[0]).toHaveTextContent('Aucun PDE disponible');
  expect(cells[1]).toHaveTextContent('Aucun PDE disponible');
  expect(cells[2]).toHaveTextContent('—');
});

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
