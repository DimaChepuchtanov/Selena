import { Link, Navigate, useLocation, useSearchParams } from 'react-router';
import { useAuth } from '../context/AuthContext';
import { isAdmin, loginPath, safeNext } from '../utils/authRoutes';

function SessionStatus({auth}) {
  return <main className="sz-404">
    {auth.status === 'error' && auth.checked ? <>
      <h1>Не удалось проверить авторизацию</h1>
      <p role="alert">{auth.error}</p>
      <button className="button button--gold" type="button" onClick={auth.refresh}>Повторить</button>
      <Link to="/">На главную</Link>
    </> : <p className="sz-loading" role="status">Проверяем авторизацию...</p>}
  </main>;
}

export function ProtectedRoute({children, admin = false}) {
  const auth = useAuth();
  const location = useLocation();
  if (!auth.checked || auth.status === 'loading' || auth.status === 'error') return <SessionStatus auth={auth}/>;
  if (auth.status === 'guest') return <Navigate to={loginPath(location)} replace/>;
  if (admin && !isAdmin(auth.user)) return <main className="sz-404">
    <h1>Доступ ограничен</h1><p>Для управления каталогом необходимы права администратора.</p>
    <Link to="/profile">Личный кабинет</Link>
  </main>;
  return children;
}

export function GuestRoute({children}) {
  const auth = useAuth();
  const [params] = useSearchParams();
  if (!auth.checked || auth.status === 'loading' || auth.status === 'error') return <SessionStatus auth={auth}/>;
  if (auth.status === 'authenticated') return <Navigate to={safeNext(params.get('next'))} replace/>;
  return children;
}
