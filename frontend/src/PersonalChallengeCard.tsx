import { formatVolume } from './exercises'
import { CheckCircleIcon } from './icons'
import type { PersonalChallenge } from './types'

export default function PersonalChallengeCard({ challenge }: { challenge: PersonalChallenge | null }) {
  if (!challenge) return null
  const full = challenge.reached === challenge.total
  return (
    <section className="card">
      <div className="card-head">
        <div>
          <h2 className="card-title">Your weekly challenge</h2>
          <p className="muted">Goal: 80 % of your best session per exercise last week. One session has to reach it.</p>
        </div>
        <span className={full ? 'badge full' : 'badge'}>
          <CheckCircleIcon />
          {challenge.reached} of {challenge.total} reached
        </span>
      </div>
      <ul className="goal-list">
        {challenge.goals.map((goal) => {
          const percent = Math.min(100, Math.round((goal.this_week_best / goal.target) * 100))
          return (
            <li key={goal.exercise} className={goal.done ? 'goal done' : 'goal'}>
              <CheckCircleIcon className="goal-check" />
              <span className="goal-name">{goal.label}</span>
              <div className="bar" role="progressbar" aria-label={goal.label} aria-valuenow={percent} aria-valuemin={0} aria-valuemax={100}>
                <div className="fill" style={{ width: `${percent}%` }} />
              </div>
              <span className="goal-value">
                <strong>{formatVolume(goal.this_week_best)}</strong> / {formatVolume(goal.target)} {goal.unit}
                {goal.last_week_best === null && <span className="muted"> (starter goal)</span>}
              </span>
            </li>
          )
        })}
      </ul>
    </section>
  )
}
