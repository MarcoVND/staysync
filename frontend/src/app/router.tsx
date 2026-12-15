import { createBrowserRouter, type RouteObject } from 'react-router'

import { LoadingScreen } from '../features/loading/LoadingScreen'
import { LOGIN_PATH, requireHotelSession, setLoginNavigator } from '../shared/auth'

// Every route loads its code on demand: nothing but the router is in the main bundle.
export const routes: RouteObject[] = [
  { path: LOGIN_PATH, lazy: () => import('../features/login/LoginPage') },
  {
    // Everything under this route is private: the session is restored (or the user is sent to the
    // login) in the loader, before any of the pages renders.
    loader: requireHotelSession,
    HydrateFallback: LoadingScreen,
    children: [{ path: '/', lazy: () => import('../features/home/HomePage') }],
  },
  { path: '*', lazy: () => import('../features/not-found/NotFoundPage') },
]

export function createAppRouter() {
  const router = createBrowserRouter(routes)
  setLoginNavigator((path) => {
    void router.navigate(path, { replace: true })
  })
  return router
}
