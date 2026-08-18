# Rollback Plan — Checkout API v2.4 → v2.3

## 1. Target Rollback Version

Per `docs/architecture.md` release history table, the last version marked **"Deployed (Prod -
STABLE)"** is:

| Version | Release Date | Status |
|---|---|---|
| **v2.3** | 2026-06-01 | Deployed (Prod - STABLE) ← **rollback target** |
| v2.4 | 2026-06-17 | Release Candidate (this release) |

**Rollback target: `v2.3`**, image `kalvium/checkout-api:v2.3` (same registry/repo, prior tag,
per the tagging convention already in use in `k8s/deployment.yaml`).

⚠️ **Pre-existing gap found while preparing this plan:** the current `k8s/` manifests in this repo
have never been tagged/versioned in git per release (`git log -- k8s/deployment.yaml` shows a
single commit, "Deploy to Kubernetes," with no v2.3 snapshot preserved). There is currently no
committed record of exactly what the v2.3 manifest looked like. This plan therefore relies on
Kubernetes' own rollout history as the primary mechanism (§2), with a manual manifest-based
fallback (§3) that requires the image tag to be swapped by hand. **Recommendation (tracked as
risk R-5):** tag `k8s/` manifests per release (e.g. git tag `deploy-v2.3`, `deploy-v2.4`) going
forward so future rollbacks don't depend solely on live cluster state.

## 2. Primary Rollback Method — `kubectl rollout undo`

This is the preferred method because Kubernetes' Deployment controller already keeps prior
ReplicaSet revisions (ownership: SRE on-call, per `ownership.md`).

```bash
# 1. Confirm current state and revision history before acting
kubectl -n checkout-system rollout status deployment/checkout-api
kubectl -n checkout-system rollout history deployment/checkout-api

# 2. Roll back to the immediately prior revision (the last known-good v2.3 rollout)
kubectl -n checkout-system rollout undo deployment/checkout-api

# 2a. If more than one rollout has happened since v2.3, target the specific revision instead:
#     kubectl -n checkout-system rollout undo deployment/checkout-api --to-revision=<N>

# 3. Watch the rollout converge
kubectl -n checkout-system rollout status deployment/checkout-api --timeout=120s
```

**Trigger conditions** (any one of these during/after the v2.4 rollout is sufficient to invoke
rollback):
- `/health` returning non-2xx on a sustained basis (probe failures, pods stuck `CrashLoopBackOff`
  or not reaching `Ready`).
- Error-rate or latency alerts on the checkout path above agreed SLO thresholds (see
  `ownership.md` for who owns declaring this).
- Confirmed cart/checkout data inconsistency traced to the missing `DATABASE_URL`/`REDIS_URL`
  wiring (risk R-1) if it is not fully resolved before this rollout.

## 3. Fallback Rollback Method — Manual Manifest Re-apply

Used only if `rollout undo` is unavailable (e.g., revision history was pruned past
`revisionHistoryLimit`, or the Deployment object itself is corrupted).

```bash
# 1. Edit (or keep a standby copy of) k8s/deployment.yaml: pin the image AND both
#    version labels to v2.3 (a dry run during this pack's preparation showed a
#    naive image-only substitution leaves stale "version: v2.4" labels behind).
sed -i -e 's/checkout-api:v2.4/checkout-api:v2.3/' \
       -e 's/version: v2.4/version: v2.3/g' \
       k8s/deployment.yaml

# 2. Re-apply the Deployment only (ConfigMap/Service are unchanged between v2.3 and v2.4)
kubectl apply -f k8s/deployment.yaml

# 3. Watch convergence
kubectl -n checkout-system rollout status deployment/checkout-api --timeout=120s
```

## 4. Post-Rollback Verification Steps

1. **Pod health:**
   ```bash
   kubectl -n checkout-system get pods -l app=checkout-api -o wide
   ```
   All 3 replicas `Running` and `Ready`.

2. **Version confirmation** — hit the root endpoint through the Service and confirm the reported
   version matches the rollback target, not v2.4:
   ```bash
   kubectl -n checkout-system port-forward svc/checkout-api-service 8080:80
   curl -s http://localhost:8080/ | jq .version    # expect "v2.3"
   ```

3. **Health endpoint sanity:**
   ```bash
   curl -s http://localhost:8080/health | jq .
   ```
   Expect `status: healthy`; cross-check `checks.database` / `checks.redis` against whatever
   config state that rollback target actually shipped with (v2.3 predates the DB/Redis wiring
   work referenced in `docs/architecture.md`, so this is expected to still show the fallback
   warnings unless v2.3 already had them configured — confirm against v2.3's own history rather
   than assuming parity with v2.4's target config).

4. **No new errors in logs immediately post-rollback:**
   ```bash
   kubectl -n checkout-system logs -l app=checkout-api --tail=100 | grep -i error
   ```

5. **Close the loop:** update `docs/architecture.md`'s release history table to record the
   rollback event (new row: v2.4 → status "Rolled back", date, reason), and file a follow-up
   ticket for the root cause before re-attempting v2.4.

## 5. What Was Actually Tested for This Pack

No live Kubernetes cluster was available in this validation environment, so the rollout commands
above were **not executed end-to-end against a real cluster**. What *was* verified:

- All three manifests (`configmap.yaml`, `deployment.yaml`, `service.yaml`) parse as valid YAML
  (`python -c "import yaml; yaml.safe_load(open(f))"` — exit 0 for all three, run as part of this
  pack's preparation).
- The `sed` substitution in §3 was dry-run against a copy of `deployment.yaml` and confirmed
  (via `diff`) to change only the `image:` line, leaving indentation/structure intact.
  **This dry run also surfaced a real gap in the fallback procedure**: `deployment.yaml` carries
  `version: v2.4` in two label fields (`metadata.labels` and
  `spec.template.metadata.labels`), and the one-line `sed` does **not** update either — a
  rollback done this way would leave pods running v2.3's image but labeled `version: v2.4`,
  which would corrupt any dashboards/alerts that group or filter by that label. The fallback
  command in §3 has been corrected below to update both the image and the version labels.
- Command syntax (`kubectl rollout undo`, `--to-revision`, `rollout status --timeout`) reflects
  standard `kubectl` usage but has **not** been executed against `checkout-system` in a live
  cluster.

**This is a gap, not a false claim of full testing** — recorded as risk R-6 in
`risk-analysis.md`. Before first production use, this plan should be rehearsed against a staging
cluster (or Kind/Minikube per `scripts/deploy.sh`) end-to-end at least once.
