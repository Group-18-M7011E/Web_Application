export type User = { id: string; username: string; display_name: string; created_at: string }

export type FriendRequest = {
  id: number
  requester: User
  addressee: User
  status: 'pending' | 'accepted'
  created_at: string
}

export type ExerciseName = 'squat' | 'bench_press' | 'deadlift' | 'overhead_press' | 'barbell_row' | 'pull_up'

export type ExerciseEntry = { exercise: ExerciseName; weight_kg: number; sets: number; reps: number }

export type Workout = {
  id: number
  performed_at: string
  type: string
  duration_min: number
  note: string | null
  exercises: ExerciseEntry[]
}

export type PersonalGoal = {
  exercise: ExerciseName
  label: string
  unit: 'kg' | 'reps'
  last_week_best: number | null
  target: number
  this_week_best: number
  done: boolean
}

export type PersonalChallenge = { week_start: string; goals: PersonalGoal[]; reached: number; total: number }

export type Person = { user_id: string; display_name: string }

export type Challenge = {
  id: number
  name: string
  creator_id: string
  week_start: string
  participants: Person[]
  invited: Person[] // invited friends who have not accepted yet
}

export type Invitation = {
  challenge_id: number
  name: string
  week_start: string
  creator_id: string
  creator_name: string
  invited_at: string
}

export type Consent = {
  required_version: string
  accepted_version: string | null
  accepted_at: string | null
  up_to_date: boolean
}

export type LeaderboardRow = { rank: number; user_id: string; display_name: string; workouts: number }
