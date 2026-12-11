# Load test (REQ17, REQ18)

[Locust](https://locust.io) simulates logged-in Outlift users against the live system.

```bash
cd loadtest
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

# 1. Test users (once). The Keycloak admin password comes from the cluster Secret:
export KEYCLOAK_ADMIN_PASSWORD=$(ssh k3s 'export KUBECONFIG=$HOME/.kube/config; kubectl -n myapp get secret outlift-secrets -o jsonpath="{.data.keycloak-admin-password}" | base64 -d')
python create_users.py --count 50

# 2. Runs at five load levels, 3 minutes each (results as CSV in results/)
for u in 10 50 100 200; do
  locust -f locustfile.py --host https://group-18-m7011e-ltu.se --headless -u $u -r 10 -t 3m --csv results/u$u
done
# 400 users: four Locust processes, so the client is not the limit
locust -f locustfile.py --host https://group-18-m7011e-ltu.se --headless -u 400 -r 20 -t 3m --processes 4 --csv results/u400

# 3. Remove the test users and all their data
python create_users.py --count 50 --delete
```

While a run is going, `ssh k3s 'export KUBECONFIG=$HOME/.kube/config; watch kubectl -n myapp top pods'` shows which pod uses the CPU.

What a virtual user does (weights): poll its challenge leaderboard 5, list its workouts of the week 3,
list friends 2, log a workout 1; 1–3 s think time between actions; Keycloak login at start and every 4 minutes.

The runs of 4 Dec 2026 (and the 400-user re-run with two challenge-service replicas, `u400-after`) are
analysed in [docs/performance.md](../docs/performance.md); their CSV files are in
[docs/performance-data/](../docs/performance-data/).
