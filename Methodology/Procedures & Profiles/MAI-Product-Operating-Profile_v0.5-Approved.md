# MAI Product Operating Profile

**Version:** 0.5
**Status:** Approved and active
**Project identifier:** MAI
**Project name:** MAI
**Active development stage:** MAI MONTH
**Governing methodology:** PM-001 v19
**Project PM:** None currently applicable
**Supersedes upon activation:** MAI Product Operating Profile v0.4
**Approval authority:** Human product owner; compatibility update authorized with the PM-001 v19 adoption approval on 2026-12-14 (D-OWN-23)
**Activation authority:** Authorized integration on `main` and activation by `MAI-METHODOLOGY-BL-2026-12-14-R8`
**Change boundary:** Updates the governing methodology reference from PM-001 v18 to PM-001 v19 and names the PM-001-LLM02 status record. No product scope, authority boundary, activity taxonomy, repository binding, closure rule, or external-source boundary is changed.

## 1. Configuration Role

This profile configures PM-001 for MAI. It supplies product, repository, activity, authority, startup, closure, and external-source values. It does not create or waive operational controls.

## 2. Product Identity and Scope

- **Purpose:** improve Human–AI collaboration through a quiet methodology and software layer operating with an existing LLM.
- **Current stage:** implement and validate MAI MONTH within approximately one month.
- **Current product boundary:** one user, one installation, one active project, Windows, ChatGPT and Codex native applications, and MAI protocols.
- **Primary product requirements:** `Development/MAI-MONTH-User-Requirements_v0.1-Approved.md`.
- **General design:** `Development/MAI-MONTH-General-Design_v0.1-Approved.md`.
- **Execution plan:** `MAI-MONTH-Execution-Plan_v0.1.md` after approval and activation.
- **Current gate:** repository/product transition, followed by enforcement feasibility.

## 3. Activities and Deliverables

1. Product and repository transition.
2. Enforcement feasibility spikes.
3. Functional, detailed, and verification design.
4. Software implementation and integration.
5. System validation and controlled-use decision.
6. Methodology operation, assessment, and approved improvement.

Each session uses one primary activity, one objective, and one primary deliverable unless the human changes the boundary.

## 4. Authoritative State and Change System

- **Repository:** `Drorel/MAI`.
- **Platform:** GitHub.
- **Protected integration branch:** `main`.
- **Material-change mechanism:** scoped branch and reviewable integration.
- **Primary product definition:** `README.md`.
- **Methodology navigation:** `Methodology/README.md`.
- **Methodology baseline:** the approved active baseline identified by `Methodology/README.md`.
- **Active methodology root:** `Methodology/`.
- **Current non-normative product work:** `Development/`.
- **Historical product and development records:** `History/Development/` and `History/Reviews/`.
- **External-source provenance:** `History/Provenance/`.
- **Status record (PM-001-LLM02):** `Development/MAI-Project-Status.md`; enforced each turn that changes files by project rule DASH-01 (`.mai/Project-Rules.md`), with cited identifiers checked by `tools/check_status.py`.

## 5. Methodology Stack

The exact active stack is registered by the approved MAI methodology baseline and includes PM-000, PM-001, this profile, MAI-LOC-001, applicable adopted protocols and templates, and any later approved specialized protocol or Installation Operating Profile.

MAI WEEK initialization protocols and installation-profile templates are historical and do not govern MAI MONTH runtime behavior.

## 6. Human-Controlled Decisions

Explicit human authorization is required for:

- normative approval and baseline activation;
- merge to `main`, external release, and controlled-use activation;
- repository rename, access, or visibility change;
- material deletion or history rewriting;
- consequential product or authority-boundary change;
- methodology change; and
- adoption of a later external methodology source.

## 7. Source Precedence

1. Current explicit human decision.
2. Approved MAI normative documents and active profiles.
3. Approved product requirements, designs, and verification protocols.
4. Approved decisions and session records.
5. Governed evidence, transcripts, assessments, and enforcement records.
6. External-source provenance and historical records.
7. Explicitly identified inference.

## 8. Startup Configuration

At governed startup, read `README.md`, `Methodology/README.md`, the active baseline, this profile, and applicable active configuration; inspect repository state, active stage, activity, objective, deliverable, unresolved work, and evidence. Missing or inconsistent active state is `BLOCKED`. Bounded conceptual work may proceed only with its limitation stated.

## 9. Closure and Assessment

- **Review-only signal:** “Prepare to close”.
- **Formal closure signals:** “Close chat”, “Close session”, or “Final closure”.
- **Pending state:** `Closure Pending`.
- **Formal marker:** `END OF CONVERSATION — C<N>`.
- **Type 1:** integrated into formal closure.
- **Type 2:** separate context when required by protocol or human decision.
- **Transcript custodian:** MAI MONTH local runtime unless an approved configuration states otherwise.

## 10. Information and External Boundaries

Internal working data and state remain local. Governed MAI-produced documents may enter the configured Project Store under approved controls. External-source provenance remains non-authoritative; MAI does not query, modify, or automatically adopt later external-source state unless explicitly approved through the methodology-change process.

## 11. Conformance

This profile is complete only when references resolve, the active baseline registers it, and no hidden operational control is present.
