import { useQuery } from '@tanstack/react-query'

import { cashQueryKeys, fetchCurrentShift } from './cash-api'

/** The open shift of the signed-in user (`data` is `null` when there is none). */
export function useCurrentShift() {
  return useQuery({ queryKey: cashQueryKeys.currentShift, queryFn: fetchCurrentShift })
}
