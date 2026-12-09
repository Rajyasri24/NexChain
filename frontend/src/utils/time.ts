export function formatDurationDays(days: number | null | undefined) {
  const safe = Math.max(0, Number(days || 0))
  const totalHours = Math.round(safe * 24)
  const d = Math.floor(totalHours / 24)
  const h = totalHours % 24
  if (d === 0) return `${h} hr`
  if (h === 0) return `${d} day${d === 1 ? '' : 's'}`
  return `${d} day${d === 1 ? '' : 's'} ${h} hr`
}

export function formatMinutes(minutes: number | null | undefined) {
  const total = Math.max(0, Math.round(Number(minutes || 0)))
  const h = Math.floor(total / 60)
  const m = total % 60
  if (h === 0) return `${m} min`
  if (m === 0) return `${h} hr`
  return `${h} hr ${m} min`
}
