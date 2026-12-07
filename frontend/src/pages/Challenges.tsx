import { type FormEvent, useCallback, useEffect, useState } from 'react'
import { Link } from 'react-router'
import { api, errorText } from '../api'
import type { Challenge, User } from '../types'
import { mondayUtc } from '../weeks'

export default function Challenges() {
  const [challenges, setChallenges] = useState<Challenge[]>([])
  const [friends, setFriends] = useState<User[]>([])
  const [name, setName] = useState('')
  const [week, setWeek] = useState(mondayUtc())
  const [invited, setInvited] = useState<string[]>([])
  const [error, setError] = useState('')

  const load = useCallback(async () => {
    try {
      setChallenges(await api<Challenge[]>('/api/challenges'))
      setFriends(await api<User[]>('/api/users/me/friends'))
    } catch (e) {
      setError(errorText(e))
    }
  }, [])

  useEffect(() => {
    void load()
  }, [load])

  function toggle(id: string) {
    setInvited((current) => (current.includes(id) ? current.filter((x) => x !== id) : [...current, id]))
  }

  async function create(event: FormEvent) {
    event.preventDefault()
    setError('')
    try {
      await api('/api/challenges', { method: 'POST', body: { name, week_start: week, participant_ids: invited } })
      setName('')
      setInvited([])
      await load()
    } catch (e) {
      setError(errorText(e))
    }
  }

  return (
    <section>
      <h2>New weekly challenge</h2>
      <p className="muted">Whoever logs the most workouts in that week (Monday–Sunday, UTC) wins.</p>
      <form onSubmit={create} className="panel">
        <div className="row">
          <input placeholder="Name" maxLength={100} value={name} onChange={(e) => setName(e.target.value)} required />
          <select value={week} onChange={(e) => setWeek(e.target.value)}>
            <option value={mondayUtc()}>This week ({mondayUtc()})</option>
            <option value={mondayUtc(1)}>Next week ({mondayUtc(1)})</option>
          </select>
        </div>
        {friends.length === 0 && <p className="muted">Add friends first to invite them.</p>}
        {friends.map((f) => (
          <label key={f.id} className="check">
            <input type="checkbox" checked={invited.includes(f.id)} onChange={() => toggle(f.id)} /> {f.display_name}
          </label>
        ))}
        <div className="form-actions">
          <button type="submit">Create challenge</button>
        </div>
      </form>
      {error && <p className="error">{error}</p>}

      <h2>Your challenges</h2>
      {challenges.length === 0 && <p className="muted">No challenges yet.</p>}
      <ul className="list">
        {challenges.map((c) => (
          <li key={c.id}>
            <Link to={`/challenges/${c.id}`}>{c.name}</Link>
            <span className="muted">
              week of {c.week_start} · {c.participants.length} participants
            </span>
          </li>
        ))}
      </ul>
    </section>
  )
}
