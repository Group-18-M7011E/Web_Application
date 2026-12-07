# Personal weekly challenge with strength exercises (2026-12-07)

Status: approved by Tobias · second challenge type, announced in the mid-term report

## Design

**Intent.** Besides the friend challenge (most workouts in a week), every user gets a personal weekly
challenge that adapts to their own performance of the previous week. For that, workouts can now record
basic strength exercises with weight, sets and reps.

**Decisions (Tobias):**
- An exercise entry is recorded per exercise: weight (kg) × sets × reps. Exercises: squat, bench press,
  deadlift, overhead press, barbell row, pull-up.
- Goal per exercise = 80 % of the best single-session volume of the previous week; minutes get no goal.
- All six exercises always have a goal; without data from last week an entry target applies.

**Calls made while designing (approved with the design):**
- Session volume = weight × sets × reps; pull-ups count reps only (sets × reps), because body-weight pull-ups are logged with 0 kg.
- Target = ⌈0.8 × last week's best session volume⌉; reached when one session this week reaches it (sessions are not added up).
- Entry targets: squat 960 kg, deadlift 960 kg, bench press 720 kg, barbell row 720 kg, overhead press 480 kg, pull-up 15 reps.
- Input limits: 0–500 kg, 1–20 sets, 1–100 reps, at most 10 exercises per workout.
- Weeks are the existing UTC weeks (Monday 00:00 – next Monday 00:00).

**Approaches considered.**
- **A (chosen):** exercises as a child table of workouts in the challenge-service; the personal challenge is computed on every request from last week's and this week's workouts. No new table for challenges, no scheduled job, no new events; deleting a workout keeps the goal consistent automatically.
- B: freeze each week's targets on Monday in a table (history, fixed targets) – needs a scheduled job and more code.
- C: a separate progress microservice – too much for this feature.

## Plan

**Files:** challenge-service `app/models.py` (WorkoutExercise), `app/exercises.py` (catalogue, volume, personal challenge),
`app/schemas.py`, `app/routes/workouts.py`, `app/routes/challenges.py`, `app/events.py` (delete exercises on `user.deleted`);
tests `tests/test_exercises.py`, `tests/test_personal_challenge.py`; frontend `src/types.ts`, `src/pages/Dashboard.tsx`, `src/App.css`.

**Interfaces:**
- `WorkoutExercise(id, workout_id FK workouts.id ON DELETE CASCADE, exercise str(20), weight_kg float, sets int, reps int)`; `Workout.exercises` relationship, cascade delete-orphan.
- `exercises.EXERCISES: dict[str, Exercise]` with `Exercise(label: str, unit: "kg" | "reps", entry_target: int)`.
- `exercises.session_volume(exercise: str, weight_kg: float, sets: int, reps: int) -> float`.
- `exercises.personal_challenge(user_id: UUID, today: date) -> dict` → `{week_start, goals: [{exercise, label, unit, last_week_best, target, this_week_best, done}], reached, total}`.
- `POST /api/workouts` accepts `exercises: [{exercise, weight_kg, sets, reps}]` (optional); `GET /api/workouts` returns them.
- `GET /api/challenges/personal` → the dict above (auth required).

**Task 1 – backend (TDD):** tests first, then model, catalogue, endpoints.
- `test_exercises.py`: log a workout with exercises → 201 and returned; unknown exercise, 501 kg, 0 sets, 101 reps, 11 exercises → 422; deleting a workout deletes its exercises; `user.deleted` removes them.
- `test_personal_challenge.py`: no data → 6 goals with entry targets, `reached` 0; last week 80×3×8 and 85×3×5 bench → target 1536; 82.5×3×8 → 1584 (no float rounding error); pull-ups 0 kg 4×6 → target 20 reps; one session this week reaching the target → done; two sessions below the target do not add up; other users' and two-weeks-old workouts are ignored; 401 without token.

**Task 2 – frontend:** "Add exercise" rows in the workout form, exercises shown in the workout list, card "Your weekly challenge" with one progress bar per exercise and "x of 6 reached". Check: `npm run build`, manual test.

**Review focus:** a float target like 1584.0000000000002 must not become 1585; a workout without exercises must keep working; deleting an account must not leave orphan exercise rows (SQLite tests have no FK cascade, so delete explicitly).
