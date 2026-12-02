import { useEffect, useState } from 'react'
import { NavLink, Route, Routes } from 'react-router'
import { api, errorText } from './api'
import { displayName, logout } from './auth'
import Account from './pages/Account'
import ChallengeDetail from './pages/ChallengeDetail'
import Challenges from './pages/Challenges'
import Dashboard from './pages/Dashboard'
import Friends from './pages/Friends'

export default function App() {
  const [ready, setReady] = useState(false)
  const [error, setError] = useState('')

  useEffect(() => {
    // After every login: create/update the own profile from the token. The user-service then
    // publishes user.upserted, so the challenge-service learns the display name.
    api('/api/users/me', { method: 'PUT' }).then(
      () => setReady(true),
      (e) => setError(errorText(e)),
    )
  }, [])

  return (
    <main>
      <header>
        <h1>Outlift</h1>
        <span className="muted">
          {displayName()} ·{' '}
          <button className="link" onClick={() => logout()}>
            Log out
          </button>
        </span>
      </header>
      <nav>
        <NavLink to="/" end>
          Workouts
        </NavLink>
        <NavLink to="/friends">Friends</NavLink>
        <NavLink to="/challenges">Challenges</NavLink>
        <NavLink to="/account">Account</NavLink>
      </nav>
      {error && <p className="error">Could not load your profile: {error}</p>}
      {ready && (
        <Routes>
          <Route path="/" element={<Dashboard />} />
          <Route path="/friends" element={<Friends />} />
          <Route path="/challenges" element={<Challenges />} />
          <Route path="/challenges/:id" element={<ChallengeDetail />} />
          <Route path="/account" element={<Account />} />
        </Routes>
      )}
    </main>
  )
}
