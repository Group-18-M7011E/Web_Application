import { type FormEvent, useCallback, useEffect, useState } from 'react'
import { api, errorText } from '../api'
import Avatar from '../Avatar'
import type { FriendRequest, User } from '../types'

type Requests = { incoming: FriendRequest[]; outgoing: FriendRequest[] }

export default function Friends() {
  const [friends, setFriends] = useState<User[]>([])
  const [requests, setRequests] = useState<Requests>({ incoming: [], outgoing: [] })
  const [query, setQuery] = useState('')
  const [results, setResults] = useState<User[]>([])
  const [error, setError] = useState('')

  const load = useCallback(async () => {
    try {
      setFriends(await api<User[]>('/api/users/me/friends'))
      setRequests(await api<Requests>('/api/users/me/friend-requests'))
    } catch (e) {
      setError(errorText(e))
    }
  }, [])

  useEffect(() => {
    void load()
  }, [load])

  // Runs an action, shows its error if it fails, and reloads the lists afterwards.
  async function run(action: () => Promise<unknown>) {
    setError('')
    try {
      await action()
      await load()
    } catch (e) {
      setError(errorText(e))
    }
  }

  async function search(event: FormEvent) {
    event.preventDefault()
    await run(async () => setResults(await api<User[]>(`/api/users/search?q=${encodeURIComponent(query)}`)))
  }

  return (
    <section>
      <h2>Find friends</h2>
      <form onSubmit={search} className="row panel">
        <input placeholder="Username (min. 2 characters)" value={query} onChange={(e) => setQuery(e.target.value)} />
        <button type="submit">Search</button>
      </form>
      <ul className="list">
        {results.map((u) => (
          <li key={u.id}>
            <span className="person">
              <Avatar name={u.display_name} />
              <span>
                {u.display_name} <span className="muted">@{u.username}</span>
              </span>
            </span>
            <button onClick={() => run(() => api('/api/users/me/friend-requests', { method: 'POST', body: { username: u.username } }))}>
              Add friend
            </button>
          </li>
        ))}
      </ul>
      {error && <p className="error">{error}</p>}

      <h2>Requests for you</h2>
      {requests.incoming.length === 0 && <p className="muted">None.</p>}
      <ul className="list">
        {requests.incoming.map((r) => (
          <li key={r.id}>
            <span className="person">
              <Avatar name={r.requester.display_name} />
              {r.requester.display_name}
            </span>
            <span>
              <button onClick={() => run(() => api(`/api/users/me/friend-requests/${r.id}/accept`, { method: 'POST' }))}>
                Accept
              </button>{' '}
              <button className="secondary" onClick={() => run(() => api(`/api/users/me/friend-requests/${r.id}`, { method: 'DELETE' }))}>
                Decline
              </button>
            </span>
          </li>
        ))}
      </ul>

      {requests.outgoing.length > 0 && (
        <>
          <h2>Waiting for answer</h2>
          <ul className="list">
            {requests.outgoing.map((r) => (
              <li key={r.id}>
                <span className="person">
                  <Avatar name={r.addressee.display_name} />
                  {r.addressee.display_name}
                </span>
                <button className="secondary" onClick={() => run(() => api(`/api/users/me/friend-requests/${r.id}`, { method: 'DELETE' }))}>
                  Withdraw
                </button>
              </li>
            ))}
          </ul>
        </>
      )}

      <h2>Friends ({friends.length})</h2>
      <ul className="list">
        {friends.map((f) => (
          <li key={f.id}>
            <span className="person">
              <Avatar name={f.display_name} />
              <span>
                {f.display_name} <span className="muted">@{f.username}</span>
              </span>
            </span>
            <button className="secondary" onClick={() => run(() => api(`/api/users/me/friends/${f.id}`, { method: 'DELETE' }))}>
              Remove
            </button>
          </li>
        ))}
      </ul>
    </section>
  )
}
