import { createContext, useCallback, useContext, useEffect, useRef, useState } from 'react';
import { useLocation } from 'react-router';
import { getMe } from '../api/profile';
import { logoutUser, postDjangoForm } from '../api/client';
import { sessionFailure, sessionState } from '../utils/authRoutes';

const AuthContext = createContext(null);

export function AuthProvider({children}) {
  const {pathname} = useLocation();
  const [state, setState] = useState({status:'loading', user:null, error:'', checkedPath:null});
  const version = useRef(0);
  const pending = useRef(null);
  const refresh = useCallback(async () => {
    const id = ++version.current;
    pending.current?.abort();
    const controller = new AbortController();
    pending.current = controller;
    let next;
    try { next = sessionState(await getMe({signal:controller.signal})); }
    catch (error) {
      if (controller.signal.aborted || id !== version.current) return null;
      next = sessionFailure(error);
    }
    if (id !== version.current || controller.signal.aborted) return null;
    setState({...next, checkedPath:pathname});
    return next;
  }, [pathname]);

  useEffect(() => {
    refresh();
    const onVisible = () => { if (document.visibilityState === 'visible') refresh(); };
    window.addEventListener('focus', refresh);
    window.addEventListener('selena:session-check', refresh);
    document.addEventListener('visibilitychange', onVisible);
    const timer = window.setInterval(onVisible, 30000);
    return () => {
      ++version.current;
      pending.current?.abort();
      window.removeEventListener('focus', refresh);
      window.removeEventListener('selena:session-check', refresh);
      document.removeEventListener('visibilitychange', onVisible);
      window.clearInterval(timer);
    };
  }, [refresh]);

  async function authenticate(mode, fields) {
    await postDjangoForm(mode === 'register' ? '/user/reg/' : '/user/auth/', fields);
    const next = await refresh();
    if (next?.status !== 'authenticated') throw new Error(next?.error || 'Не удалось подтвердить сессию. Повторите вход.');
    return next.user;
  }

  async function signOut() {
    await logoutUser();
    ++version.current;
    pending.current?.abort();
    setState({status:'guest', user:null, error:'', checkedPath:pathname});
  }

  return <AuthContext.Provider value={{...state, checked:state.checkedPath === pathname, refresh, authenticate, signOut}}>{children}</AuthContext.Provider>;
}

export function useAuth() {
  const value = useContext(AuthContext);
  if (!value) throw new Error('AuthProvider is missing');
  return value;
}
