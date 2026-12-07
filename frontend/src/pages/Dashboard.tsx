import { type FormEvent, useCallback, useEffect, useState } from 'react'
import { api, errorText } from '../api'
import PersonalChallengeCard from '../PersonalChallengeCard'
import { EXERCISE_LABELS, MAX_EXERCISES } from '../exercises'
import { BarChartIcon, ClockIcon, PlusIcon } from '../icons'
import type { ExerciseEntry, ExerciseName, PersonalChallenge, Workout } from '../types'
import { mondayUtc } from '../weeks'

// Form rows keep strings so the inputs can be empty while typing.
type ExerciseRow = { exercise: ExerciseName; weight: string; sets: string; reps: string }

const emptyRow = (): ExerciseRow => ({ exercise: 'squat', weight: '0', sets: '3', reps: '8' })

function when(iso: string): string {
  return new Date(iso).toLocaleString([], { weekday: 'short', day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' })
}

export default function Dashboard() {
  const [workouts, setWorkouts] = useState<Workout[]>([])
  const [personal, setPersonal] = useState<PersonalChallenge | null>(null)
  const [type, setType] = useState('strength')
  const [duration, setDuration] = useState('45')
  const [note, setNote] = useState('')
  const [rows, setRows] = useState<ExerciseRow[]>([])
  const [error, setError] = useState('')

  const load = useCallback(async () => {
    const [list, challenge] = await Promise.allSettled([
      api<Workout[]>(`/api/workouts?week=${mondayUtc()}`),
      api<PersonalChallenge>('/api/challenges/personal'),
    ])
    const problems: string[] = []
    if (list.status === 'fulfilled') setWorkouts(list.value)
    else problems.push(`Could not load your workouts (${errorText(list.reason)}).`)
    if (challenge.status === 'fulfilled') setPersonal(challenge.value)
    else problems.push(`Could not load your weekly challenge (${errorText(challenge.reason)}).`)
    setError(problems.join(' '))
  }, [])

  useEffect(() => {
    void load()
  }, [load])

  function updateRow(index: number, change: Partial<ExerciseRow>) {
    setRows((current) => current.map((row, i) => (i === index ? { ...row, ...change } : row)))
  }

  function changeType(value: string) {
    setType(value)
    if (value !== 'strength') setRows([])
  }

  async function logWorkout(event: FormEvent) {
    event.preventDefault()
    setError('')
    // Only strength workouts carry exercises; the API rejects them on other types.
    const exercises: ExerciseEntry[] = (type === 'strength' ? rows : []).map((row) => ({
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
    <>
      {error && <p className="error">{error}</p>}

      <PersonalChallengeCard challenge={personal} />

      <section className="card">
        <h2 className="card-title">
          <BarChartIcon />
          Log a workout
        </h2>
        <form onSubmit={logWorkout}>
          <div className="row">
            <select aria-label="Workout type" value={type} onChange={(e) => changeType(e.target.value)}>
              <option value="strength">Strength</option>
              <option value="running">Running</option>
              <option value="cycling">Cycling</option>
              <option value="other">Other</option>
            </select>
            <input
              aria-label="Duration in minutes"
              type="number"
              min={1}
              max={600}
              value={duration}
              onChange={(e) => setDuration(e.target.value)}
            />
            <span className="muted">min</span>
            <input placeholder="Note (optional)" maxLength={500} value={note} onChange={(e) => setNote(e.target.value)} />
          </div>

          {type === 'strength' &&
            rows.map((row, index) => (
              <div className="row exercise-row" key={index}>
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

          <div className="row form-actions">
            {type === 'strength' && (
              <button
                type="button"
                className="secondary"
                disabled={rows.length >= MAX_EXERCISES}
                onClick={() => setRows([...rows, emptyRow()])}
              >
                <PlusIcon />
                Add exercise
              </button>
            )}
            <button type="submit">Log workout</button>
          </div>
        </form>
      </section>

      <section className="card">
        <h2 className="card-title">
          <ClockIcon />
          This week ({workouts.length})
        </h2>
        {workouts.length === 0 && <p className="muted">Nothing logged this week yet. Your first workout goes in the form above.</p>}
        <ul className="timeline">
          {workouts.map((w) => (
            <li key={w.id} className={`type-${w.type}`}>
              <div>
                <p className="timeline-line">
                  <span className="muted">{when(w.performed_at)}</span>
                  <span className="tag">{w.type}</span>
                  <strong>{w.duration_min} min</strong>
                </p>
                {w.note && <p className="timeline-note">{w.note}</p>}
                {w.exercises.length > 0 && (
                  <p className="timeline-exercises">
                    {w.exercises.map((e) => `${EXERCISE_LABELS[e.exercise]} ${e.weight_kg} kg × ${e.sets} × ${e.reps}`).join(', ')}
                  </p>
                )}
              </div>
              <button className="secondary small" onClick={() => remove(w.id)}>
                Delete
              </button>
            </li>
          ))}
        </ul>
      </section>
    </>
  )
}
