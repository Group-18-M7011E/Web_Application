import { useEffect, useState } from 'react'
import { NavLink, Route, Routes, useLocation } from 'react-router'
import { api, errorText } from './api'
import { displayName, logout } from './auth'
import Avatar from './Avatar'
import ConsentScreen from './ConsentScreen'
import HeroArt from './HeroArt'
import { DumbbellIcon, LogOutIcon, TrophyIcon, UserIcon, UsersIcon } from './icons'
import Logo from './Logo'
import type { Consent } from './types'
import Account from './pages/Account'
import ChallengeDetail from './pages/ChallengeDetail'
import Challenges from './pages/Challenges'
import Dashboard from './pages/Dashboard'
import Friends from './pages/Friends'

const NAV = [
  { to: '/', label: 'Workouts', Icon: DumbbellIcon },
  { to: '/friends', label: 'Friends', Icon: UsersIcon },
  { to: '/challenges', label: 'Challenges', Icon: TrophyIcon },
  { to: '/account', label: 'Account', Icon: UserIcon },
]

function pageTitle(pathname: string): string {
  const item = NAV.find(({ to }) => (to === '/' ? pathname === '/' : pathname.startsWith(to)))
  return item?.label ?? 'Outlift'
}

export default function App() {
  const [ready, setReady] = useState(false)
  const [consented, setConsented] = useState(false)
  const [error, setError] = useState('')
  const { pathname } = useLocation()
  const name = displayName()

  useEffect(() => {
    // After every login: create/update the own profile from the token (the user-service then publishes
    // user.upserted, so the challenge-service learns the display name), then check the privacy consent.
    api('/api/users/me', { method: 'PUT' })
      .then(() => api<Consent>('/api/users/me/consent'))
      .then(
        (consent) => {
          setConsented(consent.up_to_date)
          setReady(true)
        },
        (e) => setError(errorText(e)),
      )
  }, [])

  if (ready && !consented) return <ConsentScreen onAccepted={() => setConsented(true)} />

  return (
    <div className="shell">
      <aside className="sidebar">
        <Logo />
        <nav aria-label="Main">
          {NAV.map(({ to, label, Icon }) => (
            <NavLink key={to} to={to} end={to === '/'}>
              <Icon />
              <span>{label}</span>
            </NavLink>
          ))}
        </nav>
      </aside>

      <div className="content">
        <header className="hero">
          <HeroArt />
          <div className="user-chip">
            <Avatar name={name} />
            <span>{name}</span>
            <button className="icon-button" onClick={() => logout()} aria-label="Log out" title="Log out">
              <LogOutIcon />
            </button>
          </div>
          <p className="eyebrow">Your fitness journey</p>
          <h1>{pageTitle(pathname)}</h1>
          <p className="tagline">
            Stronger than <span>yesterday.</span>
          </p>
        </header>

        <main>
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
      </div>
    </div>
  )
}
