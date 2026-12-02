#!/usr/bin/env bash
# End-to-end test of the event flow user-service → RabbitMQ → challenge-worker → challenge-service,
# against the local docker compose stack. user-service on :5001, challenge-service on :5002, worker running.
# Usage: bash dev/smoke-events.sh
set -euo pipefail
source "$(dirname "$0")/../.env"
KC=http://localhost:8080/auth
USERS=${USERS_API:-http://localhost:5001}
CHALLENGES=${CHALLENGES_API:-http://localhost:5002}
json() { python3 -c "import sys, json; print(json.load(sys.stdin)$1)"; }

admin=$(curl -sf -d grant_type=password -d client_id=admin-cli -d username=admin \
  -d "password=$KEYCLOAK_ADMIN_PASSWORD" "$KC/realms/master/protocol/openid-connect/token" | json '["access_token"]')
login() {
  curl -s -o /dev/null -H "Authorization: Bearer $admin" -H "Content-Type: application/json" \
    -d "{\"username\":\"$1\",\"enabled\":true,\"firstName\":\"$2\",\"lastName\":\"Smoke\",\"email\":\"$1@example.com\",\"emailVerified\":true,\"credentials\":[{\"type\":\"password\",\"value\":\"smoke-pass\",\"temporary\":false}]}" \
    "$KC/admin/realms/outlift/users"
  curl -sf -d grant_type=password -d client_id=outlift-loadtest -d "username=$1" -d password=smoke-pass \
    "$KC/realms/outlift/protocol/openid-connect/token" | json '["access_token"]'
}
ta=$(login eventa Anna); tb=$(login eventb Ben)
ida=$(curl -sf -X PUT -H "Authorization: Bearer $ta" "$USERS/api/users/me" | json '["id"]')
idb=$(curl -sf -X PUT -H "Authorization: Bearer $tb" "$USERS/api/users/me" | json '["id"]')
echo "1. two users logged in, profiles created"

curl -sf -o /dev/null -H "Authorization: Bearer $ta" -H "Content-Type: application/json" -d '{"username":"eventb"}' "$USERS/api/users/me/friend-requests"
rid=$(curl -sf -H "Authorization: Bearer $tb" "$USERS/api/users/me/friend-requests" | json '["incoming"][0]["id"]')
curl -sf -o /dev/null -X POST -H "Authorization: Bearer $tb" "$USERS/api/users/me/friend-requests/$rid/accept"
echo "2. friendship accepted in user-service"
sleep 2

monday=$(python3 -c "import datetime as d; t=d.datetime.now(d.timezone.utc).date(); print(t - d.timedelta(days=t.weekday()))")
code=$(curl -s -o /tmp/challenge.json -w "%{http_code}" -H "Authorization: Bearer $ta" -H "Content-Type: application/json" \
  -d "{\"name\":\"smoke duel\",\"week_start\":\"$monday\",\"participant_ids\":[\"$idb\"]}" "$CHALLENGES/api/challenges")
echo "3. create challenge with friend: $code (201 = friendship.created event arrived)"
cid=$(json '["id"]' < /tmp/challenge.json)

curl -sf -o /dev/null -H "Authorization: Bearer $ta" -H "Content-Type: application/json" -d '{"type":"run","duration_min":25}' "$CHALLENGES/api/workouts"
echo "4. leaderboard (names = user.upserted events arrived):"
curl -sf -H "Authorization: Bearer $ta" "$CHALLENGES/api/challenges/$cid/leaderboard"; echo

curl -s -o /dev/null -w "5. delete Ben's account: %{http_code} (204)\n" -X DELETE -H "Authorization: Bearer $tb" "$USERS/api/users/me"
sleep 2
echo "6. leaderboard again (Ben gone = user.deleted event arrived):"
curl -sf -H "Authorization: Bearer $ta" "$CHALLENGES/api/challenges/$cid/leaderboard"; echo

curl -s -o /dev/null -w "7. clean up Anna: %{http_code} (204)\n" -X DELETE -H "Authorization: Bearer $ta" "$USERS/api/users/me"
