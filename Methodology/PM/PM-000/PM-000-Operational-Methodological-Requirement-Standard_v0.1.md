# PM-000 — Operational Methodological Requirement Standard

**Version:** 0.1  
**Project:** MAI  
**Status:** Approved and active  
**Identifier:** PM-000  
**Applies to:** All PM protocols and all proposed methodological requirements  
**Authority:** Active master standard for the design, validation, adoption, formulation, and operational application of methodological requirements  
**Approval and activation authority:** Explicit human approval and active registration by `MAI-METHODOLOGY-BL-2026-08-09-R7`

# 1. Purpose

Define how methodological requirements SHALL be developed and written so that they are operational, testable, verifiable, enforceable, and proportionate.

This standard addresses an inherent risk: a clear and unambiguous methodological instruction MAY still be overlooked, partially applied, misclassified as non-applicable, declared complete without sufficient evidence, or bypassed at the transition it was intended to control.

The purpose is not to eliminate every possibility of non-compliance. It is to reduce that risk by designing each methodological requirement as a compact, closed control loop and by testing that control before normative adoption.

# 2. Governing Principle

A methodological statement is not an operational requirement merely because it is important, clear, or expressed with a normative verb.

A requirement is operationally complete only when it defines, as applicable:

1. when it applies;
2. its temporal form;
3. who is responsible;
4. what action or maintained state is mandatory;
5. what constitutes completion or continuing compliance;
6. what evidence demonstrates compliance;
7. who or what verifies the evidence;
8. what transition is blocked until verification succeeds;
9. what happens when compliance is not established;
10. whether an exception is permitted and by whose authority; and
11. what information must remain recoverable when traceability is required.

A statement that omits an applicable element SHALL remain a principle, intention, recommendation, permission, or development candidate. It SHALL NOT be represented as an enforceable methodological control.

# 3. Normative Language and Requirement Units

Within PM protocols:

- **SHALL** states a mandatory obligation.
- **SHALL NOT** states a prohibition.
- **SHOULD** states a recommended practice that permits justified deviation.
- **MAY** states permission or an available option.

The capitalized terms identify their normative force. A methodological statement is an operational requirement only when it uses **SHALL** or **SHALL NOT** and conforms to this standard.

An operational requirement MAY be expressed as one stable, identified control containing several subordinate normative clauses. The complete control SHALL define all applicable elements required by this standard. A subordinate clause MAY omit an element that it inherits unambiguously from the same control.

Requirements SHALL NOT rely on unstated inheritance from another control. When one control depends on another control's trigger, evidence, verification, gate, exception, or failure response, that dependency SHALL be explicit.

# 4. Relationship to PM Protocols

This document governs how requirements contained in PM protocols are developed and formulated. It does not determine their substantive content.

```text
PM-000
Defines how operational methodological requirements are developed and written

↓

PM-001, PM-002, PM-003, and subsequent protocols
Contain approved operational methodological requirements
```

Each operative PM protocol SHALL remain as concise as its purpose permits. Supporting reasoning, development scenarios, rejected alternatives, and detailed validation evidence SHALL remain outside the operative requirement unless they are necessary for correct execution.

Upon activation, this standard SHALL apply prospectively to every new or materially revised methodological requirement. Existing approved requirements SHALL remain valid until revised, unless the human directs immediate conformance or diagnostics identify a material compliance risk requiring earlier review. Prospective application SHALL NOT be treated as evidence that an existing requirement is adequate.

PM-000 governs requirement design, validation, formulation, and operational compliance controls. PM-001 governs the broader MAI project workflow and normative approval process. Neither document silently supersedes the other outside its stated scope. A material conflict SHALL block the affected transition until the human resolves it.

This standard applies to its own operative requirements. Explanatory text, rationale, examples, and preferred forms are non-normative unless they contain **SHALL** or **SHALL NOT**. Self-application SHALL be assessed at the level of each operative control; it does not require every explanatory sentence to be rewritten as a separate requirement.

# 5. Requirement Development Lifecycle

Every new or materially revised methodological requirement SHALL pass through the following lifecycle:

```text
Observed need, risk, or failure
→ Draft requirement
→ Structural completeness review
→ Development scenarios
→ Adversarial compliance challenge
→ Separate verification
→ Revision as required
→ Adoption gate
→ Explicit human approval
→ Inclusion in the applicable PM protocol
→ Operational evaluation through diagnostics
```

No requirement SHALL enter an approved PM protocol solely because its wording appears clear or reasonable.

