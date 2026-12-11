import { useEffect, useState } from 'react'
import { isAbortError } from '../api/client'
import { getHealth } from '../api/endpoints'
import { usesSampleData } from '../lib/health'

type Status = 'checking' | 'live' | 'sample' | 'down'

const LABEL: Record<Status, string> = {
  checking: 'Connecting…',
  live: 'Live data',
  sample: 'Sample data',
  down: 'Server offline',
}

/** Small pill in the header: is the API up, and is it on live or simulated providers? */
export function ServerStatus() {
  const [status, setStatus] = useState<Status>('checking')
  useEffect(() => {
    const controller = new AbortController()
    getHealth(controller.signal)
      .then((h) => setStatus(usesSampleData(h.providers) ? 'sample' : 'live'))
      .catch((err) => {
        if (!isAbortError(err)) setStatus('down')
      })
    return () => controller.abort()
  }, [])
  return (
    <span className={`status-pill status-pill--${status}`} role="status" title="Routing server status">
      <span className="status-pill__dot" aria-hidden="true" />
      {LABEL[status]}
    </span>
  )
}

