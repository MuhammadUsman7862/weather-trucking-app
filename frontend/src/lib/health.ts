/** Sample data when any capability's first provider is the simulator (no key for a live one). */
export function usesSampleData(providers: Record<string, unknown>): boolean {
  return ['routing', 'geocoding', 'weather'].some((k) => {
    const chain = providers[k]
    return Array.isArray(chain) && chain[0] === 'mock'
  })
}
