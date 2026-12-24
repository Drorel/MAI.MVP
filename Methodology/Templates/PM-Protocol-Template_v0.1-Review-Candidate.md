# PM Protocol Template

**Template version:** 0.1  
**Status:** Review Candidate — pending explicit human review and approval  
**Governing standards:** PM-000 and PM-001-R14  
**Purpose:** Provide one common operative structure for General, Project, and Specialized PM protocols.

This template is a structural implementation artifact. The normative obligations governing requirement design, validation, approval, and activation remain in PM-000 and PM-001. Development scenarios, adversarial challenge results, separate verification, and adoption evidence remain in a separate development and validation record.

# 1. Metadata

Use the following common fields for every PM protocol:

```markdown
# {PROTOCOL-ID} — {Protocol Title}

**Version:** {version}
**Protocol scope:** General | Project | Specialized
**Status:** Draft | Review Candidate | Approved and active | Superseded | Withdrawn
**Applicability:** {observable scope and boundaries}
**Design standard:** PM-000 {version}
**Parent methodology:** {identifier and version | None}
**Normative dependencies:** {identifiers and versions | None}
**Control namespace:** {stable prefix}-Rxx
**Supersedes:** {identifier and version | None}
**Approval authority:** {pending | approval record or reference}
**Activation authority:** {pending | integration or activation record}
**Effective date:** {date | pending}
**Change boundary:** {concise description of this version's change}
```

For `Protocol scope: Project`, add:

```markdown
**Project identifier:** {stable project identifier}
**Project name:** {display name}
**Project Operating Profile:** {identifier and version}
**Project applicability boundary:** {whole project | activities | phases | work types}
```

For a project-bound `Protocol scope: Specialized`, add the same project fields. For a project-independent Specialized PM, omit them or mark them `Not applicable` consistently with the governing repository convention.

## 1.1 Conditional Metadata Matrix

| Field | General | Project | Specialized |
|---|---|---|---|
| Version | Required | Required | Required |
| Protocol scope | Required | Required | Required |
| Status | Required | Required | Required |
| Applicability | Required | Required | Required |
| Design standard | Required | Required | Required |
| Parent methodology | Required; `None` permitted | Required | Required; `None` permitted only when justified |
| Normative dependencies | Required; `None` permitted | Required | Required |
| Control namespace | Required | Required | Required |
| Supersedes | Required; `None` permitted | Required; `None` permitted | Required; `None` permitted |
| Approval authority | Required | Required | Required |
| Activation authority | Required | Required | Required |
| Effective date | Required | Required | Required |
| Change boundary | Required | Required | Required |
| Project identifier | Not applicable | Required | Required when project-bound |
| Project name | Not applicable | Required | Required when project-bound |
| Project Operating Profile | Not applicable | Required | Required when project-bound |
| Project applicability boundary | Not applicable | Required | Required when project-bound |

# 2. Operative Body

```markdown
# 1. Purpose

# 2. Scope and Applicability

# 3. Relationship to PM-000, Parent Methodology, Project Operating Profile, and Specialized Protocols

# 4. Operational Controls

## {CONTROL-ID} — {Control Title}

**Temporal form:** Event-triggered | Continuous | Recurring | Mixed

**Trigger and applicability:**
{observable activation condition}

**Obligation:**
{responsible actor and observable mandatory action or invariant}

**Completion or continuing compliance and evidence:**
{observable completion or maintained state and inspectable evidence}

**Verification and gate:**
{verifier, method, checkpoints, PASS/FAIL/INDETERMINATE result, and blocked transition}

**Failure response:**
{required response, correction, reverification, and diagnostic escalation}

**Exception and traceability:**
{exception authority and recoverable information | no exception and no additional traceability}

# 5. Master Control Map

# 6. Conflict, Non-Override, and Precedence

# 7. Activation, Supersession, and Withdrawal
```

# 3. Standard Relationship Language

A Project PM should normally include the following relationship statement, adapted only when necessary for accuracy:

> PM-000 governs every operational methodological requirement in this Project PM. This Project PM supplements PM-001 within its stated project applicability boundary and has no authority to weaken, waive, or contradict PM-000 or PM-001. The active Project Operating Profile supplies declarative values and does not independently create or waive an operational obligation. A material revision follows PM-000 and PM-001-R14.

A General or Specialized PM should state the corresponding parent, dependency, conflict, non-override, and activation relationships explicitly.

# 4. Separate Development and Review Artifacts

Each new or materially revised PM protocol is accompanied by:

1. a PM-000 development and validation record containing the requirement basis, consequence class, temporal form, structural review, scenarios, adversarial challenge, separate verification, proportionality result, and adoption disposition; and
2. a Review Brief containing the failure or need basis, methodological-scope classification, target-artifact rationale, changed decisions, high-risk choices, close-review items, and explicit human decisions.

These records remain separate from the concise operative PM unless an element is necessary for correct execution.

# 5. Template Validation

Before a candidate using this template advances to human review, the review package checks:

- every common metadata field is present;
- every conditionally required project field is present when applicable;
- the identifier, control namespace, applicability, parent, profile, and dependencies are mutually consistent;
- the operative controls conform to PM-000;
- the development and validation record and Review Brief are present;
- placeholders and contradictory status or authority fields are absent; and
- the candidate has not used metadata or a profile to bypass a normative control.
