import { createBrowserRouter, redirect, type RouteObject } from 'react-router'

import { LoadingScreen } from '../features/loading/LoadingScreen'
import { RouteErrorBoundary, StandaloneRouteErrorBoundary } from '../features/system/RouteErrorBoundary'
import {
  LOGIN_PATH,
  redirectSignedInHotelUser,
  requireHotelSession,
  PANEL_HOME_PATH,
  PANEL_LOGIN_PATH,
  redirectSignedInPanelUser,
  requirePanelSession,
  setLoginNavigator,
  setPanelLoginNavigator,
} from '../shared/auth'
import { platformAccessFor, type PlatformPath } from './platform-access'
import { ACCOUNT_PATH, accessFor, accessForAnyRole, type PrivatePath } from './route-access'

type PlaceholderPageName = keyof typeof import('../features/placeholders/placeholder-pages')

/** Pages of modules without a screen yet: one lazy chunk shared by all of them. */
function lazyPlaceholder(pageName: PlaceholderPageName): RouteObject['lazy'] {
  return async () => {
    const pages = await import('../features/placeholders/placeholder-pages')
    return { Component: pages[pageName] }
  }
}

/** Screens of the panel that arrive with HU-39 (hotels), HU-37 (team) and HU-43 (audit log). */
function lazyPlatformPlaceholder(
  pageName: keyof typeof import('../features/platform/platform-placeholders'),
): RouteObject['lazy'] {
  return async () => {
    const pages = await import('../features/platform/platform-placeholders')
    return { Component: pages[pageName] }
  }
}

/** A private page: lazy, and declaring the modules it needs (the gate shows the 403 otherwise). */
function privatePage(path: PrivatePath, lazy: RouteObject['lazy']): RouteObject {
  return { path, lazy, handle: accessFor(path) }
}

function platformPage(path: PlatformPath, lazy: RouteObject['lazy']): RouteObject {
  return { path, lazy, handle: platformAccessFor(path) }
}

