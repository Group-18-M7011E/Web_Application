import { type FormEvent, useCallback, useEffect, useState } from 'react'
import { api, errorText } from '../api'
import type { Workout } from '../types'
import { mondayUtc } from '../weeks'

export default function Dashboard() {
  const [workouts, setWorkouts] = useState<Workout[]>([])
  const [type, setType] = useState('strength')
  const [duration, setDuration] = useState('45')
  const [note, setNote] = useState('')
  const [error, setError] = useState('')

  const load = useCallback(async () => {
    try {
      setWorkouts(await api<Workout[]>(`/api/workouts?week=${mondayUtc()}`))
    } catch (e) {
      setError(errorText(e))
    }
  }, [])

  useEffect(() => {
    void load()
  }, [load])

  async function logWorkout(event: FormEvent) {
    event.preventDefault()
    setError('')
    try {
      await api('/api/workouts', { method: 'POST', body: { type, duration_min: Number(duration), note: note || null } })
      setNote('')
      await load()
    } catch (e) {
      setError(errorText(e))
    }
  }

  async function remove(id: number) {
    try {
      await api(`/api/workouts/${id}`, { method: 'DELETE' })
      await load()
    } catch (e) {
      setError(errorText(e))
    }
  }

  return (
    <section>
      <h2>Log a workout</h2>
      <form onSubmit={logWorkout} className="row">
        <select value={type} onChange={(e) => setType(e.target.value)}>
          <option value="strength">Strength</option>
          <option value="running">Running</option>
          <option value="cycling">Cycling</option>
          <option value="other">Other</option>
        </select>
        <input type="number" min={1} max={600} value={duration} onChange={(e) => setDuration(e.target.value)} />
        <span className="muted">min</span>
        <input placeholder="Note (optional)" maxLength={500} value={note} onChange={(e) => setNote(e.target.value)} />
        <button type="submit">Log</button>
      </form>
      {error && <p className="error">{error}</p>}

      <h2>This week ({workouts.length})</h2>
      {workouts.length === 0 && <p className="muted">No workouts yet this week.</p>}
      <ul className="list">
        {workouts.map((w) => (
          <li key={w.id}>
            <span>
              {new Date(w.performed_at).toLocaleString()} · <strong>{w.type}</strong> · {w.duration_min} min
              {w.note && <span className="muted"> – {w.note}</span>}
            </span>
            <button className="secondary" onClick={() => remove(w.id)}>
              Delete
            </button>
          </li>
        ))}
      </ul>
    </section>
  )
}
