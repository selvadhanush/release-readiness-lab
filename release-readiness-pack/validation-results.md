# Validation Results — Checkout API v2.4

**Scope:** Build, unit-test, and containerization evidence for the v2.4 release candidate.
**Evaluated by:** Release Engineering (this PR)
**Date:** 2026-08-18

---

## 1. CI Pipeline (`.github/workflows/ci.yml`)

The repository ships a CI workflow (`validate` job) that runs on every push/PR to `main`: syntax
check → unit tests → Docker build (dry run, no push). Before this PR, **the workflow had never
been executed on this branch** — there was no recorded CI run to point to as evidence, which is
itself a readiness gap (a release candidate should not reach "ready" status without at least one
green CI run against the exact commit being shipped).

This PR triggers the workflow on push. Once it runs, the live result is here:

> **CI run:** _link filled in after `git push` — see PR checks tab / Actions tab of this repo for
> the run associated with the `feature/readiness-pack` branch._

Until that run is confirmed green, this document's local reproduction (below) is the evidence of
record.

## 2. Local Reproduction of CI Steps

Because CI had not yet run for this candidate, every CI step was reproduced locally, byte-for-byte,
to generate real, first-party evidence rather than relying on developer claims of "CI passed."

### 2.1 Interpreter version

CI pins `python-version: '3.11'`. Local validation environment:

```
$ python --version
Python 3.10.11
```

**Finding:** Local validation ran on Python 3.10.11, not the 3.11 that CI and `docs/architecture.md`
specify as the system requirement. Functionally the test suite passed on 3.10, but this is a
**version drift risk** — see `dependency-checks.md` and `risk-analysis.md`. The authoritative
result is the CI run on `python:3.11`, not this local run.

### 2.2 Syntax / lint check

Reproduces the CI `py_compile` step:

```
$ python -m py_compile app.py test_app.py
$ echo $?
0
```

No syntax errors. Passed.

### 2.3 Unit tests

Reproduces the CI `pytest` step:

```
$ pytest test_app.py -v
============================= test session starts =============================
platform win32 -- Python 3.10.11, pytest-8.0.2, pluggy-1.6.0
rootdir: .../release-readiness-lab/app
collected 2 items

test_app.py::test_index PASSED                                           [ 50%]
test_app.py::test_health PASSED                                          [100%]

============================== 2 passed in 0.64s ==============================
```

**Result: 2/2 passed.**

**Coverage gap (finding):** The two existing tests only assert on the happy path of `/` and
`/health` when env vars are absent (fallback mode). There is **no test asserting the
`DATABASE_URL`/`REDIS_URL`-present path** (`db_status == "connected"`), and no test asserting
HTTP-level behavior under Gunicorn (tests use Flask's test client, not the production WSGI
server). Recorded in `risk-analysis.md`.

### 2.4 Docker build (dry run)

**Not reproduced locally** — Docker Desktop/Engine was not available in the validation environment
used for this pack. This is a **gap, not a pass**: the Docker build step must be confirmed via the
CI Actions run (linked above) before this candidate can be considered validated end-to-end. Do not
treat "tests passed locally" as equivalent to "image builds cleanly" — record the CI build-step
result explicitly before sign-off.

### 2.5 Health endpoint — manual behavioral check

Read (not executed against a live server) from `app/app.py`: `/health` always returns HTTP 200,
**even when it reports `warning_fallback_sqlite` / `warning_fallback_local`**. This means
Kubernetes readiness/liveness probes (which just check for a 2xx) will report the pod **Ready**
even while it is running on the volatile in-memory fallbacks described in `config-verification.md`.
This is a **false-positive health signal** — the probe cannot currently distinguish "healthy" from
"healthy but silently degraded." Flagged as a High risk in `risk-analysis.md`.

---

## 2.5a Post-Fix Re-validation

Section 2.5 identified that `/health` returned 200 even in degraded (fallback) state. That was
fixed in this PR (`app/app.py` now returns 503/`degraded` on fallback — see
`risk-analysis.md` R-1, `readiness-report.md` §2). The test suite was extended and re-run to
cover both branches:

```
$ pytest test_app.py -v
test_app.py::test_index PASSED
test_app.py::test_health_degraded_without_dependencies PASSED
test_app.py::test_health_healthy_with_dependencies PASSED
============================== 3 passed in 0.43s ==============================
```

Full output: [`evidence/local-pytest-output-after-fixes.txt`](./evidence/local-pytest-output-after-fixes.txt).

## 2.6 Raw Evidence Files

Committed alongside this report under [`evidence/`](./evidence/):
- [`local-syntax-check.txt`](./evidence/local-syntax-check.txt) — interpreter version + `py_compile` result
- [`local-pytest-output.txt`](./evidence/local-pytest-output.txt) — full pytest run output (pre-fix, 2 tests)
- [`local-pytest-output-after-fixes.txt`](./evidence/local-pytest-output-after-fixes.txt) — pytest run after §2.5a fixes (3 tests)
- [`local-pip-freeze.txt`](./evidence/local-pip-freeze.txt) — resolved package versions in the validation environment

## 3. Summary

| Check | Method | Result |
|---|---|---|
| Syntax / compile | Local reproduction | ✅ Pass |
| Unit tests (2/2) | Local reproduction | ✅ Pass (happy path only — coverage gap noted) |
| Interpreter version match (3.11) | Local reproduction | ⚠️ Ran on 3.10.11 locally; must confirm on CI's 3.11 runner |
| Docker image build | CI only | ⏳ Pending confirmed CI run — not independently verified |
| Health probe correctness | Code inspection | ❌ Fails to signal degraded state (see risk R-1) |
| End-to-end CI run on this commit | GitHub Actions | ⏳ Triggered by this PR's push — confirm green before merge |

**Conclusion:** Application-level tests pass, but validation is **incomplete** without a confirmed
green CI run (specifically the Docker build step) on the exact commit being released, and the
health check does not currently provide a trustworthy readiness signal. See `readiness-report.md`
for how this feeds the Go/No-Go decision.
