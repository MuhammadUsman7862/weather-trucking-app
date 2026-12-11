/** Helpers for the `YYYY-MM-DDTHH:MM` wall-clock strings used by <input type="datetime-local"> and the API. */

const pad = (n: number) => String(n).padStart(2, '0')

export function toLocalInputValue(d: Date): string {
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}`
}

/** Parses a wall-clock string as browser-local time. Returns null if malformed or not a real date. */
export function parseLocalInputValue(s: string): Date | null {
  const m = /^(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2})$/.exec(s.trim())
  if (!m) return null
  const [y, mo, d, h, mi] = m.slice(1).map(Number)
  const date = new Date(y, mo - 1, d, h, mi)
  if (date.getFullYear() !== y || date.getMonth() !== mo - 1 || date.getDate() !== d || date.getHours() !== h) {
    // Rolled over (e.g. Feb 30) — or a DST gap, which the server handles; accept the gap case.
    if (date.getFullYear() !== y || date.getMonth() !== mo - 1 || date.getDate() !== d) return null
  }
  return date
}

/** The next quarter hour from `now`, a sensible default departure. */
export function nextQuarterHour(now: Date = new Date()): Date {
  const d = new Date(now)
  d.setSeconds(0, 0)
  d.setMinutes(Math.ceil((d.getMinutes() + 1) / 15) * 15)
  return d
}

export function formatDuration(seconds: number): string {
  const totalMin = Math.round(seconds / 60)
  const h = Math.floor(totalMin / 60)
  const m = totalMin % 60
  if (h === 0) return `${m} min`
  return m === 0 ? `${h} h` : `${h} h ${m} min`
}

/**
 * Formats an ISO time that carries its own offset (e.g. 2026-12-11T08:00:00-07:00)
 * in *that* zone's wall-clock time, so ETAs read in the local time at that place.
 */
export function formatWallClock(iso: string, opts: { withDate?: boolean } = {}): string {
  const m = /^(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2})/.exec(iso)
  if (!m) return iso
  const [, y, mo, d, h, mi] = m
  const hour = Number(h)
  const time = `${((hour + 11) % 12) + 1}:${mi} ${hour < 12 ? 'AM' : 'PM'}`
  if (!opts.withDate) return time
  const date = new Date(Date.UTC(Number(y), Number(mo) - 1, Number(d)))
  const day = date.toLocaleDateString('en-US', { weekday: 'short', month: 'short', day: 'numeric', timeZone: 'UTC' })
  return `${day}, ${time}`
}
