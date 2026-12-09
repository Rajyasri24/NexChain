export const RECOVERY_THRESHOLD_DAYS = 0.25

export function needsAction(delayDays: number | null | undefined) {
  return Number(delayDays || 0) > RECOVERY_THRESHOLD_DAYS
}

export function operationalStatus(delayDays: number | null | undefined) {
  return needsAction(delayDays) ? 'Needs action' : 'Monitor'
}
