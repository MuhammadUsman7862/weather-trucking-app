import type { StyleSpecification } from 'maplibre-gl'

/** OpenFreeMap: free vector tiles, no key. Override with VITE_MAP_STYLE_URL (any MapLibre style JSON). */
export const STYLE_URL: string = import.meta.env.VITE_MAP_STYLE_URL || 'https://tiles.openfreemap.org/styles/liberty'

/** Plain background, used when the basemap style cannot be fetched, so routes and weather still draw. */
export const FALLBACK_STYLE: StyleSpecification = {
  version: 8,
  sources: {},
  layers: [{ id: 'background', type: 'background', paint: { 'background-color': '#e6ebf1' } }],
}

export async function loadBasemap(signal: AbortSignal): Promise<{ style: StyleSpecification; fallback: boolean }> {
  const timeout = AbortSignal.timeout(8000)
  try {
    const res = await fetch(STYLE_URL, { signal: AbortSignal.any([signal, timeout]) })
    if (!res.ok) throw new Error(`HTTP ${res.status}`)
    return { style: (await res.json()) as StyleSpecification, fallback: false }
  } catch (err) {
    if (signal.aborted) throw err
    return { style: FALLBACK_STYLE, fallback: true }
  }
}
