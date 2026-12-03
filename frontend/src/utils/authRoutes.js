// Only frontend destinations are allowed; never redirect to an external or API URL.
export function safeNext(value) {
  if (typeof value !== 'string' || !value.startsWith('/') || value.startsWith('//') || /[\\\u0000-\u0020\u007f]/.test(value)) return '/profile';
  try {
    const url = new URL(value, 'https://selena.invalid');
    if (url.origin !== 'https://selena.invalid') return '/profile';
    if (!/^\/(?:catalog(?:\.html)?\/?|profile\/?|cart\/?|checkout\/?|order-success\/[0-9a-fA-F-]{36}\/?|product\.html|product\/[^/]+\/?|manage(?:\/(?:catalogs|orders)|\/products\/(?:new|[^/]+\/edit))?\/?|)$/.test(url.pathname)) return '/profile';
    return url.pathname + url.search + url.hash;
  } catch { return '/profile'; }
}

export function loginPath(location) {
  return '/auth?' + new URLSearchParams({next: safeNext(location.pathname + location.search + location.hash)}).toString();
}

export function sessionState(user) {
  if (!user || typeof user.uuid !== 'string' || !user.uuid || typeof user.email !== 'string' || !user.email) {
    throw new Error('Сервер не подтвердил данные аккаунта.');
  }
  return {status: 'authenticated', user, error: ''};
}

export function sessionFailure(error) {
  if (error?.status === 401 || error?.status === 403) return {status: 'guest', user: null, error: ''};
  return {status: 'error', user: null, error: error?.message || 'Не удалось проверить авторизацию.'};
}

export const isAdmin = user => user?.role === 'Администратор';
