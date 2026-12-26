/** The paths of the maintenance screens (HU-28). */
export const MAINTENANCE_PATH = '/mantenimiento'
export const REPORT_FAILURE_PATH = '/reportar-falla'
/** The query parameter with the room already chosen. */
export const ROOM_PARAM = 'habitacion'

export function reportFailurePath(roomId: number): string {
  return `${REPORT_FAILURE_PATH}?${ROOM_PARAM}=${String(roomId)}`
}

export function maintenanceReportPath(reportId: number): string {
  return `${MAINTENANCE_PATH}/${String(reportId)}`
}