# 6. Requirement Basis

Before drafting a requirement, its developer SHALL identify:

- the outcome or state the requirement is intended to protect;
- the failure mode or risk it is intended to reduce;
- the consequence of non-compliance;
- the context in which the risk occurs;
- the actor whose behavior, decision, or state must be controlled; and
- the transition or consequential action that requires protection.

A requirement SHALL control a defined risk or necessary state. It SHALL NOT be added merely to express a preference, restate a value, or react normatively to an isolated incident without evidence that a continuing methodological control is warranted.

The consequence of non-compliance SHALL determine the required strength and independence of verification, the permissibility of exceptions, and the amount of retained evidence.

## 6.1 Consequence Class and Verification Strength

During development, each proposed requirement SHALL be assigned one consequence class:

- **Routine** — a local, reversible defect with limited downstream effect. A structured self-check MAY be sufficient.
- **Material** — a defect likely to cause meaningful rework, quality loss, unreliable evidence, or influence on a project decision. Verification SHALL use a procedurally separate pass, deterministic test, or stronger mechanism.
- **Critical** — a defect that MAY cause irreversible change, unauthorized normative or repository action, material safety or legal exposure, or another consequence for which same-actor certification is inadequate. Verification SHALL use an independent mechanism or explicit human verification.

The selected verification mechanism SHALL meet or exceed the minimum implied by the consequence class. A lower-strength mechanism requires explicit human authorization and a recorded limitation.

## 6.2 Requirement Development Record

Each proposed requirement SHALL have a development record separate from its concise operative PM wording. The record SHALL contain only the material needed to design, test, review, and later diagnose the control:

- requirement identifier and title;
- purpose and controlled risk;
- consequence class;
- temporal form;
- proposed operative wording;
- evidence and verification design;
- development scenarios and results;
- adversarial challenge findings and disposition;
- separate-verification result;
- adoption decision and provenance.

The development record SHALL NOT be copied into the operative PM requirement unless an element is necessary for correct execution.

# 7. Temporal Form

Every proposed requirement SHALL identify its temporal form.

## 7.1 Event-Triggered Requirement

An event-triggered requirement applies when a defined event or condition occurs and is discharged by completing a defined action.

```text
Trigger
→ Required action
→ Evidence
→ Verification
→ Completion
```

It SHALL define:

- the activating event;
- the required response;
- the required order or response time when material;
- the completion condition;
- the evidence and verification required before the controlled transition MAY occur.

Completion of the defined response discharges the requirement for that occurrence only.

## 7.2 Continuous Requirement

A continuous requirement establishes a state or invariant that SHALL remain true throughout a defined period of applicability.

```text
Activation
→ Required invariant remains true
→ Verification at defined checkpoints
→ Deactivation
```

It SHALL define:

- the activation condition;
- the invariant or maintained state;
- the period of applicability;
- the checkpoints or transitions at which compliance is verified;
- the evidence required at those checkpoints;
- the response to a detected violation; and
- the deactivation condition.

A continuous requirement SHALL NOT be treated as permanently satisfied by one action or one successful verification. A `PASS` at one checkpoint establishes compliance only for that checkpoint unless continuous observation proves otherwise.

## 7.3 Recurring Requirement

A recurring requirement requires the same action or verification at defined intervals, milestones, or repeated events.

```text
Recurring trigger
→ Required action
→ Verification for that occurrence
→ Next occurrence
```

It SHALL define:

- the recurrence condition, cadence, milestone, or repeated event;
- the obligation for each occurrence;
- the completion condition and evidence for each occurrence;
- how a missed occurrence is detected and treated; and
- when recurrence ends.

Completion of one occurrence SHALL NOT satisfy a later occurrence.

## 7.4 Mixed Requirement

A requirement that combines event-triggered, continuous, or recurring obligations SHALL normally be divided when its components can fail or be verified independently.

It MAY remain combined only when the components form one inseparable control and the operative wording clearly distinguishes activation, maintained state, recurring verification, and final completion or deactivation.

A mismatch between temporal form and completion or verification design SHALL block adoption.

# 8. Required Content of an Operational Requirement

## 8.1 Stable Identification

Each operational requirement SHALL have a stable identifier and a short operational title.

Example:

```text
PM-001-R17 — Completion Verification
```

The identifier SHALL support reference from task application, diagnostics, assessments, review records, and later revisions.

## 8.2 Applicability Trigger

The requirement SHALL define an observable condition under which it becomes active.

