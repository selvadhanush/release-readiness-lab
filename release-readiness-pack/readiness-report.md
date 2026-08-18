# Release Readiness Report — Checkout API v2.4

**Candidate:** `kalvium/checkout-api:v2.4`
**Rollback target:** v2.3 (last version marked "Deployed (Prod - STABLE)" in `docs/architecture.md`)
**Report date:** 2026-08-18
**Prepared by:** Release Engineering (`@selvadhanush`), synthesizing `validation-results.md`,
`config-verification.md`, `dependency-checks.md`, `rollback-plan.md`, `risk-analysis.md`,
`ownership.md`

---

## Decision: **GO — conditional on the pre-deploy checklist in §4**

This started as a No-Go audit: the candidate as originally handed off had two **High**-severity
gaps (silent-degrade health check, missing DB/Redis wiring with no safe home for credentials)
that would have shipped a checkout service running on non-durable, non-shared state with nothing
to catch it. Rather than stop at documenting that, this PR **fixes both in code and manifests**
(see §2). What's left is a short list of operational actions that cannot be completed from inside
a git repo (provisioning real credentials, confirming a live CI run) — those gate the actual
deploy, not this PR's mergeability.

## 1. Original Finding — Why This Started as No-Go

Per `risk-analysis.md` (pre-PR state):

> **R-1 (High/High):** `DATABASE_URL` and `REDIS_URL` were absent from `k8s/configmap.yaml`.
> `app/app.py` treated both as optional and silently fell back to in-memory SQLite and a local
> dict cache — state **not shared across the 3 replicas**. `/health` returned HTTP 200 even in
> this degraded state, so Kubernetes probes — and anything trusting them — would report the
> deployment healthy while silently risking cart/checkout data loss or inconsistency.
>
> **R-2 (High/Medium):** compounding this, there was no `Secret` object anywhere in `k8s/` —
> fixing R-1 by dropping credentials into the existing `ConfigMap` would trade a data-integrity
> risk for a credential-exposure risk.

This is exactly the class of risk a readiness process exists to catch: individually the app
"worked" (tests passed, probes went green), but the *system as configured* didn't do what
`docs/architecture.md` requires (persist cart state to PostgreSQL, share cache state via Redis).

## 2. What This PR Changed to Close the Gap

| Fix | Where | Verified |
|---|---|---|
| `/health` returns `503` + `"status": "degraded"` when either dependency is on fallback, instead of a false-positive `200` | `app/app.py` | New test `test_health_degraded_without_dependencies` + `test_health_healthy_with_dependencies`; 3/3 pass locally (`evidence/local-pytest-output-after-fixes.txt`) |
| `DATABASE_URL`/`REDIS_URL` given a proper `Secret`-based home, wired via `envFrom.secretRef` | `k8s/secret.example.yaml` (template), `k8s/deployment.yaml` | YAML validated (`python -c "import yaml..."`, exit 0 for all manifests) |
| Deploy fails fast with a clear message if the Secret is missing, instead of deploying pods that silently degrade | `scripts/deploy.sh` | Reviewed; not executed against a live cluster (no cluster available in this environment — same caveat as `rollback-plan.md` §5) |
| `imagePullPolicy: IfNotPresent` → `Always` (interim mitigation for R-3, mutable tag) | `k8s/deployment.yaml` | Manifest diff reviewed |
| Flask `3.0.2` → `3.1.3` (closes CVE-2026-27205); `pytest` moved out of the production install path into `requirements-dev.txt` (closes CVE-2025-71176 from prod) | `app/requirements.txt`, `app/requirements-dev.txt`, `.github/workflows/ci.yml` | Re-ran `pip-audit`: **0 known vulnerabilities** (was 2) — `evidence/pip-audit-after-fixes.txt` |
| `PodDisruptionBudget` added (`minAvailable: 2`) | `k8s/pdb.yaml`, wired into `scripts/deploy.sh` | YAML validated |

Full before/after detail and severity ratings: `risk-analysis.md`.

## 3. What Is Already in Good Shape

- **Tests:** now 3/3 (was 2/2), covering both the degraded and connected paths.
- **Dependency posture:** all direct dependencies exact-pinned; **zero known CVEs** after this
  PR's bump (`dependency-checks.md`).
- **Manifest hygiene:** namespace, ports, labels, and Service selectors consistent across all
  `k8s/` files; resource requests/limits and readiness/liveness probes were already present.
- **Rollback path exists and is mechanically sound:** `kubectl rollout undo` is the correct
  primary mechanism; the manifest-based fallback was dry-run tested and a real bug (stale
  `version` labels) was caught and fixed before it could bite in an actual incident
  (`rollback-plan.md` §5).
- **CI pipeline exists** and has been updated to match the new dependency split.

## 4. Pre-Deploy Checklist (blocking the *deploy*, not this PR)

These cannot be satisfied by a git commit and must be confirmed before `scripts/deploy.sh` is run
against a real cluster:

1. **Create the real `checkout-api-secrets` Secret** in the target cluster/namespace from
   `k8s/secret.example.yaml`, with actual `DATABASE_URL`/`REDIS_URL` values (real credentials
   must never be committed to this repo).
2. ~~Confirm this PR's CI run is green~~ — ✅ **Done.** [Run 32101537232](https://github.com/selvadhanush/release-readiness-lab/actions/runs/32101537232)
   passed all 6 steps, including the Docker build that couldn't be reproduced locally
   (`validation-results.md` §2.4). R-5 closed.
3. **Fill in the named SRE/Operational Lead** in `ownership.md` (currently "to be named") and have
   them acknowledge `rollback-plan.md`.
4. **Rehearse the rollback** (`kubectl rollout undo`, plus the manifest fallback) against a
   staging/Kind cluster at least once (R-6) — non-blocking for merge, but should happen before
   this specific release goes to prod given it's the first release with the new Secret dependency.

## 5. Re-evaluation Trigger

If item 1 above fails (Secret can't be provisioned in the target cluster), the decision reverts to
**No-Go** until resolved. Item 2 is now satisfied. Items 3–4 should be closed before go-live but
do not, on their own, invalidate this Go decision — they're tracked so they aren't forgotten, per
`ownership.md`.

---

**Signed off by:** Release Owner (`@selvadhanush`) — decision: **GO**, conditional on §4.
