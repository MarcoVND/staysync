import { createBrowserRouter, type RouteObject } from 'react-router'

// Every route loads its code on demand: nothing but the router is in the main bundle.
export const routes: RouteObject[] = [
  { path: '/', lazy: () => import('../features/home/HomePage') },
  { path: '*', lazy: () => import('../features/not-found/NotFoundPage') },
]

export function createAppRouter() {
  return createBrowserRouter(routes)
}