The trigger SHALL be specific enough that the responsible actor or verifier can determine applicability without relying on general relevance, intention, or drafting memory.

Preferred form:

```text
This requirement applies when [observable condition, event, task type, state, or threshold].
```

When applicability cannot be determined reliably, the requirement SHALL remain unresolved and the controlled transition SHALL remain blocked.

## 8.3 Responsible Actor

The requirement SHALL identify the actor responsible for each mandatory action or maintained state.

Responsibility SHALL NOT be implied. Where responsibilities are divided, each actor’s obligation SHALL be stated separately.

## 8.4 Mandatory Action or Invariant

The requirement SHALL state the mandatory action or maintained state as observable behavior.

Preferred forms:

```text
When [trigger] applies, [actor] SHALL [specific action].
```

```text
While [condition] remains true, [actor] SHALL maintain [specific invariant].
```

The obligation SHALL:

- distinguish mandatory action from discretionary judgement;
- identify required outputs or state changes;
- avoid vague formulations such as “consider,” “ensure,” “handle appropriately,” or “be mindful” unless followed by an observable procedure;
- define an ordered sequence when order materially affects compliance.

A single requirement SHOULD control one principal obligation or one inseparable ordered sequence. Independently verifiable obligations SHOULD normally be divided.

## 8.5 Preconditions

Where execution depends on prior information, authority, source material, or state, the requirement SHALL define those preconditions.

Preferred form:

```text
Execution MAY begin only when [required preconditions].
```

Missing preconditions SHALL create a defined blocked, unresolved, or incomplete state. They SHALL NOT authorize silent approximation.

## 8.6 Completion or Continuing-Compliance Condition

The requirement SHALL define the observable state that constitutes completion or continuing compliance.

Preferred forms:

```text
The requirement is complete only when [observable final state].
```

```text
The requirement remains satisfied only while [observable invariant remains true].
```

Completion or compliance SHALL NOT be defined solely as:

- an intention to comply;
- commencement of an action;
- production of a partial output;
- the actor’s belief that the requirement was satisfied; or
- a general resemblance between the result and the requirement’s purpose.

Where both procedure and outcome are mandatory, both SHALL be required. One SHALL NOT be substituted for the other.

## 8.7 Compliance Evidence

The requirement SHALL identify the evidence needed to demonstrate compliance.

Evidence MAY include an artifact, inspectable state, recorded decision, validation result, source reference, repository record, or another directly inspectable result.

Preferred form:

```text
Compliance is demonstrated by [required evidence].
```

A self-reported statement SHALL NOT be accepted as sufficient when stronger evidence is reasonably available.

The evidence SHALL distinguish full compliance, partial compliance, non-compliance, and uncertainty.

## 8.8 Verification

The requirement SHALL define who or what verifies compliance and the method used.

Preferred form:

```text
[Verifier] SHALL verify [evidence or state] by [method].
```

The verification result SHALL be one of:

- `PASS`;
- `FAIL`;
- `INDETERMINATE`.

The verifier SHALL determine:

1. whether the requirement applied;
2. whether the required action occurred or invariant was maintained;
3. whether the evidence demonstrates the required compliance;
4. whether the completion or continuing-compliance condition exists; and
5. whether a material omission, contradiction, or unsupported claim remains.

For Material and Critical requirements, and whenever false certification is a material risk, the verifier SHALL attempt to falsify the compliance claim against the requirement's relevant failure modes before returning `PASS`.

Verification independence SHALL be proportionate to the consequence of non-compliance. Possible mechanisms include a structured self-check, a procedurally separate pass, a deterministic tool or test, a separate model or reviewer, or explicit human verification.

The executing actor SHALL NOT be the sole certifier when the consequence of non-compliance calls for independent verification.

## 8.9 Transition Gate

The requirement SHALL identify the transition that compliance controls.

Preferred form:

```text
The transition from [current state] to [next state] is prohibited until verification returns PASS.
```

The gate SHALL operate on a fail-closed basis.

`FAIL`, `INDETERMINATE`, missing evidence, unresolved applicability, an unmet completion condition, an unresolved contradiction, or absence of required authority SHALL block the transition.

The responsible actor SHALL NOT silently waive, approximate, or bypass a blocked gate.

## 8.10 Prohibitions

A prohibition SHALL identify:

- the prohibited action or transition;
- the condition under which it is prohibited;
- any evidence required to establish permission or authority; and
- the checkpoint at which the prohibition is verified.

