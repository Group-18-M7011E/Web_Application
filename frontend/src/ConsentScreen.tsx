import { useState } from 'react'
import { api, errorText } from './api'
import { logout } from './auth'
import Logo from './Logo'
import { PRIVACY_NOTICE_VERSION, PrivacyNoticeText } from './privacy'

/** Shown after login until the user has agreed to the current privacy notice. */
export default function ConsentScreen({ onAccepted }: { onAccepted: () => void }) {
  const [declining, setDeclining] = useState(false)
  const [error, setError] = useState('')

  async function accept() {
    try {
      await api('/api/users/me/consent', { method: 'POST', body: { version: PRIVACY_NOTICE_VERSION } })
      onAccepted()
    } catch (e) {
      setError(errorText(e))
    }
  }

  async function declineAndDelete() {
    try {
      await api('/api/users/me', { method: 'DELETE' })
      await logout()
    } catch (e) {
      setError(errorText(e))
    }
  }

  return (
    <div className="consent-page">
      <section className="card consent-card">
        <Logo />
        <h1>Before you start</h1>
        <PrivacyNoticeText />
        {error && <p className="error">{error}</p>}
        {!declining ? (
          <div className="row form-actions">
            <button className="secondary" onClick={() => setDeclining(true)}>
              I do not agree
            </button>
            <button onClick={accept}>I agree</button>
          </div>
        ) : (
          <div className="consent-decline">
            <p>Without your agreement you cannot use Outlift. Your account and the data created at login will be deleted.</p>
            <div className="row form-actions">
              <button className="secondary" onClick={() => setDeclining(false)}>
                Back
              </button>
              <button className="danger" onClick={declineAndDelete}>
                Delete my account
              </button>
            </div>
          </div>
        )}
      </section>
    </div>
  )
}
