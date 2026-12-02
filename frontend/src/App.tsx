import { useEffect, useState } from 'react'

type HealthResponse = { status: string }

export default function App() {
  const [message, setMessage] = useState('…')

  useEffect(() => {
    // Same domain as the page: Traefik sends /api/users/... to the user-service.
    // Locally, the Vite dev server forwards /api/users to Flask on port 5001 (see vite.config.ts).
    fetch('/api/users/health')
      .then((response) => {
        if (!response.ok) throw new Error(`HTTP ${response.status}`)
        return response.json() as Promise<HealthResponse>
      })
      .then((data) => setMessage(data.status))
      .catch((error: Error) => setMessage(`not reachable (${error.message})`))
  }, [])

  return (
    <main>
      <h1>Outlift</h1>
      <p className="muted">Group 18 · M7011E Design of Dynamic Web Systems</p>
      <p>
        user-service: <strong>{message}</strong>
      </p>
    </main>
  )
}
