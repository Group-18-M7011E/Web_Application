import { useCallback, useEffect, useState } from 'react'
import { useNavigate, useParams } from 'react-router'
import { api, errorText } from '../api'
import { currentUserId, isAdmin } from '../auth'
import Avatar from '../Avatar'
import type { Challenge, LeaderboardRow } from '../types'

const REFRESH_MS = 10_000 // the leaderboard updates itself by polling every 10 seconds

export default function ChallengeDetail() {
  const { id } = useParams()
  const navigate = useNavigate()
  const [challenge, setChallenge] = useState<Challenge | null>(null)
  const [rows, setRows] = useState<LeaderboardRow[]>([])
  const [updatedAt, setUpdatedAt] = useState('')
  const [error, setError] = useState('')

  const loadLeaderboard = useCallback(async () => {
    try {
      setRows(await api<LeaderboardRow[]>(`/api/challenges/${id}/leaderboard`))
      setUpdatedAt(new Date().toLocaleTimeString())
    } catch (e) {
      setError(errorText(e))
    }
  }, [id])

  useEffect(() => {
    api<Challenge>(`/api/challenges/${id}`).then(setChallenge, (e) => setError(errorText(e)))
    void loadLeaderboard()
    const timer = setInterval(() => void loadLeaderboard(), REFRESH_MS)
    return () => clearInterval(timer) // stop polling when the page is left
  }, [id, loadLeaderboard])

  async function remove() {
    try {
      await api(`/api/challenges/${id}`, { method: 'DELETE' })
      navigate('/challenges')
    } catch (e) {
      setError(errorText(e))
    }
  }

  if (error) return <p className="error">{error}</p>
  if (!challenge) return <p className="muted">Loading…</p>

  return (
    <section>
      <h2>{challenge.name}</h2>
      <p className="muted">Week of {challenge.week_start} (Monday–Sunday, UTC)</p>
      <table>
        <thead>
          <tr>
            <th>#</th>
            <th>Name</th>
            <th>Workouts</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((row) => (
            <tr key={row.user_id} className={row.user_id === currentUserId() ? 'me' : undefined}>
              <td>
                <span className={row.rank === 1 ? 'rank first' : 'rank'}>{row.rank}</span>
              </td>
              <td>
                <span className="person">
                  <Avatar name={row.display_name} />
                  {row.display_name}
                </span>
              </td>
              <td>{row.workouts}</td>
            </tr>
          ))}
        </tbody>
      </table>
      {challenge.invited.length > 0 && (
        <p className="muted">Waiting for: {challenge.invited.map((person) => person.display_name).join(', ')}</p>
      )}
      <p className="muted">Updated {updatedAt} · refreshes every {REFRESH_MS / 1000} s</p>
      {(challenge.creator_id === currentUserId() || isAdmin()) && (
        <button className="secondary" onClick={remove}>
          Delete challenge
        </button>
      )}
    </section>
  )
}
