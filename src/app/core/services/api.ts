const prefix = '/api/join/';

export function api<T = void>(
  path: string,
  method?: string,
  body?: unknown,
  catalogTeam?: string | null,
): Promise<T>;
export async function api(
  path: string,
  method = 'GET',
  body?: unknown,
  catalogTeam?: string | null,
): Promise<unknown> {
  const csrf = document.cookie
    .split('; ')
    .find((cookie) => cookie.startsWith('join_csrf='))
    ?.split('=')[1];
  const team =
    path.startsWith('projects/') && catalogTeam !== undefined
      ? catalogTeam
      : sessionStorage.getItem('joinTeam');
  const headers: Record<string, string> = {
    'Content-Type': 'application/json',
    'X-CSRFToken': csrf ?? '',
  };
  const board = sessionStorage.getItem('joinBoard');
  const data = /^(tasks|subtasks|contacts)\//.test(path);
  if (team && (data || path.startsWith('projects/'))) headers['X-Join-Team'] = team;
  if (data && board) headers['X-Join-Board'] = board;
  const response = await fetch(prefix + path, {
    method,
    headers,
    body: body === undefined ? undefined : JSON.stringify(body),
    cache: 'no-store',
  });
  if (!response.ok) {
    const error = await response.json().catch(() => ({}));
    throw Object.assign(new Error(error.detail ?? 'Join API request failed'), {
      status: response.status,
      retryAfter: response.status === 429 ? Number(response.headers.get('Retry-After')) : undefined,
      body: error,
    });
  }
  const content = await response.text();
  return content ? JSON.parse(content) : undefined;
}
