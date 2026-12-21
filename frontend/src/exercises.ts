import type { ExerciseName } from './types'

// Same order and keys as app/exercises.py in the challenge-service.
export const EXERCISE_LABELS: Record<ExerciseName, string> = {
  squat: 'Squat',
  bench_press: 'Bench press',
  deadlift: 'Deadlift',
  overhead_press: 'Overhead press',
  barbell_row: 'Barbell row',
  pull_up: 'Pull-up',
}

export const MAX_EXERCISES = 10

export function formatVolume(value: number): string {
  return value.toLocaleString(undefined, { maximumFractionDigits: 1 })
}
