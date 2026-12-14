const prefix = '/api/join/';

export function api<T = void>(path: string, method?: string, body?: unknown): Promise<T>;
export async function api(path: string, method = 'GET', body?: unknown): Promise<unknown> {
  const csrf = document.cookie
    .split('; ')
    .find((cookie) => cookie.startsWith('join_csrf='))
    ?.split('=')[1];
  const response = await fetch(prefix + path, {
    method,
    headers: { 'Content-Type': 'application/json', 'X-CSRFToken': csrf ?? '' },
    body: body === undefined ? undefined : JSON.stringify(body),
    cache: 'no-store',
  });
  if (!response.ok) {
    const error = await response.json().catch(() => ({}));
    throw Object.assign(new Error(error.detail ?? 'Join API request failed'), {
      status: response.status,
    });
  }
  const content = await response.text();
  return content ? JSON.parse(content) : undefined;
}
