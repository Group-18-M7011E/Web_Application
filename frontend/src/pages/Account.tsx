import { useEffect, useState } from 'react'
import { api, errorText } from '../api'
import { logout } from '../auth'
import type { User } from '../types'

export default function Account() {
  const [profile, setProfile] = useState<User | null>(null)
  const [confirming, setConfirming] = useState(false)
  const [error, setError] = useState('')

  useEffect(() => {
    api<User>('/api/users/me').then(setProfile, (e) => setError(errorText(e)))
  }, [])

  // GDPR right of access: download everything the user-service stores about you as a JSON file.
  async function exportData() {
    try {
      const data = await api<unknown>('/api/users/me/export')
      const url = URL.createObjectURL(new Blob([JSON.stringify(data, null, 2)], { type: 'application/json' }))
      const link = document.createElement('a')
      link.href = url
      link.download = 'outlift-export.json'
      link.click()
      URL.revokeObjectURL(url)
    } catch (e) {
      setError(errorText(e))
    }
  }

  // GDPR right to erasure: deletes profile, friendships, workouts, challenges and the Keycloak account.
  async function deleteAccount() {
    try {
      await api('/api/users/me', { method: 'DELETE' })
      await logout()
    } catch (e) {
      setError(errorText(e))
    }
  }

  return (
    <section>
      <h2>Your account</h2>
      {profile && (
        <p>
          {profile.display_name} <span className="muted">@{profile.username} · member since {profile.created_at.slice(0, 10)}</span>
        </p>
      )}
      <p className="muted">
        Outlift stores only your username, display name, friends and workouts. Workouts are visible only to friends who
        share a challenge with you.
      </p>
      <button onClick={exportData}>Download my data</button>{' '}
      {!confirming ? (
        <button className="secondary" onClick={() => setConfirming(true)}>
          Delete my account
        </button>
      ) : (
        <span>
          This deletes everything and cannot be undone.{' '}
          <button className="danger" onClick={deleteAccount}>
            Yes, delete
          </button>{' '}
          <button className="secondary" onClick={() => setConfirming(false)}>
            Cancel
          </button>
        </span>
      )}
      {error && <p className="error">{error}</p>}
    </section>
  )
}
