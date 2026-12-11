# Privacy and GDPR

Outlift processes personal data of its users (account data, friendships and training data). This document
lists what is stored where, who can see it, how users exercise their GDPR rights, and what is still missing.
It describes our student project; it is not legal advice.

## Data inventory

| Where | Personal data | Why |
| --- | --- | --- |
| Keycloak (database `keycloak`) | Username, e-mail address, first and last name (Keycloak's registration form), password hash, login sessions | Accounts and login |
| user-service (database `users`) | Keycloak user id, username, display name (the `name` claim, otherwise the username), registration time; friend requests and friendships with time; version and time of the privacy consent | Profiles, finding friends, friendships, proof of consent |
| challenge-service (database `challenges`) | Copy of user id and display name; copy of accepted friendships; workouts (time, type, duration, optional note); strength exercises (exercise, weight, sets, reps); challenges (name, week, creator), participations and open invitations | Workout log, friend challenges, personal weekly challenge |
| RabbitMQ | Events with user ids and display names, until the worker has processed them (normally milliseconds) | Keeping the challenge-service copies up to date |
| Container logs on the VM | gunicorn access logs: request method, path with query string (for example a search term), status, client address, user agent; no request bodies, no tokens | Debugging and operations |

**Not stored:** no birth date, body weight, height, location, photos or payment data. The services do not
store e-mail addresses; only Keycloak does. The personal challenge is calculated on request and not stored.

## Who can see what

| Who | Can see |
| --- | --- |
| The user | All of their own data |
| Any logged-in user | Username, display name and registration date of other users, via the username search (min. 2 characters, max. 20 results) |
| Participants of a friend challenge the user accepted | The user's display name and the **number** of workouts in that challenge week; not the times, types, notes or exercises |
| Participants of a challenge the user is invited to | Only the user's display name in the list of friends who have not accepted yet |
| Friends | The user's username, display name and registration date in the friends list |
| Admins (role `admin`) | The list of all users (username, display name, registration date); any challenge and its leaderboard; can delete accounts |
| The team as operators (cluster access) | Everything in the databases |

Workout details, notes, exercise weights and the personal challenge are visible only to the user themselves.

## Consent

Users agree to a short privacy notice before they use Outlift
([ConsentScreen.tsx](../frontend/src/ConsentScreen.tsx), text in [privacy.tsx](../frontend/src/privacy.tsx)):

1. After every login the SPA asks `GET /api/users/me/consent`. Until the current version of the notice is
   accepted it shows only the notice, no other page.
2. The notice says in plain words what is stored, who sees what, where the data is kept, for how long, and that
   the user can download and delete everything on the Account page.
3. **I agree** calls `POST /api/users/me/consent`; the user-service stores the notice version and the time in
   `privacy_consents`. **I do not agree** explains that Outlift cannot be used without it and offers to delete
   the account right away (the same deletion as on the Account page).
4. When the notice changes, its version is raised in the frontend and in the user-service
   ([privacy.py](../services/user-service/app/privacy.py)); everybody is asked again at their next login.
5. The Account page shows the notice again with the date the user agreed, and the consent is part of the data
   export.

Two details are deliberate: the profile (Keycloak id, username, display name) is created at login before the
notice is answered, because the consent has to be stored for a user; if the user declines, that profile is
deleted again. And the check is made in the frontend: the API does not reject requests from a user who has
not agreed yet, so a client that bypasses the SPA could still use it.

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
- Nobody is put into a challenge without agreeing: invited friends take part, and appear on the leaderboard,
  only after they accept the invitation.

## Rights of the user

| Right | How Outlift supports it |
| --- | --- |
| **Access** (Art. 15) and **portability** (Art. 20) | "Download my data" on the Account page saves one JSON file with everything both services store about the user: from the user-service the profile, friendships and consent (`GET /api/users/me/export`), from the challenge-service all workouts with their exercises (`GET /api/workouts`), the challenges the user takes part in and the open invitations ([Account.tsx](../frontend/src/pages/Account.tsx)). |
| **Rectification** (Art. 16) | Username and display name come from the Keycloak account; the user-service copies them again after every login (`PUT /api/users/me`), and the event updates the challenge-service copy. Wrong workouts can be deleted and logged again. |
| **Erasure** (Art. 17) | "Delete my account" (two-step confirmation) calls `DELETE /api/users/me`: the profile, friendships and consent are deleted in the user-service database, the account is deleted in Keycloak, and the `user.deleted` event makes the worker delete all workouts, exercises, participations, invitations, created challenges, friendship copies and the profile copy in the challenge-service database. Each step can be repeated safely. |
| **Withdrawal / objection** | Deleting the account stops all processing. Friendships can be removed, workouts deleted and challenge invitations declined at any time. |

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
| The API does not check the consent itself | Let the services reject requests (except consent, export and deletion) from users without a current consent |
| A challenge cannot be left after accepting | A "leave challenge" action for participants other than the creator |
| Operator access is not logged | Audit log for admin actions and database access |
