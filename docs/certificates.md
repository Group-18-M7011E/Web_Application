# TLS certificates

Outlift is served only over HTTPS at https://group-18-m7011e-ltu.se. The certificate comes from
Let's Encrypt and is requested and renewed automatically by **cert-manager** in the cluster.

## Parts involved

| Part | Where | Role |
| --- | --- | --- |
| cert-manager | installed on the cluster during the group's K3s setup (not part of this repository) | Requests, stores and renews certificates |
| ClusterIssuer `letsencrypt-prod` | on the cluster | Tells cert-manager to use the Let's Encrypt production server with the HTTP-01 challenge |
| Ingress `myapp` | [ingress.yaml](../charts/outlift/templates/ingress.yaml) | Annotation `cert-manager.io/cluster-issuer: letsencrypt-prod` and `tls.secretName: myapp-tls` for our domain |
| Secret `myapp-tls` (namespace `myapp`) | created by cert-manager | Holds the certificate and its private key; Traefik uses it to terminate TLS |
| Middleware `redirect-https` | [ingress.yaml](../charts/outlift/templates/ingress.yaml) | Answers plain HTTP requests with a permanent redirect to HTTPS |

The Ingress name, secret name and issuer are kept in [values.yaml](../charts/outlift/values.yaml) exactly as
in the earlier setup, so the switch to the Helm chart reused the certificate that already existed.

## How a certificate is issued and renewed

1. cert-manager sees the annotation on the Ingress and creates a `Certificate` resource for the domain,
   stored in the Secret `myapp-tls`.
2. For the HTTP-01 challenge, cert-manager starts a small solver pod and a temporary route for
   `http://group-18-m7011e-ltu.se/.well-known/acme-challenge/<token>`.
3. Let's Encrypt requests that URL over port 80. If the answer matches, it issues the certificate;
   cert-manager writes it into the Secret and removes the solver.
4. Traefik picks up the new Secret without a restart.
5. cert-manager renews the certificate automatically before it expires (by default when two thirds of its
   lifetime have passed), with the same steps. Nobody has to do anything.

Requirement for renewal: the domain must point to the VM and port 80 must stay reachable from the internet,
because the HTTP-01 challenge uses plain HTTP.

## Checking the certificate

```bash
# Ready status, expiry ("Not After") and planned renewal ("Renewal Time")
ssh -t k3s 'sudo kubectl -n myapp get certificate'
ssh -t k3s 'sudo kubectl -n myapp describe certificate myapp-tls'

# From any computer: issuer and validity dates as the browser sees them
echo | openssl s_client -connect group-18-m7011e-ltu.se:443 -servername group-18-m7011e-ltu.se 2>/dev/null \
  | openssl x509 -noout -issuer -dates
```

## If renewal fails

1. `kubectl -n myapp describe certificate myapp-tls` shows the last error.
2. `kubectl get certificaterequests,orders,challenges -n myapp` shows where the process stopped; a challenge
   that stays `pending` usually means Let's Encrypt cannot reach port 80 or the DNS entry is wrong.
3. `kubectl -n cert-manager logs deploy/cert-manager` shows cert-manager's own log.
4. After fixing the cause, cert-manager retries by itself. Deleting the Secret `myapp-tls` forces a new
   certificate (the site serves Traefik's default certificate until the new one is ready).

Let's Encrypt limits how many certificates can be issued for one domain per week, so forcing new
certificates repeatedly should be avoided.
