import { type FormEvent, useCallback, useEffect, useState } from 'react'
import { api, errorText } from '../api'
import PersonalChallengeCard from '../PersonalChallengeCard'
import { EXERCISE_LABELS, MAX_EXERCISES } from '../exercises'
import type { ExerciseEntry, ExerciseName, PersonalChallenge, Workout } from '../types'
import { mondayUtc } from '../weeks'

// Form rows keep strings so the inputs can be empty while typing.
type ExerciseRow = { exercise: ExerciseName; weight: string; sets: string; reps: string }

const emptyRow = (): ExerciseRow => ({ exercise: 'squat', weight: '0', sets: '3', reps: '8' })

export default function Dashboard() {
  const [workouts, setWorkouts] = useState<Workout[]>([])
  const [personal, setPersonal] = useState<PersonalChallenge | null>(null)
  const [type, setType] = useState('strength')
  const [duration, setDuration] = useState('45')
  const [note, setNote] = useState('')
  const [rows, setRows] = useState<ExerciseRow[]>([])
  const [error, setError] = useState('')

  const load = useCallback(async () => {
    try {
      const [list, challenge] = await Promise.all([
        api<Workout[]>(`/api/workouts?week=${mondayUtc()}`),
        api<PersonalChallenge>('/api/challenges/personal'),
      ])
      setWorkouts(list)
      setPersonal(challenge)
    } catch (e) {
      setError(errorText(e))
    }
  }, [])

  useEffect(() => {
    void load()
  }, [load])

  function updateRow(index: number, change: Partial<ExerciseRow>) {
    setRows((current) => current.map((row, i) => (i === index ? { ...row, ...change } : row)))
  }

  async function logWorkout(event: FormEvent) {
    event.preventDefault()
    setError('')
    const exercises: ExerciseEntry[] = rows.map((row) => ({
      exercise: row.exercise,
      weight_kg: Number(row.weight),
      sets: Number(row.sets),
      reps: Number(row.reps),
    }))
    try {
      await api('/api/workouts', {
        method: 'POST',
        body: { type, duration_min: Number(duration), note: note || null, exercises },
      })
      setNote('')
      setRows([])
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
      <PersonalChallengeCard challenge={personal} />

      <h2>Log a workout</h2>
      <form onSubmit={logWorkout}>
        <div className="row">
          <select value={type} onChange={(e) => setType(e.target.value)}>
            <option value="strength">Strength</option>
            <option value="running">Running</option>
            <option value="cycling">Cycling</option>
            <option value="other">Other</option>
          </select>
          <input type="number" min={1} max={600} value={duration} onChange={(e) => setDuration(e.target.value)} />
          <span className="muted">min</span>
          <input placeholder="Note (optional)" maxLength={500} value={note} onChange={(e) => setNote(e.target.value)} />
        </div>

        {rows.map((row, index) => (
          <div className="row" key={index}>
            <select
              aria-label="Exercise"
              value={row.exercise}
              onChange={(e) => updateRow(index, { exercise: e.target.value as ExerciseName })}
            >
              {Object.entries(EXERCISE_LABELS).map(([key, label]) => (
                <option key={key} value={key}>
                  {label}
                </option>
              ))}
            </select>
            <input
              aria-label="Weight in kg"
              type="number"
              min={0}
              max={500}
              step={0.5}
              value={row.weight}
              onChange={(e) => updateRow(index, { weight: e.target.value })}
            />
            <span className="muted">kg ×</span>
            <input
              aria-label="Sets"
              type="number"
              min={1}
              max={20}
              value={row.sets}
              onChange={(e) => updateRow(index, { sets: e.target.value })}
            />
            <span className="muted">sets ×</span>
            <input
              aria-label="Reps"
              type="number"
              min={1}
              max={100}
              value={row.reps}
              onChange={(e) => updateRow(index, { reps: e.target.value })}
            />
            <span className="muted">reps</span>
            <button type="button" className="link" onClick={() => setRows(rows.filter((_, i) => i !== index))}>
              Remove
            </button>
          </div>
        ))}

        <div className="row">
          <button
            type="button"
            className="secondary"
            disabled={rows.length >= MAX_EXERCISES}
            onClick={() => setRows([...rows, emptyRow()])}
          >
            + Add exercise
          </button>
          <button type="submit">Log</button>
        </div>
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
              {w.exercises.length > 0 && (
                <span className="exercises">
                  {w.exercises
                    .map((e) => `${EXERCISE_LABELS[e.exercise]} ${e.weight_kg} kg × ${e.sets} × ${e.reps}`)
                    .join(' · ')}
                </span>
              )}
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
