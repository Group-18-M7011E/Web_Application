#!/usr/bin/env bash
# End-to-end smoke test of the user-service against the local docker compose stack (real Keycloak,
# PostgreSQL, RabbitMQ). Creates a Keycloak user, logs in, creates the profile, then deletes the account.
# Usage: bash dev/smoke-user-service.sh   (user-service must listen on $API, default http://localhost:5001)
set -euo pipefail
source "$(dirname "$0")/../.env"
KC=http://localhost:8080/auth
API=${API:-http://localhost:5001}
USERNAME=smoketest
token() { python3 -c 'import sys, json; print(json.load(sys.stdin)["access_token"])'; }

admin_token=$(curl -sf -d grant_type=password -d client_id=admin-cli -d username=admin \
  -d "password=$KEYCLOAK_ADMIN_PASSWORD" "$KC/realms/master/protocol/openid-connect/token" | token)

curl -s -o /dev/null -w "1. create Keycloak user:   %{http_code} (201 new, 409 exists)\n" \
  -H "Authorization: Bearer $admin_token" -H "Content-Type: application/json" \
  -d "{\"username\":\"$USERNAME\",\"enabled\":true,\"firstName\":\"Smoke\",\"lastName\":\"Test\",\"email\":\"$USERNAME@example.com\",\"emailVerified\":true,\"credentials\":[{\"type\":\"password\",\"value\":\"smoke-pass\",\"temporary\":false}]}" \
  "$KC/admin/realms/outlift/users"

user_token=$(curl -sf -d grant_type=password -d client_id=outlift-loadtest -d "username=$USERNAME" \
  -d password=smoke-pass "$KC/realms/outlift/protocol/openid-connect/token" | token)
echo "2. login as $USERNAME:      ok"

curl -s -o /dev/null -w "3. PUT  /api/users/me:     %{http_code} (201 or 200)\n" -X PUT -H "Authorization: Bearer $user_token" "$API/api/users/me"
curl -s -w "\n4. GET  /api/users/me:     %{http_code}\n" -H "Authorization: Bearer $user_token" "$API/api/users/me"
curl -s -o /dev/null -w "5. GET  without token:     %{http_code} (401)\n" "$API/api/users/me"
curl -s -o /dev/null -w "6. DELETE /api/users/me:   %{http_code} (204)\n" -X DELETE -H "Authorization: Bearer $user_token" "$API/api/users/me"
curl -s -o /dev/null -w "7. login after deletion:   %{http_code} (401, account is gone in Keycloak)\n" -d grant_type=password \
  -d client_id=outlift-loadtest -d "username=$USERNAME" -d password=smoke-pass "$KC/realms/outlift/protocol/openid-connect/token"