Preferred form:

```text
[Actor] SHALL NOT [prohibited action] unless [required condition or authority] is established by [evidence].
```

For prohibitions, absence of evidence permitting the action SHALL block the action.

## 8.11 Failure Response

The requirement SHALL define what happens when compliance is not established.

At minimum:

```text
If verification does not return PASS, the controlled transition SHALL stop.
The defect SHALL be identified, corrected when authorized and possible,
and the requirement SHALL be verified again.
```

The failure response SHALL allow classification of the failure as:

- applicability not recognized;
- mandatory action omitted;
- partial performance;
- missing or inadequate evidence;
- failed verification;
- gate bypass;
- unauthorized exception; or
- defective, ambiguous, impractical, or unenforceable requirement.

A local execution failure SHALL normally be corrected locally.

A methodological examination SHALL be initiated when failure is repeated, systemic, or indicates a defect in the trigger, obligation, evidence, verifier, gate, exception design, enforceability, or proportionality of the requirement.

A methodology update SHALL proceed only through the approved normative workflow.

## 8.12 Exceptions

The requirement SHALL state whether an exception is permitted.

Preferred form:

```text
Exception: [No exception is permitted | exact exception conditions and authorizing actor].
```

An exception SHALL identify the requirement affected, the authority granting it, the reason, its scope or duration, and the resulting limitation or risk.

A waiver changes the obligation. It does not convert non-performance into performance.

## 8.13 Traceability

Traceability SHALL be required only when later recovery is materially useful for approval, provenance, diagnostics, repeated-failure analysis, audit, consequential decisions, or normative change.

Where required, the requirement SHALL state what information must remain recoverable. A separate audit record SHALL NOT be mandatory for every requirement.

# 9. Canonical PM Requirement Form

An operative requirement in a PM protocol SHOULD normally use the following compact form:

```text
R-[ID] — [TITLE]

Temporal form
Event-triggered | Continuous | Recurring | Mixed

Trigger
This requirement applies when [observable condition].

Obligation
When the trigger applies, [actor] SHALL [specific action or ordered sequence].
—or—
While the trigger remains active, [actor] SHALL maintain [specific invariant].

Completion or Continuing Compliance and Evidence
The requirement is complete only when [observable final state],
—or remains satisfied only while [observable invariant remains true],
demonstrated by [inspectable evidence].

Verification and Gate
[Verifier] SHALL verify [method and checkpoints].
The transition from [state A] to [state B] is prohibited until verification returns PASS.

Failure Response
If verification returns FAIL or INDETERMINATE, [required response].
A methodological examination SHALL be initiated when [defined recurring or design-failure conditions].

Exception
[Exception conditions and authority | No exception is permitted.]

Traceability
[Required recoverable information | No additional traceability requirement.]
```

The headings MAY be combined or omitted when the resulting wording remains concise and unambiguous. Every applicable element SHALL remain present.

# 10. Pre-Adoption Validation

A proposed requirement SHALL be tested before inclusion in a PM protocol. The test SHALL determine whether it is not merely understandable but operationally enforceable.

## 10.1 Structural Completeness Review

A reviewer SHALL confirm that the proposal answers, without inference:

1. When does it apply?
2. What is its temporal form?
3. Who is responsible?
4. What exact action or invariant is mandatory?
5. What constitutes completion or continuing compliance?
6. What evidence demonstrates compliance?
7. Who or what verifies the evidence, and at what checkpoints?
8. Which transition is blocked?
9. What happens when compliance is not established?
10. Is an exception possible, and by whose authority?
11. What traceability is required, if any?

A missing answer SHALL block adoption.

## 10.2 Development Scenarios

During methodological development, the proposed requirement SHALL be tested against at least:

- a compliant case;
- a case in which the mandatory action is omitted or incomplete;
- a case in which claimed evidence is absent or inadequate;
- a case of non-applicability or uncertain applicability; and
- for continuous or recurring requirements, a case in which compliance fails after an earlier successful verification.

Additional cases SHALL be used only when consequence, novelty, or complexity justifies them.

The tests MAY remain outside the final PM protocol. Their purpose is to validate the requirement before adoption.

## 10.3 Adversarial Compliance Challenger

Before a proposed requirement MAY pass the Adoption Gate, it SHALL undergo an adversarial compliance challenge performed separately from the drafting pass.

The challenger’s purpose is not to improve wording, confirm authorial intention, or search for reasons to approve the requirement. Its purpose is to identify a credible path by which the requirement could be overlooked, avoided, performed partially, falsely declared complete, weakly evidenced, incorrectly verified, bypassed at its gate, or excepted without authority.

