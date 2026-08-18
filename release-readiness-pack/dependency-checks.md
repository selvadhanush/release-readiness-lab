# Dependency Audit — Checkout API v2.4

**Tool:** `pip-audit` (queries the PyPA Advisory Database)
**Command:** `pip-audit -r requirements.txt --desc`
**Date:** 2026-08-18
**Environment:** Python 3.10.11 (local) — resolved against `app/requirements.txt` as committed

## 1. Pinning Review

| Package | Declared | Pinning style | Verdict |
|---|---|---|---|
| Flask | `==3.0.2` | Exact pin | ✅ Best practice |
| gunicorn | `==22.0.0` | Exact pin | ✅ Best practice |
| pytest | `==8.0.2` | Exact pin | ⚠️ Pinned correctly, but **should not ship in the production image** (see §4) |

All three direct dependencies are exact-pinned (no `>=`, no unpinned), so build reproducibility at
the *direct*-dependency level is good. However `requirements.txt` **only pins direct
dependencies** — transitive dependencies (`werkzeug`, `jinja2`, `click`, `blinker`,
`itsdangerous`, `markupsafe`, `pluggy`, `iniconfig`, etc.) are unpinned and will float to
whatever latest-compatible version `pip` resolves at install time. That breaks reproducible builds
across environments/time. **Recommendation:** generate and commit a fully pinned lock (`pip freeze
> requirements-lock.txt` or migrate to `pip-tools`/`poetry.lock`) and install from the lock file in
the Dockerfile.

## 2. Known Vulnerability Scan (real `pip-audit` output)

```
$ pip-audit -r requirements.txt --desc
Found 2 known vulnerabilities in 2 packages
Name   Version ID              Fix Versions
------ ------- --------------- ------------
flask  3.0.2   PYSEC-2026-2151 3.1.3
pytest 8.0.2   PYSEC-2026-1845 9.0.3
```

| Package | Version | Advisory | CVE | Fix version | Severity (assessed) | Notes |
|---|---|---|---|---|---|---|
| Flask | 3.0.2 | PYSEC-2026-2151 | CVE-2026-27205 | 3.1.3 | **Medium** | Session responses missing `Vary: Cookie` header in some code paths → risk of a caching proxy serving one user's session-bearing response to another user. Checkout API sits behind a `ClusterIP` Service (no proxy cache in path per current manifests), which lowers exploitability today, but this is a data-exposure-class bug and must not be carried forward once any CDN/edge cache is introduced. |
| pytest | 8.0.2 | PYSEC-2026-1845 | CVE-2025-71176 | 9.0.3 | Low (in prod), but **should be N/A** — see §4 | Predictable `/tmp/pytest-of-{user}` temp dir naming, local privilege/DoS issue. Only exploitable where pytest actually runs (CI/dev), not in a container that shouldn't have it installed at all. |
| gunicorn | 22.0.0 | — | — | — | ✅ No known vulnerabilities |

**No High/Critical CVEs found**, but two Medium-and-below findings are open with available fixes.

Raw output committed at [`evidence/pip-audit-output.txt`](./evidence/pip-audit-output.txt) and
[`evidence/pip-audit-output.json`](./evidence/pip-audit-output.json).

## 3. Runtime Requirement Cross-Check vs `docs/architecture.md`

| Requirement (architecture.md) | Declared / actual | Match? |
|---|---|---|
| Python 3.11 | Dockerfile: `python:3.11-slim` ✅ / CI runner: `python-version: '3.11'` ✅ / **local validation env: 3.10.11** ⚠️ | Container and CI match; local dev/validation machine does not — see `validation-results.md` §2.1. Not a blocker for the container itself, but means "it works on my machine" testing has been happening on the wrong interpreter version. |
| Flask 3.0.2 | `requirements.txt`: `Flask==3.0.2` | ✅ Match |
| Gunicorn 22.0.0 | `requirements.txt`: `gunicorn==22.0.0` | ✅ Match |
| PostgreSQL via `DATABASE_URL` | Not set anywhere (see `config-verification.md`) | ❌ Documented as a hard dependency but absent from all config — app silently degrades instead of failing |
| Redis via `REDIS_URL` | Not set anywhere (see `config-verification.md`) | ❌ Same as above |

## 4. Findings

1. **`requirements.txt` is a single, undifferentiated list** — `pytest` (a test-only tool) is
   installed into the production Docker image because the Dockerfile does `pip install -r
   requirements.txt` with no `--no-dev`/multi-file split. This unnecessarily increases the
   production image's attack surface and size, and is why a test-only CVE (`PYSEC-2026-1845`)
   is even reachable in a prod artifact.
   **Fix:** split into `requirements.txt` (Flask, gunicorn) and `requirements-dev.txt` (pytest),
   and have the Dockerfile install only the former.
2. **Transitive dependencies are unpinned.** Reproducible-build risk; recommend a lock file.
3. **Flask CVE-2026-27205 (Medium) is open** with a fix available in 3.1.3, a minor-version bump
   with no known breaking change relevant to this app's usage (no direct session-caching
   customization in `app.py`). Low-risk, low-effort upgrade.
4. **No automated dependency-vulnerability scan currently runs in CI** — `pip-audit` was run
   manually for this pack. Recommend adding it (or `safety`/GitHub Dependabot) as a CI step so
   future candidates get this check automatically rather than relying on a one-off manual audit.

## 5. Fixes Applied in This PR

Rather than leave these as a recommendation for a future change, both were applied here:

- `app/requirements.txt` now pins `Flask==3.1.3` (was `3.0.2`), closing CVE-2026-27205.
- `pytest` moved out of `requirements.txt` into a new `app/requirements-dev.txt`
  (`-r requirements.txt` + `pytest==8.0.2`), so it no longer ships in the production Docker image;
  `.github/workflows/ci.yml` updated to install `requirements-dev.txt`.
- Re-ran `pip-audit -r requirements.txt --desc` after the change:

  ```
  No known vulnerabilities found
  ```

  (raw output: [`evidence/pip-audit-after-fixes.txt`](./evidence/pip-audit-after-fixes.txt), was 2
  vulnerabilities before — [`evidence/pip-audit-output.txt`](./evidence/pip-audit-output.txt))
- Re-ran the full test suite after the bump — 3/3 pass
  ([`evidence/local-pytest-output-after-fixes.txt`](./evidence/local-pytest-output-after-fixes.txt)).

## 6. Remaining Follow-up (non-blocking)

- Add `pip-audit` to CI so future candidates get this check automatically.
- Add a lock file (`pip-tools`/`poetry.lock`) to pin transitive dependencies.
