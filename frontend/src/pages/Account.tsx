import { useEffect, useState } from 'react'
import { api, errorText } from '../api'
import { logout } from '../auth'
import { PrivacyNoticeText } from '../privacy'
import type { Challenge, Consent, Invitation, User, Workout } from '../types'

export default function Account() {
  const [profile, setProfile] = useState<User | null>(null)
  const [consent, setConsent] = useState<Consent | null>(null)
  const [confirming, setConfirming] = useState(false)
  const [error, setError] = useState('')

  useEffect(() => {
    api<User>('/api/users/me').then(setProfile, (e) => setError(errorText(e)))
    api<Consent>('/api/users/me/consent').then(setConsent, (e) => setError(errorText(e)))
  }, [])

  // GDPR right of access: everything both services store about you, in one JSON file.
  async function exportData() {
    try {
      const [userService, workouts, challenges, invitations] = await Promise.all([
        api<unknown>('/api/users/me/export'),
        api<Workout[]>('/api/workouts'),
        api<Challenge[]>('/api/challenges'),
        api<Invitation[]>('/api/challenges/invitations'),
      ])
      const data = {
        exported_at: new Date().toISOString(),
        user_service: userService, // profile, friendships, privacy consent
        challenge_service: { workouts, challenges, invitations }, // workouts with exercises, challenges
      }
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
      <div className="panel notice">
        <PrivacyNoticeText />
        {consent?.accepted_at && (
          <p className="muted">You agreed to this notice on {new Date(consent.accepted_at).toLocaleString()}.</p>
        )}
      </div>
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
