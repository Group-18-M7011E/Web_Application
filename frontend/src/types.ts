export type User = { id: string; username: string; display_name: string; created_at: string }

export type FriendRequest = {
  id: number
  requester: User
  addressee: User
  status: 'pending' | 'accepted'
  created_at: string
}

export type Workout = {
  id: number
  performed_at: string
  type: string
  duration_min: number
  note: string | null
}

export type Challenge = {
  id: number
  name: string
  creator_id: string
  week_start: string
  participants: { user_id: string; display_name: string }[]
}

export type LeaderboardRow = { rank: number; user_id: string; display_name: string; workouts: number }
