# Privacy and GDPR

Outlift processes personal data of its users (account data, friendships and training data). This document
lists what is stored where, who can see it, how users exercise their GDPR rights, and what is still missing.
It describes our student project; it is not legal advice.

## Data inventory

| Where | Personal data | Why |
| --- | --- | --- |
| Keycloak (database `keycloak`) | Username, e-mail address, first and last name (Keycloak's registration form), password hash, login sessions | Accounts and login |
| user-service (database `users`) | Keycloak user id, username, display name (the `name` claim, otherwise the username), registration time; friend requests and friendships with time | Profiles, finding friends, friendships |
| challenge-service (database `challenges`) | Copy of user id and display name; copy of accepted friendships; workouts (time, type, duration, optional note); strength exercises (exercise, weight, sets, reps); challenges (name, week, creator) and participations | Workout log, friend challenges, personal weekly challenge |
| RabbitMQ | Events with user ids and display names, until the worker has processed them (normally milliseconds) | Keeping the challenge-service copies up to date |
| Container logs on the VM | gunicorn access logs: request method, path with query string (for example a search term), status, client address, user agent; no request bodies, no tokens | Debugging and operations |

**Not stored:** no birth date, body weight, height, location, photos or payment data. The services do not
store e-mail addresses; only Keycloak does. The personal challenge is calculated on request and not stored.

## Who can see what

| Who | Can see |
| --- | --- |
| The user | All of their own data |
| Any logged-in user | Username, display name and registration date of other users, via the username search (min. 2 characters, max. 20 results) |
| Participants of a shared friend challenge | The user's display name and the **number** of workouts in that challenge week; not the times, types, notes or exercises |
| Friends | The user's username, display name and registration date in the friends list |
| Admins (role `admin`) | The list of all users (username, display name, registration date); any challenge and its leaderboard; can delete accounts |
| The team as operators (cluster access) | Everything in the databases |

Workout details, notes, exercise weights and the personal challenge are visible only to the user themselves.

## Purpose and legal basis

The data is used only to provide the app to the user: log training, connect with friends, run challenges.
There is no advertising, profiling for third parties or sale of data. The intended legal basis is the
performance of the service the user signs up for (GDPR Art. 6(1)(b)); data the user enters voluntarily
(notes, exercises) is optional.

**Health data.** Training logs can allow conclusions about a person's health (GDPR Art. 9). We keep them
private to the user and show others only workout counts in challenges they share. A real launch would need
an assessment of whether explicit consent is required.

## Data minimisation

- The challenge-service keeps only the two fields it needs from the user-service (display name, friendships),
  not the whole profile.
- The username search returns at most 20 matches and needs at least 2 characters, so users cannot simply
  list everyone.
- Notes and exercises are optional.

## Rights of the user

| Right | How Outlift supports it |
| --- | --- |
| **Access** (Art. 15) and **portability** (Art. 20) | "Download my data" on the Account page saves `GET /api/users/me/export` as a JSON file: profile and friendships. Workouts with exercises are available as JSON from `GET /api/workouts` (all own workouts) and challenges from `GET /api/challenges`. **Gap:** the download file does not yet include the challenge-service data, see below. |
| **Rectification** (Art. 16) | Username and display name come from the Keycloak account; the user-service copies them again after every login (`PUT /api/users/me`), and the event updates the challenge-service copy. Wrong workouts can be deleted and logged again. |
| **Erasure** (Art. 17) | "Delete my account" (two-step confirmation) calls `DELETE /api/users/me`: the profile and friendships are deleted in the user-service database, the account is deleted in Keycloak, and the `user.deleted` event makes the worker delete all workouts, exercises, participations, created challenges, friendship copies and the profile copy in the challenge-service database. Each step can be repeated safely. |
| **Withdrawal / objection** | Deleting the account stops all processing. Friendships can be removed and workouts deleted at any time. |

Note on erasure: challenges created by a deleted user are deleted with all their participants, so the other
participants lose that challenge too (see [ethics.md](ethics.md)).

## Retention

Data is kept until the user deletes it or deletes the account. There is no automatic deletion of inactive
accounts. There are **no database backups** ([database.md](database.md#storage-and-backups)), so deleted data
does not live on in a backup. The test accounts used for the load test are removed with
`python create_users.py --count 50 --delete` ([loadtest/README.md](../loadtest/README.md)).

## Processing location and third parties

- All services and databases run on one virtual machine provided by Luleå University of Technology.
- Let's Encrypt only learns the domain name when it issues the certificate.
- The Swagger UI pages of the APIs load their JavaScript from the jsDelivr CDN, so visitors of those
  documentation pages send their IP address to jsDelivr. The app itself loads nothing from third parties
  (enforced by the Content-Security-Policy).
- Container images on GitHub Container Registry contain code only, no personal data.

## Security of processing

HTTPS for all external traffic, token checks in every service, ownership checks, validated input,
parameterised SQL, secrets outside Git, non-root containers and AppArmor; details and known weaknesses in
[security.md](security.md).

## Open points

| Missing | What to do |
| --- | --- |
| The data download does not include workouts, exercises and challenges | Let the Account page also fetch `GET /api/workouts` and `GET /api/challenges` and put everything into the one JSON file, or add an export endpoint to the challenge-service |
| No privacy notice at registration | Show a short privacy notice and link it from the Keycloak registration page (Keycloak's "Terms and Conditions" required action) |
| Being added to a challenge needs no confirmation | Invitations that the friend accepts, and a way to leave a challenge |
| Operator access is not logged | Audit log for admin actions and database access |
