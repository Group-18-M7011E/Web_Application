/** Monday (UTC, as YYYY-MM-DD) of the current week plus `weeksAhead` weeks; matches the backend's UTC weeks. */
export function mondayUtc(weeksAhead = 0): string {
  const day = new Date()
  const daysSinceMonday = (day.getUTCDay() + 6) % 7
  day.setUTCDate(day.getUTCDate() - daysSinceMonday + 7 * weeksAhead)
  return day.toISOString().slice(0, 10)
}