// Every route loads its code on demand: nothing but the router is in the main bundle.
export const routes: RouteObject[] = [
  {
    path: LOGIN_PATH,
    loader: redirectSignedInHotelUser,
    lazy: () => import('../features/login/LoginPage'),
    ErrorBoundary: StandaloneRouteErrorBoundary,
  },
  // Public: the person arrives from an email (or from the login) without a session.
  {
    path: '/recuperar',
    lazy: () => import('../features/password/ForgotPasswordPage'),
    ErrorBoundary: StandaloneRouteErrorBoundary,
  },
  {
    path: '/restablecer',
    lazy: () => import('../features/password/SetPasswordPage'),
    ErrorBoundary: StandaloneRouteErrorBoundary,
  },
  {
    path: '/activar-cuenta',
    lazy: () => import('../features/password/SetPasswordPage'),
    ErrorBoundary: StandaloneRouteErrorBoundary,
  },
  {
    // Everything under this route is private: the session is restored (or the user is sent to the
    // login) in the loader, before any of the pages renders. The layout (staff or housekeeping)
    // depends on the role of that session.
    loader: requireHotelSession,
    HydrateFallback: LoadingScreen,
    ErrorBoundary: StandaloneRouteErrorBoundary,
    lazy: () => import('./layouts/PrivateLayout'),
    children: [
      {
        // Checks the modules each page declares; its own boundary keeps the layout on screen.
        lazy: () => import('./layouts/RouteAccessGate'),
        ErrorBoundary: RouteErrorBoundary,
        children: [
          privatePage('/', () => import('../features/home/HomePage')),
          privatePage('/disponibilidad', () => import('../features/availability/AvailabilityPage')),
          privatePage('/reservaciones', () => import('../features/reservations/ReservationsPage')),
          privatePage(
            '/reservaciones/nueva',
            () => import('../features/reservations/NewReservationPage'),
          ),
          privatePage(
            '/reservaciones/:id/editar',
            () => import('../features/reservations/EditReservationPage'),
          ),
          // «Mejor reprogramar» of the cancel dialog links to it too.
          privatePage(
            '/reservaciones/:id/reprogramar',
            () => import('../features/reservations/RescheduleReservationPage'),
          ),
          privatePage(
            '/reservaciones/:id/check-in',
            () => import('../features/reservations/CheckInPage'),
          ),
          privatePage(
            '/reservaciones/:id/check-out',
            () => import('../features/reservations/CheckOutPage'),
          ),
          privatePage(
            '/reservaciones/:id',
            () => import('../features/reservations/ReservationDetailPage'),
          ),
          privatePage('/huespedes', () => import('../features/guests/GuestsPage')),
          privatePage('/huespedes/:id', () => import('../features/guests/GuestDetailPage')),
          privatePage('/habitaciones', () => import('../features/room-board/RoomBoardPage')),
          privatePage('/limpieza', () => import('../features/cleaning/CleaningPage')),
          // «Mi turno»: the payments of the open shift and the cut (HU-23).
          privatePage('/caja', () => import('../features/cash/MyShiftPage')),
          privatePage('/caja/cortes', () => import('../features/cash/CashCutsPage')),
          // The receipt of a payment (HU-21): printed on letter or 80 mm paper, or sent by email.
          privatePage('/comprobantes/:id', () => import('../features/payments/ReceiptPage')),
          privatePage('/mantenimiento', () => import('../features/maintenance/MaintenancePage')),
          privatePage(
            '/mantenimiento/:id',
            () => import('../features/maintenance/MaintenanceReportPage'),
          ),
          privatePage('/reportes', lazyPlaceholder('ReportsPage')),
          privatePage('/configuracion', () => import('../features/settings/SettingsPage')),
          privatePage('/config/locaciones', () => import('../features/locations/LocationsPage')),
          privatePage('/config/tipos', () => import('../features/room-types/RoomTypesPage')),
          privatePage('/config/habitaciones', () => import('../features/rooms/RoomsPage')),
          privatePage('/config/temporadas', () => import('../features/seasons/SeasonsPage')),
          privatePage('/config/politicas', () => import('../features/policies/PoliciesPage')),
          privatePage(
            '/config/cargos-extra',
            () => import('../features/extra-charges/ExtraChargesPage'),
          ),
          privatePage('/config/usuarios', () => import('../features/users/UsersPage')),
          privatePage('/config/usuarios/:id', () => import('../features/users/UserDetailPage')),
          privatePage('/mis-tareas', () => import('../features/cleaning/MyTasksPage')),
          privatePage('/mis-tareas/:id', () => import('../features/cleaning/MyTaskDetailPage')),
          privatePage('/pendientes', () => import('../features/cleaning/PendingTasksPage')),
          privatePage('/reportar-falla', () => import('../features/maintenance/ReportFailurePage')),
          privatePage('/notificaciones', () => import('../features/notifications/NotificationsPage')),
          {
            path: ACCOUNT_PATH,
            lazy: () => import('../features/account/AccountPage'),
            handle: accessForAnyRole(),
          },
        ],
      },
    ],
  },
  // The panel of the StaySync team: its own login, session, layout and permissions.
  {
    path: PANEL_LOGIN_PATH,
    loader: redirectSignedInPanelUser,
    lazy: () => import('../features/platform/PlatformLoginPage'),
    ErrorBoundary: StandaloneRouteErrorBoundary,
  },
  {
    path: '/admin/activar-cuenta',
    lazy: () => import('../features/platform/ActivatePlatformAccountPage'),
    ErrorBoundary: StandaloneRouteErrorBoundary,
  },
  {
    path: '/admin',
    loader: requirePanelSession,
    HydrateFallback: LoadingScreen,
    ErrorBoundary: StandaloneRouteErrorBoundary,
    lazy: () => import('./layouts/platform/PlatformLayout'),
    children: [
      { index: true, loader: () => redirect(PANEL_HOME_PATH) },
      {
        lazy: () => import('./layouts/platform/PlatformAccessGate'),
        ErrorBoundary: RouteErrorBoundary,
        children: [
          platformPage('/admin/hoteles', () => import('../features/platform/hotels/PlatformHotelsPage')),
          platformPage('/admin/hoteles/nuevo', () => import('../features/platform/hotels/PlatformNewHotelPage')),
          platformPage(
            '/admin/hoteles/:id',
            () => import('../features/platform/hotels/PlatformHotelDetailPage'),
          ),
          platformPage('/admin/equipo', lazyPlatformPlaceholder('PlatformTeamPage')),
          platformPage('/admin/bitacora', lazyPlatformPlaceholder('PlatformAuditPage')),
          platformPage(
            '/admin/cuenta/seguridad',
            () => import('../features/platform/PlatformSecurityPage'),
          ),
        ],
      },
    ],
  },
  ...(import.meta.env.DEV
    ? [{ path: '/dev/componentes', lazy: () => import('../features/dev/ComponentGalleryPage') }]
    : []),
  {
    path: '*',
    lazy: () => import('../features/not-found/NotFoundPage'),
    ErrorBoundary: StandaloneRouteErrorBoundary,
  },
]

export function createAppRouter() {
  const router = createBrowserRouter(routes)
  setLoginNavigator((path) => {
    void router.navigate(path, { replace: true })
  })
  setPanelLoginNavigator((path) => {
    void router.navigate(path, { replace: true })
  })
  return router
}
