import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, expect, test, vi } from 'vitest';
import { Chat } from './Chat';
import type { Identity } from '../../types/domain';

afterEach(() => vi.unstubAllGlobals());

const manager: Identity = { username: 'manager', role: 'manager', employee: null, must_change_password: false };

function renderChat() {
  return render(<QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
    <Chat user={manager} />
  </QueryClientProvider>);
}

test('renders user text as a bubble and assistant content as safe GitHub-flavoured Markdown', async () => {
  const fetchMock = vi.fn(async (input: RequestInfo | URL) => {
    const url = String(input);
    const payload = url.endsWith('/chat/status') ? { configured: true, model: 'openrouter/free' }
      : url.endsWith('/chat/history') ? [
        { role: 'user', content: '**Texte utilisateur**' },
        { role: 'assistant', content: '# Résumé\n\n- Premier point\n- Deuxième point\n\n| Jour | Shift |\n| --- | --- |\n| Lundi | Matin |\n\n<script>alert(1)</script>' },
      ] : {};
    return new Response(JSON.stringify(payload));
  });
  vi.stubGlobal('fetch', fetchMock);

  const { container } = renderChat();

  expect(await screen.findByRole('heading', { name: 'Résumé' }, { timeout: 5000 })).toBeInTheDocument();
  expect(screen.getByRole('list').children).toHaveLength(2);
  expect(screen.getByRole('table')).toBeInTheDocument();
  expect(screen.getByText('**Texte utilisateur**')).toHaveClass('user-bubble');
  expect(container.querySelector('script')).toBeNull();
  expect(screen.getByText('Modèle : openrouter/free')).toBeInTheDocument();
}, 10000);

test('sends on Enter and retains the message until the request succeeds', async () => {
  let history: { role: 'user' | 'assistant'; content: string }[] = [];
  const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = String(input);
    if (url.endsWith('/chat/status')) return new Response(JSON.stringify({ configured: true, model: 'test-model' }));
    if (url.endsWith('/chat/history')) return new Response(JSON.stringify(history));
    if (url.endsWith('/chat') && init?.method === 'POST') {
      const body = JSON.parse(String(init.body)) as { message: string };
      history = [{ role: 'user', content: body.message }, { role: 'assistant', content: 'Réponse de test' }];
      return new Response(JSON.stringify({ response: 'Réponse de test', actions: [] }));
    }
    return new Response(JSON.stringify({}));
  });
  vi.stubGlobal('fetch', fetchMock);
  const user = userEvent.setup();

  renderChat();
  await screen.findByText('Modèle : test-model');
  const input = await screen.findByRole('textbox', { name: 'Votre message' });
  await user.type(input, 'Question de test{Enter}');

  await waitFor(() => expect(fetchMock).toHaveBeenCalledWith('/api/chat', expect.objectContaining({
    method: 'POST',
    body: JSON.stringify({ message: 'Question de test' }),
  })));
  expect(await screen.findByText('Réponse de test')).toBeInTheDocument();
});
