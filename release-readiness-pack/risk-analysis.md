# Risk Analysis — Checkout API v2.4

Severity/Likelihood scale: **High / Medium / Low**. Risks are ordered by severity, highest first.
Severity reflects business impact if the risk materializes; likelihood reflects how probable that
is given the current state of the candidate (not after mitigation).

| ID | Risk | Severity | Likelihood | Evidence | Mitigation | Status | Owner |
|----|------|----------|------------|----------|-------------|--------|-------|
| **R-1** | `DATABASE_URL`/`REDIS_URL` were absent from `k8s/configmap.yaml`. App silently fell back to in-memory SQLite + local dict cache — **not shared across the 3 replicas** — and `/health` still returned HTTP 200 in this state, so probes/dashboards wouldn't flag it. | **High** | **High** (as committed pre-PR) | `config-verification.md` §2, `validation-results.md` §2.5 | `/health` now returns **503 + `"status": "degraded"`** when either dependency is on fallback (`app/app.py`); DB/Redis URLs are wired via `k8s/secret.example.yaml` + `deployment.yaml` `secretRef`. | ✅ **Fixed in this PR** — code + manifest ready; **the real Secret with production DB/Redis credentials still must be created in-cluster by SRE before deploy** (not committed to git — see checklist in `ownership.md`) | SRE/Operational Lead |
| **R-2** | DB/Redis connection strings carry credentials; `k8s/` had no `Secret` object — adding them to the existing `ConfigMap` would leave them unencrypted in etcd. | **High** | **Medium** (pre-PR) | `config-verification.md` §3 | Added `k8s/secret.example.yaml` (template, no real values) and wired `deployment.yaml` to `envFrom.secretRef: checkout-api-secrets`; `scripts/deploy.sh` now fails fast with a clear message if the Secret doesn't exist, instead of deploying pods that silently degrade. | ✅ **Fixed in this PR** (mechanism); real values are an ops action, tracked in `ownership.md` handoff checklist | Release Owner + SRE Lead (joint) |
| **R-3** | `deployment.yaml` referenced the image by mutable tag with `imagePullPolicy: IfNotPresent`, risking stale-image serving. | **Medium** | **Medium** | `config-verification.md` §3 | `imagePullPolicy` changed to `Always` in `deployment.yaml`. | ✅ **Interim fix applied**; digest pinning from CI build remains a follow-up (non-blocking) | Release Owner |
| **R-4** | Flask 3.0.2 had an open Medium CVE (CVE-2026-27205); `pytest` (test-only, its own CVE) was shipping in the production image via an undifferentiated `requirements.txt`. | **Medium** | **Low-Medium** | `dependency-checks.md` §2, §4 | Bumped `Flask` to `3.1.3`; split into `requirements.txt` (prod: Flask, gunicorn) / `requirements-dev.txt` (+pytest); re-ran `pip-audit` — **0 known vulnerabilities** (was 2); re-ran full test suite — **3/3 pass** (added R-7 coverage in the same change). | ✅ **Fixed in this PR** — see `evidence/pip-audit-after-fixes.txt` and `evidence/local-pytest-output-after-fixes.txt` | Dev team / Release Owner |
| **R-5** | No CI run confirmed green against the exact commit being shipped; Docker-build step not independently reproducible locally (no Docker in validation env). | **Medium** | **Medium** (pre-PR) | `validation-results.md` §2.4, §3 | This PR's push triggered `.github/workflows/ci.yml` (updated for the R-4 dependency split) against this exact commit. | ✅ **Closed** — [run 32101537232](https://github.com/selvadhanush/release-readiness-lab/actions/runs/32101537232) green across all 6 steps, including Docker build | Release Owner |
| **R-6** | Rollback plan's `kubectl rollout undo` path has never been executed against a real cluster; no git-tagged snapshot of v2.3 manifests. | **Medium** | **Low** | `rollback-plan.md` §1, §5 | Manifest-editing fallback was dry-run and corrected (stale `version` labels caught and fixed — see `rollback-plan.md` §5). | ⏳ **Open** — full `rollout undo` rehearsal against staging/Kind still needed; git-tag manifests per release going forward | SRE/Operational Lead |
| **R-7** | Unit tests only covered the "no DB/Redis configured" fallback path; no test for the connected path. | **Low-Medium** | **Medium** | `validation-results.md` §2.3 | Added `test_health_healthy_with_dependencies` (asserts 200/`connected`) alongside a renamed `test_health_degraded_without_dependencies` (asserts 503/`degraded`) in `app/test_app.py`. | ✅ **Fixed in this PR** — 3/3 tests pass | Dev team |
| **R-8** | No `PodDisruptionBudget` for `checkout-api` (3 replicas, no eviction floor during voluntary disruption). | **Low** | **Low** | `k8s/deployment.yaml` (absence) | Added `k8s/pdb.yaml` (`minAvailable: 2`), wired into `scripts/deploy.sh`. | ✅ **Fixed in this PR** | SRE Lead |

## Overall Risk Posture (post-PR)

Both **High** severity risks (**R-1**, **R-2**) have code/manifest-level fixes in this PR: the
health check now correctly signals degraded state, and credentials have a proper `Secret`-based
home with a fail-fast guard in `scripts/deploy.sh`. **R-5 is fully closed** — CI ran green on this
exact commit, including the Docker build step that could not be verified locally. What remains
open is **operational, not code**: someone with cluster access must create the real
`checkout-api-secrets` Secret with production values before this is deployed (R-1/R-2's last
mile), and R-6 (rollback rehearsal against a live cluster) is still outstanding. Neither of those
can be satisfied by this PR alone — they gate the Go/No-Go decision in `readiness-report.md` as
pre-deploy checklist items, not as reasons to hold the code back further.
