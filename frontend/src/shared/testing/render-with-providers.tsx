import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render } from '@testing-library/react'
import type { ReactNode } from 'react'
import { MemoryRouter, Route, Routes } from 'react-router'

import { ToastProvider } from '../design-system'

export interface RenderOptions {
  /** Where the router starts, and the route pattern the screen is mounted on. */
  path: string
  routePath?: string
  /** Other routes of the app the screen links to (so a click on a link has somewhere to land). */
  otherRoutes?: Record<string, ReactNode>
}

export function renderWithProviders(ui: ReactNode, options: RenderOptions) {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  })
  return render(
    <QueryClientProvider client={queryClient}>
      <ToastProvider>
        <MemoryRouter initialEntries={[options.path]}>
          <Routes>
            <Route path={options.routePath ?? options.path} element={ui} />
            {Object.entries(options.otherRoutes ?? {}).map(([path, element]) => (
              <Route key={path} path={path} element={element} />
            ))}
          </Routes>
        </MemoryRouter>
      </ToastProvider>
    </QueryClientProvider>,
  )
}
