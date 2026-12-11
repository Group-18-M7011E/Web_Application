# Ethical considerations

Outlift combines training data with social comparison. Both can help people stay active, and both can
hurt. This document lists the risks we see, what the current design does about them, and what it does not.

## Social comparison and pressure

**Risk.** Leaderboards can turn exercise into a contest that makes people feel inadequate, or push them to
train when they should rest.

**What the design does**

- Leaderboards exist only inside challenges between accepted friends. There is no public ranking and no
  global "top users" list.
- The friend leaderboard counts **workouts**, not kilograms. A beginner and an experienced lifter compete on
  showing up, not on strength, and any workout type counts (running, cycling, other).
- Others see only the number of workouts, never weights, notes or times.
- The app sends no notifications, has no streaks that "break" and no penalties for missing a week.

**What it does not do.** Counting workouts can still reward training every day over sensible rest days. A
weekly cap on counted workouts, or counting active days instead of sessions, would reduce that incentive.

## Personal goals and injury risk

**Risk.** Automatically raised goals can push users to lift more than is safe.

**What the design does**

- The personal weekly goal is **80 % of the user's own best session last week**, so it asks the user to
  roughly keep their level, not to beat it. The target does not grow by itself from week to week.
- A goal is reached with one good session; volume from several sessions is not added up, so the goal does
  not reward many extra sessions.
- The app gives no training advice and does not suggest weights.

**What it does not do**

- The starter goals for users without data (for example 960 kg volume for squats, such as 40 kg × 3 × 8) are
  fixed. They can be too heavy for a beginner or after an injury, and all six exercises always get a goal, even
  for someone who cannot or should not do one of them. Letting users choose their exercises and set their own
  starting values would fix this.
- Volume (weight × sets × reps) is a simple measure; it can be reached with many easy reps or few heavy ones
  and says nothing about technique or recovery.

## Consent within the social features

**Risk.** Users may share more than they intended.

- Friendships need the other person's acceptance.
- Challenges do too: the creator can only invite friends, and an invited friend takes part, with their workout
  count visible to the others, only after accepting. Declining needs no reason and is not shown to anyone except
  that the name disappears from the list of friends who have not answered.
- Before using the app at all, users agree to a plain-language privacy notice, and can delete their account
  instead (see [privacy-gdpr.md](privacy-gdpr.md#consent)).
- Once accepted, a challenge cannot be left yet; a "leave challenge" action would make participation fully
  voluntary.
- When a user deletes their account, the challenges they created are deleted for all participants. This
  protects the deleted user's data but removes the others' shared history; transferring the challenge to
  another participant would be fairer.

## Privacy and misuse

- Training logs can reveal routines and health-related information. They stay private to the user; friends
  in a challenge see only counts, not when someone trains, which also avoids revealing when someone is
  at the gym (details in [privacy-gdpr.md](privacy-gdpr.md)).
- Any logged-in user can search usernames. Display names may be real names (Keycloak's first and last name),
  so a person can be found by name. Encouraging pseudonyms as display names would reduce this.
- Admins can see all accounts and any challenge and can delete accounts. This power is meant for moderation
  only; there is no audit log yet, so misuse would not be traceable.

## Fairness and accessibility

- Pull-ups are measured in repetitions instead of kilograms, so body-weight exercises count fully.
- The friend challenge treats all workout types equally, so people who do not lift weights can take part.
- Progress is shown with numbers and a check mark, not only with colour; progress bars carry text labels for
  screen readers; keyboard focus is visible; animations are switched off when the operating system asks for
  reduced motion.

## Responsibility of the team

We collect only what the features need, keep training details private, and let users delete everything
with one action. The open points above are known and documented rather than hidden, so that a future
version can address them before real users rely on the app.
