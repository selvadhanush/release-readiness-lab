# Configuration & Environment Verification — Checkout API v2.4

**Sources inspected:** `app/app.py`, `k8s/configmap.yaml`, `k8s/deployment.yaml`,
`docs/architecture.md`

## 1. Configuration Variables Read by the Application

Extracted directly from `app/app.py` (`os.getenv(...)` calls):

| Variable | Read in code | Default if unset | Effect of default |
|---|---|---|---|
| `LOG_LEVEL` | `logging.basicConfig(level=os.getenv("LOG_LEVEL", "INFO")...)` | `INFO` | Cosmetic only — safe fallback |
| `PORT` | `port = int(os.getenv("PORT", 5000))` | `5000` | Safe fallback, matches Dockerfile `EXPOSE 5000` and Service `targetPort: 5000` |
| `DATABASE_URL` | `db_url = os.getenv("DATABASE_URL")` | *(none — `None`)* | **Falls back to in-memory SQLite** (per code comment). Volatile: data lost on every pod restart, and not shared across the 3 replicas in `deployment.yaml`, so a shopper's cart could differ depending on which pod serves the request. |
| `REDIS_URL` | `redis_url = os.getenv("REDIS_URL")` | *(none — `None`)* | **Falls back to a local in-memory dict cache**, non-distributed — same per-pod-inconsistency problem as above. |

## 2. Target vs Actual — `k8s/configmap.yaml`

```yaml
data:
  LOG_LEVEL: "info"
  PORT: "5000"
  # Note: Developers forgot to include DATABASE_URL and REDIS_URL here.
```

| Variable | Required per `docs/architecture.md` | Present in ConfigMap | Status |
|---|---|---|---|
| `LOG_LEVEL` | Documented as operational setting | ✅ `"info"` | OK |
| `PORT` | Documented as operational setting | ✅ `"5000"` | OK — matches container port and Service `targetPort` |
| `DATABASE_URL` | **Required** ("Connection string to PostgreSQL") | ❌ **Missing** | **Blocker-class gap** |
| `REDIS_URL` | **Required** ("Connection string to Redis Cache") | ❌ **Missing** | **Blocker-class gap** |

**This is the single most important finding in this pack.** `docs/architecture.md` documents
PostgreSQL and Redis as hard external dependencies of a *checkout* service (cart processing,
discount calculation, payment gateway initiation). The current ConfigMap does not wire either one
up. Because `app.py` treats both as soft-optional (falls back silently instead of failing fast),
the Deployment as currently configured **will start successfully, pass its readiness/liveness
probes, and serve traffic while running on non-durable, non-shared, per-pod state.** For a
checkout path this risks silent cart/data loss and inconsistent behavior across the 3 replicas —
worse than an outright crash, because nothing in the current stack (probes, logs surfaced to an
alert, dashboards) would page anyone. See `risk-analysis.md` R-1 (High).

Also note: neither `DATABASE_URL` nor `REDIS_URL` should live in a plain ConfigMap even if
added — connection strings for Postgres/Redis typically carry credentials and belong in a
Kubernetes `Secret` (or an external secret manager), not in a `ConfigMap` (unencrypted at rest in
etcd, visible via `kubectl get configmap -o yaml` to anyone with read access to the namespace).

## 3. Deployment Manifest Cross-Check (`k8s/deployment.yaml`)

| Item | Value | Verification |
|---|---|---|
| `containerPort` | `5000` | ✅ Matches `PORT` default and ConfigMap value |
| `envFrom.configMapRef` | `checkout-api-config` | ✅ Correctly references the ConfigMap by name |
| `image` | `kalvium/checkout-api:v2.4` | ⚠️ Mutable tag, not a content-addressable digest — see risk R-3 |
| `imagePullPolicy` | `IfNotPresent` | ⚠️ Combined with a mutable tag, a node that already has a stale `v2.4` image locally will **not** pull the corrected one after a fix is pushed under the same tag. Recommend `Always` for a mutable-tag scheme, or (better) switch to immutable digests. |
| `readinessProbe` / `livenessProbe` | `GET /health`, 5s/15s initial delay | ✅ Present and wired correctly, **but** — per `validation-results.md` §2.5 — `/health` returns 200 even in degraded fallback mode, so the probe cannot detect the exact failure mode this app is most exposed to (missing DB/Redis config). Probe *mechanics* are fine; probe *semantics* are insufficient. |
| `resources.requests/limits` | 128Mi/100m – 256Mi/500m | ✅ Present (many candidates ship with no limits at all — this one does define them) |
| Namespace | `checkout-system` | ✅ Consistent across ConfigMap, Deployment, Service |
| Secrets usage | None referenced | ❌ No `Secret` object exists in `k8s/` at all — confirms §2's finding that DB/Redis credentials have no home yet |

## 4. Local vs Container Interpreter (cross-ref `dependency-checks.md`)

Dockerfile pins `python:3.11-slim`, matching `docs/architecture.md`. Local validation in this pack
ran on Python 3.10.11 (see `validation-results.md` §2.1) — the container target itself is
correctly specified; only the local dev/validation environment is out of sync.

## 5. Summary of Gaps — Post-PR Status

| Gap | Severity | Status |
|---|---|---|
| `DATABASE_URL` missing from ConfigMap/Secret | High | ✅ Wired via `k8s/secret.example.yaml` template + `deployment.yaml` `secretRef`; real values are an ops action (`risk-analysis.md` R-1) |
| `REDIS_URL` missing from ConfigMap/Secret | High | ✅ Same as above |
| DB/Redis URLs belong in a `Secret`, not a `ConfigMap` | Medium | ✅ Fixed — `k8s/secret.example.yaml` added, `configmap.yaml` comment updated (`risk-analysis.md` R-2) |
| `/health` didn't reflect degraded dependency state in its HTTP status | High | ✅ Fixed — now returns 503/`degraded` on fallback (`app/app.py`, `risk-analysis.md` R-1) |
| Image referenced by mutable tag, `imagePullPolicy: IfNotPresent` | Medium | ✅ Interim fix — `imagePullPolicy: Always` (`risk-analysis.md` R-3); digest pinning still a follow-up |

All five items that were open gaps in the original audit now have a code/manifest-level fix in
this PR. The one thing no PR can close from inside a repo is provisioning **real** production
credentials into the `checkout-api-secrets` Secret — that remains an explicit pre-deploy checklist
item in `readiness-report.md` §4, owned by the SRE/Operational Lead per `ownership.md`.
