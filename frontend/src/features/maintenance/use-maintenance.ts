import { keepPreviousData, useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import { ApiError } from '../../shared/api'
import { ROOM_STATUS_APPEARANCE, useToast } from '../../shared/design-system'
import { useFallbackPolling } from '../../shared/realtime'
import {
  closeReport,
  fetchMaintenanceReport,
  fetchMaintenanceReports,
  fetchReportableRooms,
  fetchReportPhoto,
  maintenanceQueryKeys,
  reportFailure,
  startRepair,
} from './maintenance-api'
import type { MaintenanceFilters } from './maintenance-filters'

const CONFLICT = 409
const NOT_FOUND = 404

export function isNotFound(error: unknown): boolean {
  return error instanceof ApiError && error.status === NOT_FOUND
}

/** The reports under the filters. The realtime channel refreshes them; it polls only while it is down. */
export function useMaintenanceReports(filters: MaintenanceFilters) {
  const refetchInterval = useFallbackPolling()
  return useQuery({
    queryKey: maintenanceQueryKeys.list(filters),
    queryFn: () => fetchMaintenanceReports(filters),
    placeholderData: keepPreviousData,
    refetchInterval,
    refetchOnWindowFocus: true,
  })
}

/** A report, refreshed like the list. A 404 is not retried. */
export function useMaintenanceReport(reportId: number) {
  const refetchInterval = useFallbackPolling()
  return useQuery({
    queryKey: maintenanceQueryKeys.detail(reportId),
    queryFn: () => fetchMaintenanceReport(reportId),
    retry: (failures, error) => !isNotFound(error) && failures < 2,
    refetchInterval,
    refetchOnWindowFocus: true,
  })
}

/** The private photo of a report. It leaves the memory with the screen (`gcTime: 0`), like its `no-store` asks. */
export function useReportPhoto(reportId: number) {
  return useQuery({
    queryKey: maintenanceQueryKeys.photo(reportId),
    queryFn: ({ signal }) => fetchReportPhoto(reportId, signal),
    retry: (failures, error) => !isNotFound(error) && failures < 2,
    staleTime: Infinity,
    gcTime: 0,
  })
}

export function useReportableRooms(locationId: number | null) {
  return useQuery({
    queryKey: maintenanceQueryKeys.rooms(locationId),
    queryFn: () => fetchReportableRooms(locationId),
  })
}

/** Sends the report. The form shows its errors; the reports are asked again when it works. */
export function useReportFailure() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: reportFailure,
    onSuccess: () => queryClient.invalidateQueries({ queryKey: maintenanceQueryKeys.all }),
  })
}

/** What the changes of the manager share: a 409 is explained with the API's message, and all is asked again. */
function useFollowUpFeedback(failureTitle: string) {
  const queryClient = useQueryClient()
  const { notify } = useToast()
  return {
    notify,
    onError: (error: Error) => {
      const conflict = error instanceof ApiError && error.status === CONFLICT
      notify({
        title: failureTitle,
        description: conflict ? error.message : 'Inténtalo de nuevo en unos momentos.',
        tone: conflict ? 'warning' : 'danger',
      })
    },
    onSettled: () => queryClient.invalidateQueries({ queryKey: maintenanceQueryKeys.all }),
  }
}

/** «Pasar a En proceso». */
export function useStartRepair(reportId: number) {
  const { notify, onError, onSettled } = useFollowUpFeedback('No se pudo actualizar el reporte')
  return useMutation({
    mutationFn: () => startRepair(reportId),
    onSuccess: () => {
      notify({ title: 'Reporte en proceso', tone: 'success' })
    },
    onError,
    onSettled,
  })
}

/** «Cerrar reporte»: the confirmation says how the room was left. */
export function useCloseReport(reportId: number) {
  const { notify, onError, onSettled } = useFollowUpFeedback('No se pudo cerrar el reporte')
  return useMutation({
    mutationFn: (notes: string) => closeReport(reportId, notes),
    onSuccess: ({ room }) => {
      notify({
        title: 'Reporte cerrado',
        description: `La habitación ${room.code} está: ${ROOM_STATUS_APPEARANCE[room.status].label}.`,
        tone: 'success',
      })
    },
    onError,
    onSettled,
  })
}
