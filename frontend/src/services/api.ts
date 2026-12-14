export class ApiError extends Error {
  constructor(public status: number, message: string) { super(message); }
}

export async function api<T>(path: string, method = 'GET', body?: unknown): Promise<T> {
  const file = body instanceof Blob ? body : null;
  const response = await fetch(`/api${path}`, {
    method, credentials: 'same-origin',
    headers: { 'Content-Type': file?.type || 'application/json', 'X-PharmAssist': '1' },
    body: file ?? (body === undefined ? undefined : JSON.stringify(body)),
  });
  if (!response.ok) {
    if (response.status === 401 && path !== '/auth/login' && path !== '/auth/me') {
      window.dispatchEvent(new Event('pharmassist-session-expired'));
    }
    const error = await response.json().catch(() => ({}));
    throw new ApiError(response.status, typeof error.detail === 'string' ? error.detail : 'Requête invalide. Vérifiez les champs.');
  }
  return response.json() as Promise<T>;
}
