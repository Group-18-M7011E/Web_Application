import type { PersonalChallenge } from './types'
import { formatVolume } from './exercises'

export default function PersonalChallengeCard({ challenge }: { challenge: PersonalChallenge | null }) {
  if (!challenge) return null
  return (
    <div className="card">
      <div className="card-head">
        <h2>Your weekly challenge</h2>
        <strong>
          {challenge.reached} of {challenge.total} reached
        </strong>
      </div>
      <p className="muted">Goal: 80 % of your best session per exercise last week. One session has to reach it.</p>
      {challenge.goals.map((goal) => {
        const percent = Math.min(100, Math.round((goal.this_week_best / goal.target) * 100))
        return (
          <div key={goal.exercise} className="goal">
            <div className="goal-text">
              <span>
                {goal.done ? '✓ ' : ''}
                {goal.label}
              </span>
              <span className="muted">
                {formatVolume(goal.this_week_best)} / {formatVolume(goal.target)} {goal.unit}
                {goal.last_week_best === null && ' (starter goal)'}
              </span>
            </div>
            <div className="bar" role="progressbar" aria-valuenow={percent} aria-valuemin={0} aria-valuemax={100}>
              <div className={goal.done ? 'fill done' : 'fill'} style={{ width: `${percent}%` }} />
            </div>
          </div>
        )
      })}
    </div>
  )
}