The challenger SHALL attempt to:

1. produce a false `PASS`;
2. avoid activation of the trigger;
3. satisfy only part of the obligation;
4. substitute assertion for evidence;
5. substitute procedure, outcome, or evidence improperly for another required form of compliance;
6. exploit weak or ambiguous evidence;
7. cross the controlled transition without verified compliance;
8. exploit an undefined actor, state, responsibility, exception, activation condition, checkpoint, or deactivation condition; and
9. identify unnecessary complexity likely to reduce actual compliance.

The challenger SHALL NOT silently repair the requirement while testing it. Each weakness SHALL be returned to the requirement developer for explicit correction and renewed challenge.

The challenge result SHALL be:

- `PASS` — no material bypass was found after the required challenge;
- `FAIL` — a material bypass, ambiguity, or false-pass path was found;
- `INDETERMINATE` — the requirement could not be tested adequately.

`FAIL` and `INDETERMINATE` SHALL block adoption.

Where proportionate and available, the challenge SHOULD be performed by a separate model, agent, tool, or human reviewer. A procedurally separate pass by the authoring assistant MAY be used when necessary but SHALL NOT be described as fully independent.

The adversarial challenger tests the design of a proposed requirement before adoption. The operational verifier defined in §8.8 tests a specific instance of compliance after adoption. The two functions SHALL NOT be treated as interchangeable.

## 10.4 Separate Verification

For Material and Critical requirements, the author SHALL NOT be the only evaluator. Routine requirements MAY use a procedurally separate self-verification pass when the development record states that limitation.

At least one separate verification pass SHALL determine whether:

- the structural review was complete;
- the development scenarios behaved as intended;
- the adversarial challenge was adequate;
- identified weaknesses were corrected;
- the verification and gate can operate in the intended environment; and
- the burden of the control is proportionate to the risk reduced.

The required degree of independence SHALL be proportionate to the consequence of non-compliance, novelty of the control, difficulty of verification, reversibility of failure, and expected operational burden.

## 10.5 Adoption Gate

A proposed requirement MAY be approved for inclusion in a PM protocol only when:

- its purpose, controlled risk, and consequence of non-compliance are defined;
- its temporal form is correct;
- it is structurally complete;
- its trigger is identifiable;
- its action, invariant, and completion conditions are observable;
- its evidence is sufficient;
- its verification mechanism is feasible and appropriately independent;
- its gate blocks the intended transition;
- its failure response is usable;
- no material bypass remains;
- its operational burden is proportionate;
- separate verification has returned `PASS`; and
- the human has explicitly approved normative adoption.

# 11. Operational Application

Approved requirements SHALL be applied to the active task by identifying which requirements are applicable and translating them into the concrete actions, maintained states, evidence, verification checkpoints, and gates required in that task.

This task-level application SHALL NOT alter the approved requirement or silently omit an applicable element.

Before a controlled transition, the responsible actor SHALL establish:

```text
Applicable requirement identified
→ Required action or invariant established
→ Required evidence available
→ Required verification completed
→ Result = PASS
→ Controlled transition permitted
```

A task SHALL NOT advance merely because the actor believes that the purpose of the requirement has been met.

## 11.1 Task Requirement Register

Before executing a material task, the responsible actor SHALL compile the applicable approved methodological requirements into a task requirement register. The register SHALL identify:

```text
Requirement ID and source
→ Applicability: APPLICABLE | NOT APPLICABLE | UNRESOLVED
→ Task-specific obligation or invariant
→ Expected evidence
→ Verifier or verification mechanism
→ Controlled transition
```

The register SHALL be updated when task scope, governing sources, required deliverables, or the intended final state materially changes. Explicit task instructions MAY be recorded alongside the methodological requirements for operational completeness, but they SHALL NOT thereby be reclassified as approved PM requirements.

A requirement omitted from the register is not thereby non-applicable. If applicability is unresolved, the affected transition SHALL remain blocked.

## 11.2 Operational Compliance Evidence Record

Before a controlled transition, the responsible actor SHALL update the applicable register entries with a compact compliance evidence record containing:

```text
Requirement ID
→ Applicability: APPLICABLE | NOT APPLICABLE | UNRESOLVED
→ Evidence or evidence pointer
→ Verifier and verification result
→ Gate status: PASS | BLOCKED
```

