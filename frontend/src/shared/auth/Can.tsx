import type { ReactNode } from 'react'

import type { HotelModule } from './permissions'
import { useCan } from './use-can'

export interface CanProps {
  module: HotelModule
  /** Shown instead of the children when the role cannot use the module (nothing by default). */
  fallback?: ReactNode
  children: ReactNode
}

/** Conditional UI: renders the buttons and links of a module only for the roles that can use it. */
export function Can({ module, fallback = null, children }: CanProps) {
  return useCan()(module) ? <>{children}</> : <>{fallback}</>
}
