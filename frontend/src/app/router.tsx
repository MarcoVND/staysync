import { createBrowserRouter, type RouteObject } from 'react-router'

import { LoadingScreen } from '../features/loading/LoadingScreen'
import { LOGIN_PATH, requireHotelSession, setLoginNavigator } from '../shared/auth'

type PlaceholderPageName = keyof typeof import('../features/placeholders/placeholder-pages')

/** Pages of modules without a screen yet: one lazy chunk shared by all of them. */
function lazyPlaceholder(pageName: PlaceholderPageName): RouteObject['lazy'] {
  return async () => {
    const pages = await import('../features/placeholders/placeholder-pages')
    return { Component: pages[pageName] }
  }
}

// Every route loads its code on demand: nothing but the router is in the main bundle.
export const routes: RouteObject[] = [
  { path: LOGIN_PATH, lazy: () => import('../features/login/LoginPage') },
  {
    // Everything under this route is private: the session is restored (or the user is sent to the
    // login) in the loader, before any of the pages renders. The layout (staff or housekeeping)
    // depends on the role of that session.
    loader: requireHotelSession,
    HydrateFallback: LoadingScreen,
    lazy: () => import('./layouts/PrivateLayout'),
    children: [
      { path: '/', lazy: () => import('../features/home/HomePage') },
      { path: '/disponibilidad', lazy: lazyPlaceholder('AvailabilityPage') },
      { path: '/reservaciones', lazy: lazyPlaceholder('ReservationsPage') },
      { path: '/habitaciones', lazy: lazyPlaceholder('RoomsPage') },
      { path: '/limpieza', lazy: lazyPlaceholder('CleaningPage') },
      { path: '/caja', lazy: lazyPlaceholder('CashPage') },
      { path: '/mantenimiento', lazy: lazyPlaceholder('MaintenancePage') },
      { path: '/reportes', lazy: lazyPlaceholder('ReportsPage') },
      { path: '/configuracion', lazy: lazyPlaceholder('SettingsPage') },
      { path: '/mis-tareas', lazy: lazyPlaceholder('MyTasksPage') },
      { path: '/pendientes', lazy: lazyPlaceholder('PendingTasksPage') },
      { path: '/reportar-falla', lazy: lazyPlaceholder('ReportIssuePage') },
      { path: '/notificaciones', lazy: lazyPlaceholder('NotificationsPage') },
    ],
  },
  ...(import.meta.env.DEV
    ? [{ path: '/dev/componentes', lazy: () => import('../features/dev/ComponentGalleryPage') }]
    : []),
  { path: '*', lazy: () => import('../features/not-found/NotFoundPage') },
]

export function createAppRouter() {
  const router = createBrowserRouter(routes)
  setLoginNavigator((path) => {
    void router.navigate(path, { replace: true })
  })
  return router
}