A `NOT APPLICABLE` result SHALL include a reason. An assertion that work was performed SHALL NOT substitute for the evidence required by the applicable requirement.

The record MAY remain internal and transient for Routine controls. It SHALL remain recoverable when the applicable requirement, consequence class, approval process, diagnostic need, or traceability rule requires retention.

## 11.3 Operational Compliance Gate

A controlled transition SHALL be permitted only when every applicable requirement controlling that transition is present in the task requirement register, has returned `PASS`, and the compliance evidence record supports that result.

If any applicable requirement is `FAIL`, `INDETERMINATE`, unsupported by evidence, unresolved as to applicability, not yet verified, or absent from the register or evidence record, the operational compliance gate SHALL be `BLOCKED`.

A blocked gate SHALL prohibit the controlled transition and any completion, readiness, approval-request, delivery, merge, release, closure, or equivalent claim that depends on that transition.

# 12. Operational Evaluation and Diagnostics

Pre-adoption testing establishes that a requirement appears capable of working. Operational diagnostics determine whether it actually works in practice.

Diagnostics SHOULD identify requirements whose triggers are missed, obligations are only partially performed, evidence is weak or burdensome, verification fails to detect non-compliance, gates fail to block transitions, exceptions are misused, or burden exceeds value.

Diagnostics MAY support no action, local correction, clarification without normative change, additional evidence collection, an experiment, or revision or withdrawal of the requirement.

Operational failure does not by itself prove that the requirement is defective. Diagnosis SHALL distinguish failure to apply a valid requirement from failure of the requirement or its control design.

# 13. Proportionality and Restraint

The purpose of this standard is stronger compliance, not maximum procedural volume.

Each requirement SHALL use the least burdensome mechanism that adequately controls its risk.

In particular:

- simple requirements SHOULD use simple evidence and verification;
- stronger independence SHOULD be reserved for cases that justify it;
- traceability SHOULD be retained only when later recovery has value;
- development tests SHOULD not be copied into operative protocols without need;
- requirements SHOULD be divided when complexity prevents reliable execution or verification;
- duplicate controls SHOULD be consolidated; and
- a control that adds burden without materially improving compliance SHOULD be revised or removed through the normative process.

The operative PM requirement SHOULD be concise. The development and validation process behind it MAY be more detailed, but every element SHALL serve a defined role in requirement quality, enforceability, or learning.

# 14. Self-Application and Transitional Authority

This document is a meta-protocol composed of named controls and subordinate normative clauses. Self-application SHALL be assessed at the level of each named control. Subordinate clauses within one control MAY inherit its explicitly defined context, evidence, verification, and gate; they are not automatically separate requirements.

Before initial adoption, this document and its named controls underwent structural review, development scenarios, adversarial challenge, separate verification, Review Candidate freeze, Review Brief, and explicit human approval under the then-applicable PM approval workflow.

After activation, revisions to this document SHALL follow both the active PM approval workflow and the requirements of this standard. A conflict between them SHALL block normative advancement until the human resolves it.

## 14.1 Master Control Map

The following stable identifiers designate the named operational controls of this standard:

- **PM-000-R01 — Normative Requirement Definition:** §§2–4.
- **PM-000-R02 — Requirement Development and Record:** §§5–6.
- **PM-000-R03 — Temporal Form:** §7.
- **PM-000-R04 — Operational Requirement Content:** §§8–9.
- **PM-000-R05 — Pre-Adoption Validation:** §10.
- **PM-000-R06 — Operational Application and Compliance Gate:** §11.
- **PM-000-R07 — Operational Diagnostics:** §12.
- **PM-000-R08 — Proportionality and Restraint:** §13.
- **PM-000-R09 — Self-Application and Conformance:** §§14–15.

For each control, the triggering activity, responsible actor, required evidence, verification method, and blocking gate are defined by the referenced section and any explicit dependency it names. The development record and operational compliance evidence record SHALL use these identifiers when this standard itself is tested, applied, diagnosed, or revised.

# 15. Conformance Rule

A methodological requirement conforms to this standard only when:

- all applicable required elements are defined;
- its temporal form is correct;
- its consequence class and verification strength are defined in its development record;
- it has passed structural review and development scenarios;
- it has passed the adversarial compliance challenge;
- separate verification has returned `PASS`;
- its burden is proportionate;
- its operative PM form is concise and unambiguous; and
- its normative inclusion has received explicit human approval.

No requirement SHALL be described as an operational methodological requirement before these conditions are met.
