// The privacy notice users agree to after their first login. Changing the text means a new version:
// update PRIVACY_NOTICE_VERSION here and in services/user-service/app/privacy.py, then everyone is asked again.
export const PRIVACY_NOTICE_VERSION = '2026-12-11'

export function PrivacyNoticeText() {
  return (
    <>
      <p>Outlift stores what it needs to run the app, and nothing else:</p>
      <ul className="notice-list">
        <li>your username and display name from your login,</li>
        <li>your friend requests and friendships,</li>
        <li>the workouts and strength exercises you log, and the challenges you take part in.</li>
      </ul>
      <p>
        Your workouts, notes and weights are visible only to you. Friends in a challenge you have accepted see your
        display name and how many workouts you logged that week. Other users can find you by your username.
      </p>
      <p>
        The data is used only to run Outlift. It is stored on a server at Luleå University of Technology and kept until
        you delete it. On the Account page you can download all your data and delete your account at any time.
      </p>
    </>
  )
}
