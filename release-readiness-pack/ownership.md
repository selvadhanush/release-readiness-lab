# Deployment Ownership — Checkout API v2.4

Purpose: ensure this deployment has named, accountable owners at every stage, so it cannot become
an "orphaned" release — one where, if something goes wrong at 2am, no one knows whose job it is to
respond.

## 1. Roles for This Deployment Window

| Role | Responsibility | Assigned to |
|---|---|---|
| **Release Owner** | Compiles and signs off on the readiness pack; makes the final Go/No-Go call in `readiness-report.md`; owns communication to stakeholders before/after the deploy. | Release Engineering (this PR author) — GitHub: `@selvadhanush` |
| **SRE / Operational Lead** | Owns the deploy execution (`scripts/deploy.sh` / `kubectl apply`), monitors rollout health during and immediately after deploy, has authority to trigger rollback per `rollback-plan.md` without needing further sign-off once a trigger condition is met. | SRE on-call for the deploy window (see §2) |
| **On-Call Support** | First responder to alerts/pages in the hours following deploy; escalates to SRE Lead / Release Owner if unable to resolve within 15 minutes. | Primary on-call per rotation (see §2) |
| **Escalation Contact** | Final escalation point if primary on-call and SRE Lead are unavailable or the incident exceeds their authority (e.g., data-loss scenario tied to risk R-1). | Engineering Manager / secondary on-call |

## 2. On-Call & Deploy Window

This repository does not currently define an on-call rotation or paging system (no PagerDuty/
Opsgenie config, no `CODEOWNERS` file present in the repo as of this audit — confirmed via
`find . -iname "CODEOWNERS"` returning nothing). This is itself an operational gap: **there is no
existing mechanism to page a human when this service fails.**

Until a formal rotation tool is wired up, the following applies **for this specific deployment
window**:

- **Release Owner:** `@selvadhanush` (Release Engineering) — available for the full deploy window
  and the 2 hours following deploy.
- **SRE / Operational Lead:** to be named by the SRE team lead before this PR is merged; must be
  explicitly identified in the PR sign-off, not left implicit. **This pack cannot be treated as
  "ownership complete" until that name is filled in** — see `readiness-report.md`.
- **On-Call Support:** whoever holds the general platform on-call rotation for the deploy window,
  made aware in advance (not discovered after an incident) that checkout-api v2.4 is going out and
  what its known risks are (link this pack in the on-call handoff notes).
- **Escalation:** Engineering Manager for the owning team, contacted only if SRE Lead + On-Call
  are both unresponsive within 15 minutes of a triggered incident.

**Recommendation (tracked as a governance gap, not a release blocker):** add a `CODEOWNERS` file
and wire this service into a real paging system before the *next* release, so "who do I page"
never again depends on a document like this one being read in real time during an incident.

## 3. Decision Authority

| Decision | Who can make it |
|---|---|
| Go / No-Go for this release | Release Owner, informed by this pack — see `readiness-report.md` |
| Trigger a rollback mid-incident | SRE/Operational Lead, unilaterally, per the trigger conditions in `rollback-plan.md` §2 — no need to wait for Release Owner sign-off during an active incident |
| Accept a risk as "won't fix before this release" | Release Owner, and only after the risk is explicitly logged in `risk-analysis.md` with a severity/likelihood rating (no undocumented risk acceptance) |
| Approve the *next* release once this one's follow-ups are done | Release Owner + SRE Lead jointly |

## 4. Handoff Checklist (Release Owner → SRE Lead, before deploy)

- [ ] SRE/Operational Lead name filled in above (not left as "to be named")
- [ ] `rollback-plan.md` reviewed and acknowledged by the named SRE Lead
- [ ] `risk-analysis.md` High-severity items (R-1, R-2) confirmed resolved or explicitly accepted
      with sign-off, per `readiness-report.md`
- [ ] On-call rotation made aware of the deploy window and linked to this pack
