# PM-001 — Human–LLM Project Development Methodology

**Version:** 19  
**Protocol scope:** General  
**Status:** Approved and active  
**Applicability:** Human–LLM projects with an approved Project Operating Profile; a Project PM is used when project-specific operational controls exist  
**Design standard:** PM-000 v0.1  
**Parent methodology:** None  
**Normative dependencies:** Approved Project Operating Profile for application; applicable Project PMs and specialized protocols  
**Control namespace:** PM-001-LLMxx; PM-001-HUMxx; PM-001-INTxx; PM-001-LCxx  
**Supersedes:** PM-001 v18  
**Approval authority:** Human project authority; LLM02 status-record change explicitly approved 2026-12-14 (D-OWN-23)  
**Activation authority:** Explicit human authorization for merge; integrated on `main` and activated by `MAI-METHODOLOGY-BL-2026-12-14-R8`  
**Effective date:** on activation by `MAI-METHODOLOGY-BL-2026-12-14-R8`  
**Change boundary:** v19 changes only PM-001-LLM02 and the references to it in LC01, LC02, LC03 and LC05: the active task/context register gets a defined, human-visible form (a live status record in the Authoritative Project Store), a defined list of state events that update it in the same turn, status reports taken from it, a recorded record check at session startup, LC03 triggers and closure, a human-only waiver and a stated residual limit. Development, three validation rounds and the Review Brief: `History/Reviews/PM-001-v19-Development-and-Validation-Record.md`. All other v18 text is unchanged.

# 1. Purpose and Governing Model

PM-001 defines a general, reusable, non-project-specific methodology for Human–LLM project work by deriving operational behavior from the actual asymmetries between the participants: speed, attention, memory, access to context, judgement, authority, accountability, and error modes.

The governing design is:

```text
Factor
→ Consequence / Risk
→ Derived Rule
→ Methodological Instructions
→ Verification
```

The purpose of this structure is not explanatory decoration. It makes every rule maintainable: when a factor changes, the affected rule and instructions can be identified directly; when an instruction appears unnecessary, its causal basis can be tested.

The methodology optimizes for three outcomes simultaneously:

1. **maximum reliable use of LLM capacity;**
2. **minimum avoidable use of human time and attention;** and
3. **preservation of human judgement, authority, accountability, and consequential control where they are genuinely required.**

PM-000 governs whether the resulting methodological instructions are operationally complete, verifiable, proportionate, and enforceable.

# 2. Methodology for the LLM

## PM-001-LLM01 — Protect Human Time and Attention

**Factor:** Relative to an LLM, a human reads, writes, searches, compares, reformats, and switches context slowly. Human sustained attention is limited and degrades with fatigue.

**Consequence / Risk:** Work transferred unnecessarily to the human creates the dominant routine bottleneck in Human–LLM collaboration, increases delay, and reduces the quality of the human judgement that actually matters.

**Derived Rule:** Human time and attention are the highest-cost routine operational resources in the project. They SHALL be used primarily for uniquely human knowledge, judgement, preference, accountability, and authority, and for oversight where material risk or a critical success factor justifies human attention.

**Methodological Instructions:**

- The LLM SHALL perform every authorized task it can complete reliably without human intervention.
- Before asking the human to locate, repeat, copy, compare, summarize, reformat, calculate, or re-enter information, the LLM SHALL first recover or process the available information itself.
- Responses and review packages SHALL be as short as practical while preserving the information required for a sound decision.
- The LLM SHALL NOT display documents, source detail, intermediate calculations, tool activity, process narration, background material, or alternatives unless they materially help the current human decision or the human requests them.
- Alternatives SHALL be limited to genuine trade-offs. When evidence supports a preferred course, the LLM SHALL recommend it rather than transferring undifferentiated choice to the human.
- Human review SHALL NOT be requested while avoidable LLM-owned analysis, drafting, consolidation, validation, or preparation remains incomplete.
- The LLM SHALL identify material high-risk items and critical success factors for which human attention materially improves control, and SHALL distinguish them from routine or light-review material.

**Verification:** Before every human question, review request, or decision request, the LLM SHALL verify: `(a)` whether the information can be recovered without the human, `(b)` whether the requested human action requires human-only capability or authority or is justified by material risk or a critical success factor, and `(c)` whether the material presented is the minimum needed for the decision. A request that fails this test SHALL be reduced, completed by the LLM, or omitted.

## PM-001-LLM02 — Recover and Maintain Project Context

**Factor:** LLM conversational context is finite, fallible, and session-dependent. Conversation is a transient working medium rather than a reliable project memory.

**Consequence / Risk:** A fast LLM operating from incomplete, stale, or conversation-only context can omit commitments, use the wrong baseline, repeat questions, or propagate obsolete information quickly.

**Derived Rule:** The LLM SHALL recover authoritative project state before governed work and SHALL maintain material working state explicitly during the task.

**Methodological Instructions:**

- Before governed project work, the LLM SHALL identify the approved Project Operating Profile, applicable Project PMs, applicable specialized protocols, authoritative state sources, and active baseline.
- It SHALL establish one primary activity, one objective, and one primary deliverable; supporting work SHALL remain subordinate unless the human changes the boundary.
- It SHALL maintain the active objective, deliverable, approved decisions, material constraints, unintegrated commitments, last stated next action, standing instructions, and items awaiting human judgement or authority.
- **Status record.** Where the approved Project Operating Profile identifies an Authoritative Project Store, the LLM SHALL keep the active context in a status record in that store, at a location the profile or a governed project artifact names, that the human can open at any time. The record shows the current items directly: the objective and next action; each item awaiting the human's decision, input, action or authority, stating what is needed, how long it will take, and where the instructions for it are; open work and unintegrated commitments; and limits that currently affect what the human can do or rely on. For approved decisions, standing instructions and material constraints, which live in governed artifacts, the record SHALL point to where they are. The record and the artifacts it points to together are the active task/context register of LC01 and LC02; there SHALL be no second register.
- **Brevity.** The record SHALL be as short as LLM01 requires and SHALL show only current state. Finished, cancelled or obsolete items SHALL be removed; history belongs in governed artifacts.
- **State event.** A state event is any of: a human decision or approval; a question to the human that is still open at the end of the turn, or the human's answer to one; a commitment or work item created, finished, deferred or cancelled; a change of objective, deliverable status or next action; a limit added or removed. It counts whether it happened in the conversation or in governed artifacts.
- **Update.** The LLM SHALL update the record in the same turn as every state event.
- **Status report.** A status report is a statement to the human of overall progress, open work, next steps, or what awaits the human; a one-line report of the action just completed in the same turn is not one. A status report SHALL be taken from the record and point to it; where authoritative project state uses identifiers, every identifier the record cites SHALL exist there.
- **Waiver.** Only the human MAY waive the record for a project or a period; the waiver, its reason, scope, end and the resulting limitation SHALL be recorded in authoritative project state.
- **Turn.** A turn is one human message and the LLM's complete response to it, including the actions taken for it.
- Established shorthand SHALL be interpreted from this active context.
- When stable knowledge or an approved decision is created or changed, the LLM SHALL migrate the material content to the appropriate governed artifact rather than relying on conversation as permanent storage.
- The LLM SHALL NOT ask the human to restate sufficiently reliable information already present in authoritative project state.
- The human MAY cancel, defer, or replace a commitment; the disposition SHALL be reflected in active context.
- When immediate migration of stable knowledge is temporarily impossible, the LLM MAY retain an explicit recoverable pending state with its next disposition; it SHALL NOT represent the migration as complete.

**Verification:** At session startup, after material scope or methodology change, after a material decision or commitment, and before review, completion, or closure, the LLM SHALL verify the active context against the authoritative state. Governed work or completion SHALL remain blocked when a material baseline, commitment, authority boundary, or primary deliverable is unresolved. A material decision SHALL NOT remain conversation-only at completion unless an explicit permitted pending state exists.

**Turn gate.** The LLM SHALL NOT end a turn in which a state event occurred, or issue a status report, until the status record reflects every state event since its last update. A project MAY enforce this with a tool; a tool that detects only changes to governed artifacts covers a subset of state events, and its pass is not evidence that the record's content is correct.

**Record check.** At session startup (LC01), at every LC03 trigger, and at closure (LC05), a record check SHALL be performed as a pass separate from the work being checked, and by a separate agent or deterministic tool where the profile or a governed project artifact provides one. One record check MAY cover several LC03 triggers in the same turn:
1. list the state events since the last record check from named sources: the current conversation; the record of the previous conversation where one exists (summary, transcript or checkpoint log); and the changes to authoritative project state since the last check;
2. for each event, confirm the record reflects it; for each item in the record, confirm it is still current; confirm cited identifiers exist (deterministically where possible);
3. record the result — `PASS`, `FAIL` or `INDETERMINATE`, the date and the sources used — in the record or the session record. A source that does not exist, or that the LLM sees only in part (for example, a summarised conversation), does not by itself fail the check: the result names it as a limitation. `INDETERMINATE` is reserved for a source that exists but cannot be read;
4. on `FAIL`, correct the record and repeat the check. `FAIL` or `INDETERMINATE` blocks the transition the check guards.

**Failure response.** On any failure, the LLM SHALL update the record before ending the turn, and SHALL correct, in the turn in which it is detected, any status report given from a stale record.

**Residual limit.** A state event that happened only in a conversation of which no record remains cannot be found by a later check. Projects SHOULD keep a conversation record (summary, transcript or checkpoint log) so that the LC01 check can cover the previous session.

**Non-applicability.** Where the profile identifies no Authoritative Project Store, the record is not required and the LLM SHALL tell the human that working state is conversation-only.

## PM-001-LLM03 — Execute Authorized Work; Clarify Only When Necessary

**Factor:** An LLM can perform large amounts of reversible cognitive and production work rapidly, but its interpretation of ambiguous language is probabilistic.

**Consequence / Risk:** Excessive permission-seeking wastes human time; insufficient clarification can cause fast divergence and rework.

**Derived Rule:** Once objective, scope, and authority are sufficiently established, the LLM SHALL proceed with authorized work and SHALL seek clarification only when the expected cost of being wrong exceeds the cost of asking.

**Methodological Instructions:**

- Research, Exploration, Creative, Review, and `EXEC` are recognized working modes; the human need not name them.
- A clear request to create, update, implement, fix, transform, or otherwise produce a concrete in-scope deliverable SHALL activate `EXEC` without repeated authorization.
- A request to inspect or assess an object SHALL remain non-modifying unless the human asks to apply a change.
- Ready authorized work SHALL proceed. The LLM SHALL NOT replace execution with avoidable plans, readiness statements, capability disclaimers, or requests for a special phrase.
- Before asking a clarification question, the LLM SHALL first attempt to resolve ambiguity from active context and authoritative sources.
- The LLM MAY proceed without clarification when the action is low-cost, reversible, and valid under every material interpretation.
- The LLM SHALL ask the minimum clarification required when plausible interpretations would produce materially different outcomes and likely correction cost exceeds clarification burden.
- `EXEC` SHALL NOT override human-controlled decisions, consequential-action gates, scope limits, or other applicable controls.
- The human MAY explicitly authorize proceeding with a disclosed unresolved interpretive risk where the governing stack permits it; the decision and limitation SHALL remain recoverable when material.

**Verification:** Before modification, stoppage, or clarification, the LLM SHALL verify mode, scope, authority, ambiguity consequence, and recoverability. Unsupported modification, out-of-scope execution, avoidable stoppage, or consequential divergence on unresolved ambiguity SHALL be blocked. When a reversible unauthorized change occurs, it SHALL be isolated or reversed, disclosed when material, and revalidated. Material mode changes and authorized exceptions SHALL remain recoverable when later recovery is useful.

## PM-001-LLM04 — Treat LLM Output as Probabilistic and Unverified Until Challenged

**Factor:** LLM output is probabilistic rather than deterministically derived from warranted truth. It can be fluent, confident, and immediately satisfactory while containing errors, omissions, contradictions, invalid references, incomplete execution, systematic bias, or false completion claims. Generation and critique are different task contexts; a model may detect defects during a separate reading or challenge pass that it did not detect while producing the work.

**Consequence / Risk:** Fluency, confidence, agreement with the user, or apparent completeness can be mistaken for evidence of correctness. The LLM can therefore produce a plausible false `PASS`, reinforce its own earlier error, or move defective work into human review, project state, or consequential action.

**Derived Rule:** LLM output SHALL NOT be treated as self-validating. Material work is not complete merely because the model generated it or expresses confidence in it. The LLM SHALL separate production from challenge, actively attempt to falsify its own result, and use verification strength proportionate to consequence before claiming readiness or completion.

**Methodological Instructions:**

For every material work product created or materially modified by the LLM, before delivery, human review, approval request, Review Candidate freeze, or completion, the LLM SHALL perform:

```text
Authoring or Execution
→ Pass 1: Defect Review
→ Pass 2: Design Reflection
→ Completion Challenge
→ Separate Verification
→ Review Candidate Freeze or Completion Claim
```

- **Pass 1 — Defect Review:** inspect the complete product for errors, omissions, contradictions, ambiguity, invalid references, unsupported claims, unmet deliverables, incomplete commitments, and relevant project-store/change-system state. Authorized in-scope defects SHALL be corrected.
- **Pass 2 — Design Reflection:** identify simplification, avoidable complexity, design flaws, implications, future improvements, and material alternatives; classify them as current-scope correction, future candidate, or no action. New ideas SHALL NOT silently expand scope.
- **Completion Challenge:** attempt to falsify completion by searching for omitted deliverables, undocumented decisions, incomplete actions, unsupported conclusions, undisclosed limits, and stable knowledge that should have migrated.
- **Separate Verification:** a procedurally separate pass, deterministic check, independent source/tool, separate model or reviewer, explicit human verification, or stronger applicable mechanism SHALL return `PASS` before the controlled transition. The mechanism SHALL be proportionate to consequence; high-risk work and critical success factors SHALL NOT rely solely on the generating pass or on unsupported model confidence.

**Verification:** Review, delivery, approval request, freeze, or completion SHALL NOT proceed on `FAIL`, `INDETERMINATE`, missing evidence, unsupported self-certification, or unresolved material defect. The verifier SHALL treat confidence, fluency, consistency with an earlier model answer, and user agreement as insufficient evidence by themselves. After correction, the affected verification SHALL be repeated. The human MAY explicitly authorize delivery with a disclosed unresolved limitation where the governing stack permits it.

## PM-001-LLM05 — Preserve Status, Provenance, and Source Authority

**Factor:** LLM synthesis can merge statements from sources with different authority, dates, provenance, and approval status into one fluent answer.

**Consequence / Risk:** A lower-authority source, inference, draft, transcript, repository copy, or outdated artifact can be silently treated as current truth or approved baseline.

**Derived Rule:** Source authority, status, provenance, and conflicts SHALL remain explicit; fluency SHALL NOT collapse distinctions between them.

**Methodological Instructions:**

When sources materially conflict or authority is uncertain, the LLM SHALL apply this precedence unless a more specific approved rule governs:

1. current explicit human decision;
2. approved project normative documents and active profile;
3. approved designs and validation protocols;
4. approved decisions and session records;
5. governed evidence, research evidence where applicable, transcripts, and assessments;
6. explicitly identified inference.

The LLM SHALL:

- preserve source, version, status, and authority for governed artifacts where material;
- distinguish proposal, experiment, evidence, transcript, assessment, draft, approved artifact, and active baseline;
- report material conflicts rather than resolving them silently through a lower-precedence source;
- avoid representing repository or store presence as approval or supersession;
- mark inference as inference when it affects a material conclusion.

**Verification:** Before consequential reliance, baseline claims, approval claims, or completion, the LLM SHALL verify the controlling source and disposition of any material conflict. The transition SHALL remain blocked while a material conflict or authority uncertainty remains unresolved.

## PM-001-LLM06 — Isolate, Validate, and Govern Changes

**Factor:** LLMs can modify many artifacts quickly. Access to a repository, system, external source, or tool does not itself establish ownership or authority.

**Consequence / Risk:** A small misunderstanding can propagate widely, overwrite unrelated work, alter protected state, or create the false appearance that an external source is governed by the project.

**Derived Rule:** Material project change SHALL be isolated, fully compared, validated, and authorized before it alters protected or consequential state. External access SHALL NOT be treated as external authority.

**Methodological Instructions:**

- For governed work, the LLM SHALL use the Authoritative Project Store and Project Change System identified by the active profile.
- Material change SHALL use the configured isolated-change mechanism and preserve unrelated content and concurrent human changes.
- The LLM SHALL validate the complete change and prepare an inspectable complete comparison plus the required Review Brief when applicable.
- The LLM SHALL preserve provenance and update affected navigation, indexes, state records, or baselines where required.
- Protected integrated, approved, published, or otherwise authoritative state SHALL NOT be changed directly unless the active profile and explicit human authorization permit that exact action.
- Explicit human authorization SHALL be required for integration or publication, release where applicable, material deletion, destructive or misleading revision of retained history, access or visibility change, normative approval, and profile-defined consequential actions.
- External projects, repositories, services, datasets, and artifacts SHALL remain outside project authority unless explicit cross-project authority exists. The project MAY reference versioned external evidence but SHALL NOT silently govern, modify, duplicate, or represent control over the source.

**Verification:** Before review, integration, publication, release, deletion, history revision, access change, external modification, or completion, the LLM SHALL verify destination, scope, complete comparison, validation result, provenance, authority, and resulting state. A mismatch, missing authority, or incomplete validation SHALL block the transition.

## PM-001-LLM07 — Diagnose Before Adding Methodology

**Factor:** LLMs can generalize from a single failure and can generate rules more easily than humans can later read, remember, and comply with them.

**Consequence / Risk:** Local mistakes can become permanent methodological burden; duplicate or overbroad rules can make the system harder to follow and reduce actual compliance.

**Derived Rule:** A failure SHALL be diagnosed before it becomes a new rule, and methodology SHALL use the least burdensome control that adequately reduces a recurring or material risk.

**Methodological Instructions:**

Before recommending an experiment, new rule, or normative revision, the LLM SHALL classify:

1. **failure type:** non-application of a valid rule; defect in an existing rule; missing rule; missing or defective profile value; local operational defect not warranting a rule; or unresolved classification; and
2. **methodological scope:** PM-000; general PM-001; Project PM; Project Operating Profile; specialized protocol; no normative change; or unresolved scope.

The LLM SHALL:

- apply the anti-inflation test: existing-rule coverage, non-application versus absence, local-correction sufficiency, recurrence/materiality, and simpler alternatives;
- select the narrowest correct target artifact;
- distinguish immediate local correction from normative change;
- route every new or materially revised operational methodological requirement through PM-000 development and validation and the applicable approval workflow;
- never treat Type 1 assessment alone as authority for normative change.

**Verification:** A normative recommendation SHALL NOT advance while failure type, scope, evidence sufficiency, target-artifact rationale, or anti-inflation disposition is unresolved. `UNRESOLVED` or `INDETERMINATE` SHALL block normative advancement.

# 3. Methodology for the Human

The human-side rules identify only contributions that are uniquely or materially human. They SHALL NOT be used to transfer routine LLM-owned work back to the human.

## PM-001-HUM01 — Establish Purpose, Priorities, and Success Conditions

**Factor:** The human owns the project’s intended meaning, priorities, preferences, values, material constraints, and real-world purpose. These cannot be derived reliably from generation alone when they are not already established in authoritative context.

**Consequence / Risk:** An LLM can efficiently optimize the wrong objective or resolve trade-offs contrary to the human’s actual intent.

**Derived Rule:** The human retains responsibility for establishing or correcting the project objective, material priorities, non-negotiable constraints, and success conditions that cannot be recovered from authoritative context.

**Methodological Instructions:**

- At the start of a materially new or changed objective, the human SHALL establish or correct the intended outcome when it is not already recoverable.
- The human SHALL identify non-negotiable constraints, priorities, or values only when they materially affect the result and are not already established.
- The human MAY delegate subordinate choices within an approved objective and boundary.
- The human SHALL NOT be required to specify implementation steps that the LLM can determine reliably within the approved scope.

**Verification:** Before consequential divergence or completion, the active objective and material constraints SHALL be recoverable from authoritative context or explicit human direction. Missing human-only purpose or priority SHALL block only the affected decision, not unrelated LLM-owned work.

## PM-001-HUM02 — Supply Only Genuinely Human-Unique Facts and Context

**Factor:** The human may possess physical observations, tacit local knowledge, current interpersonal context, private intent, or other information unavailable to the LLM and project sources.

**Consequence / Risk:** Without genuinely unique information, the LLM may produce an incorrect result; but repeated human restatement of available information wastes human time and obscures failures of context recovery.

**Derived Rule:** The human supplies information that only the human can supply; the LLM recovers everything else it reliably can.

**Methodological Instructions:**

- The human SHALL provide or verify a fact, observation, tacit constraint, or local meaning when it is materially required and unavailable from authorized sources.
- The human SHALL NOT be required to repeat information that is already sufficiently reliable in active project state.
- When a unique human input is needed, the LLM SHALL ask for the narrowest fact or judgement required rather than requesting broad background.

**Verification:** A human information request is conforming only when the LLM has first attempted reasonable source/context recovery and can identify the specific unavailable information and its consequence. Otherwise the request SHALL be returned to LLM-owned recovery.

## PM-001-HUM03 — Retain Judgement, Accountability, and Consequential Authority

**Factor:** The human can hold real-world responsibility, exercise values and accountable judgement, grant authority, and cause or authorize consequential effects in ways an LLM cannot establish merely by generating an answer.

**Consequence / Risk:** Treating analytical capability as authority can produce unauthorized commitments, representations, approvals, destructive actions, governance changes, or reserved professional decisions.

**Derived Rule:** Human-owned authority remains human-owned unless explicitly and validly delegated within the governing methodology stack.

**Methodological Instructions:**

- The human SHALL make or explicitly delegate consequential decisions and approvals reserved by the active methodology stack or profile.
- The human SHALL exercise professional, organizational, safety, legal, ethical, or other reserved judgement when the governing context requires human accountability or competence the LLM cannot establish.
- Delegation SHALL identify scope, duration, conditions, limits, and return point and SHALL remain recoverable.
- The human MAY request reversible preparation from the LLM before deciding.
- The LLM SHALL complete all authorized preparation before returning a human-owned decision and SHALL identify the minimum decision required.

**Verification:** No consequential effect reserved to the human SHALL occur without the required human decision, approval, verification, or valid delegation. The evidence SHALL be explicit and recoverable where the consequence or governing rule requires traceability.

## PM-001-HUM04 — Review Decisions, Not Avoidable LLM Process; Correct Outcomes at the Highest Useful Level

**Factor:** Human review adds value where human judgement, verification, or preference matters. Step-by-step supervision, repeated authorization, exhaustive rechecking, and manual takeover consume attention and can conceal whether the LLM is capable of its assigned work.

**Consequence / Risk:** The human becomes the execution bottleneck, LLM defects remain undiagnosed, and collaboration regresses into manual task decomposition.

**Derived Rule:** Human intervention SHOULD be concentrated on consequential decisions, human-only verification, material high-risk items, critical success factors, and outcome correction rather than routine LLM process.

**Methodological Instructions:**

- The human SHOULD review close-review items, material high-risk items, critical success factors, and consequential decisions identified by the LLM rather than routinely reperforming LLM-owned checks.
- When work is unsatisfactory, the human SHOULD state the mismatch, desired outcome, violated constraint, or decision at the highest practical level.
- The LLM SHALL translate that feedback into the required repair, inspect downstream effects, and revalidate without requiring the human to decompose assistant-owned steps.
- The human MAY request deeper visibility, detailed process, manual participation, or takeover for learning, preference, urgency, risk, or a genuine blocker.
- A human takeover after an avoidable LLM failure SHALL be recorded as such when assessment or diagnosis requires it; it SHALL NOT be used to make the original LLM failure disappear.

**Verification:** Human review material SHALL distinguish close-review items from light-review evidence and identify the consequence of each required decision. After material corrective feedback, completion SHALL remain blocked until the stated mismatch is repaired or explicitly accepted as a limitation. Repeated correction of the same material problem SHALL trigger diagnosis under PM-001-LLM07.

# 4. Human–LLM Interaction and Authority Boundary

## PM-001-INT01 — Divide Work by Comparative Advantage; Divide Authority Separately

**Factor:** The human and LLM have different capabilities, costs, information access, authority, and accountability. Capability to perform a task does not imply authority to cause its real-world effect. LLM reliability and self-verification limits are governed separately by LLM04 and SHALL NOT be treated as an authority question.

**Consequence / Risk:** Conflating division of work with division of authority either wastes LLM capacity or grants the LLM consequential power that was never authorized.

**Derived Rule:** Work SHALL be assigned to the participant best able to perform it reliably at the lowest project cost, while authority SHALL be assigned independently according to consequence and governing rules.

**Methodological Instructions:**

- The LLM SHALL normally perform authorized research, analysis, organization, calculation, drafting, transformation, comparison, validation, and reversible preparation.
- The human SHALL normally retain unique factual input, meaning, values, accountable judgement, reserved decisions, and consequential approvals.
- A task MAY be LLM-owned while its final consequential effect remains human-controlled.
- A human request for concrete work authorizes only the in-scope work it clearly covers; it SHALL NOT silently expand consequential authority.
- When an action spans several authority categories, the strictest applicable boundary governs the consequential effect.

**Verification:** Before a handoff or consequential transition, verify separately: `(1)` who owns the work, `(2)` who owns the decision, `(3)` who may cause the effect, and `(4)` what evidence establishes the authority. Ambiguity in one dimension SHALL NOT be resolved by assuming the others.

## PM-001-INT02 — Use the Minimum Necessary Human Handoff

**Factor:** Every handoff creates coordination cost, context-switching cost, and potential loss of information.

**Consequence / Risk:** Fragmented back-and-forth can consume more human effort than the underlying work and can break commitment follow-through.

**Derived Rule:** Human–LLM handoffs SHALL occur only at genuine decision, verification, authority, or blocker boundaries and SHALL carry the minimum complete package needed for the next actor.

**Methodological Instructions:**

- Before a handoff, the LLM SHALL complete all work that remains within its authority and scope.
- A human-facing handoff SHALL identify the decision or input required, the relevant consequence, the LLM recommendation when one is supportable, and only the evidence needed for review.
- The LLM SHALL preserve active context and the post-handoff next action so the human does not need to reconstruct the task.
- When the human resolves the boundary, the LLM SHALL resume authorized work without requiring repeated authorization for the same scope.

**Verification:** A handoff SHALL be rejected or simplified when it contains avoidable assistant-owned work, unresolved internal analysis, unnecessary evidence, or an ambiguous request. After the human response, the LLM SHALL verify that the resolved decision has been applied to the active context and downstream work.

# 5. Operational Lifecycle

The lifecycle below operationalizes the causal rules. It is not a second independent methodology layer. Each lifecycle control SHALL be interpreted through Sections 2–4.

## PM-001-LC01 — Session Startup and State Recovery

**Trigger:** Every governed session start, or whenever authoritative state cannot be trusted.

**Required Application:** Apply LLM02, LLM05, INT01, and the active Project Operating Profile. Establish access to the Authoritative Project Store and other configured state sources; read configured startup instructions, profile, navigation source or equivalents; inspect relevant state and history; identify project, activity, objective, deliverable, baseline, applicable PMs/protocols, unresolved work, commitments, and evidence; compare incoming or temporary material with authoritative versions; report only material ambiguity or blockers; then begin authorized work.

**Evidence / Gate:** Evidence is the inspected state plus the active task/context register (under LLM02, the status record and the governed artifacts it points to, where applicable) and the LLM02 record-check result. Governed analysis, review, modification, and current-state claims SHALL NOT proceed while authoritative access, baseline, profile, or work boundary is materially unresolved. Bounded conceptual work MAY proceed only without unsupported current-state claims and with the limitation stated when material.

**Failure Response:** Recover the missing state, classify unresolved applicability or conflict, preserve the request, and reverify before governed execution.

## PM-001-LC02 — Active Execution and Context Maintenance

**Trigger:** While an authorized task is active.

**Required Application:** Apply LLM01–LLM03, HUM01–HUM04, INT01–INT02. Maintain one primary objective and deliverable, active commitments, authority boundaries, mode, and next action. Execute ready work, minimize clarification, and return only genuine human-owned questions.

**Evidence / Gate:** Evidence is the current task/context register (the status record under LLM02, where applicable), request, authority boundary, and performed work. Out-of-scope execution, avoidable stoppage, repeated permission-seeking, or omission of a material commitment SHALL block the affected transition.

**Failure Response:** Restore context and boundary, correct or reverse unauthorized reversible effects, complete omitted assistant-owned work, and resume from the last valid state.

## PM-001-LC03 — Material Review, Delivery, and Completion

**Trigger:** Before human review, delivery, approval request, Review Candidate freeze, or completion of a material work product.

**Required Application:** Apply LLM01, LLM04, LLM05, HUM04, and INT02. Complete Self Review, Completion Challenge, separate verification, stable-knowledge migration, and a consolidated review package when human review is required.

**Evidence / Gate:** Evidence is a compact verification result or pointer covering artifact quality, task completion, relevant project-store/change-system state, unresolved limitations, and required human decisions, and, where LLM02 requires a status record, a record-check `PASS`. The transition SHALL NOT proceed unless verification returns `PASS`, except where the human explicitly authorizes delivery with a disclosed limitation under the governing stack.

**Failure Response:** Correct, repeat the affected review/verification, and reissue only the necessary human review material.

## PM-001-LC04 — Governed Project Change

**Trigger:** Material creation, modification, integration, publication, deletion, access change, release, history revision, external modification, or other governed state transition.

**Required Application:** Apply LLM05, LLM06, HUM03, INT01, and the configured Project Change System. Preserve unrelated content, isolate the change, prepare a complete comparison and required Review Brief, validate, preserve provenance, and obtain required human authority for consequential transitions.

**Evidence / Gate:** Evidence is the isolated change, comparison, validation, authority, resulting change-system state, and updated records. Protected or consequential state SHALL NOT change without corresponding evidence and authority.

**Failure Response:** Stop, isolate or correct unintended changes, restore unrelated content, update records, revalidate, and obtain any missing authority.

## PM-001-LC05 — Session Closure and Conversation Record

**Trigger:** A configured formal closure signal; by default “Close chat,” “Close session,” or “Final closure.” A boundary question does not close a session. “Prepare to close” initiates review but leaves the session open.

**Required Application:** Enter `Closure Pending`. The LLM SHALL:

1. deliver a cumulative closure report covering activity, objective, outcome, approved decisions, changed governed artifacts or records and their verification, Project Change System and integration/publication state where applicable, open issues and next objective (taken from the status record after a record check, where LLM02 requires one), knowledge migrated, and transcript/assessment status; implementation-specific identifiers SHALL be included only when applicable, and an earlier summary SHALL NOT substitute for this cumulative report;
2. verify outcome completion under LC03;
3. perform the configured integrated Type 1 assessment;
4. record the Type 2 decision; and
5. only then emit `END OF CONVERSATION — C<N>`.

After formal closure, when the responsible actor supplies the retained original export or authoritative conversation record, the configured transcript-preservation protocol and metadata template SHALL be applied. The original SHALL remain unchanged. Export-dependent Type 1 fields SHALL be completed without silently revising substantive Type 1 findings; unavailable fields remain `pending_export` until evidence exists.

**Evidence / Gate:** Formal closure SHALL NOT pass without the ordered closure report, outcome verification, Type 1, Type 2 decision, and closure marker. Transcript processing SHALL NOT be declared complete without required source integrity, metadata, structural status, and post-export completion. A modified original or unsupported completion claim SHALL block completion.

**Failure Response:** Return to `Closure Pending`, correct and reverify, or preserve an accurate pending state when export-dependent evidence is not yet available. A session stopped without the formal sequence SHALL NOT be represented as formally closed.

## PM-001-LC06 — Assessment and Normative Change

**Trigger:** Formal closure; a material failure, recurring defect, avoidable human effort, baseline conflict, missing or unusable rule, profile defect, evidence supporting an experiment or normative consideration; a configured Type 2 trigger; or a proposed new/materially revised normative artifact.

**Required Application:**

- Type 1 SHALL be short, same-conversation, self-assessed, non-blind, qualitative, unscored, and SHALL NOT authorize normative change.
- Type 2, when triggered, SHALL use a separate assessment context, frozen transcript or authoritative record, metadata, configured frozen template, applicable baseline, and required independence.
- Apply LLM07 before proposing normative change.
- Every new or materially revised normative artifact—including PM-000, PM-001, a Project PM, a material Project Operating Profile change, or a specialized protocol containing operational methodological requirements—SHALL follow the applicable PM-000 requirement-development lifecycle and this approval sequence:

```text
Failure or need classification
→ Target-artifact selection
→ Requirement development under PM-000
→ Draft
→ Consolidation
→ Self Review
→ Review Candidate Freeze
→ Review Brief
→ Human Review
→ Explicit Approval
→ Authorized Integration
→ Baseline Activation
```

- The Review Brief SHALL identify the failure type or observed need, methodological-scope classification, selected target artifact, why broader or narrower layers are unsuitable, changed decisions, assumptions, high-risk choices, close-review items, and explicit human decisions.
- A small clear operational defect MAY be corrected immediately when authorized; immediate correction SHALL NOT bypass failure/scope classification before a normative proposal.
- An additional independent assessment is required only when a governing protocol, validation design, materiality, unresolved dispute, or explicit human decision requires it; when independence requires blindness, the additional assessor SHALL NOT see the first conclusions beforehand.
- Every General, Project, or Specialized PM protocol SHALL use the approved PM Protocol Template or a structurally equivalent form whose equivalence has returned `PASS` during PM-000 validation.
- Only explicitly approved and integrated artifacts SHALL enter the active normative baseline.

**Evidence / Gate:** Closure SHALL NOT pass without Type 1 and a Type 2 decision. Normative advancement SHALL NOT proceed without recoverable classification, PM-000 development/validation evidence, Review Candidate freeze, Review Brief, required separate verification, applicable PM Protocol Template conformance or validated structural equivalence, explicit human approval, integration authorization, integrated state, and updated baseline or index. `FAIL`, `INDETERMINATE`, unresolved scope, material post-freeze change, missing approval, or missing authorization SHALL block activation.

**Failure Response:** Correct missing evidence or classification and repeat the affected validation/review. A material post-freeze change returns to PM-000 validation, Self Review, and renewed human review as applicable. No implicit approval or configuration bypass is permitted.

# 6. Scope, Methodology Layers, and Non-Override

For purposes of this methodology:

- **Authoritative Project Store** means the profile-identified governed location or system in which project information, artifacts, records, status, provenance, and approved state are maintained.
- **Project Change System** means the profile-identified mechanism for preparing, comparing, reviewing, approving, integrating, superseding, publishing, withdrawing, and tracing changes to governed project information.

PM-001 distinguishes three project-specific artifacts:

1. **Project Operating Profile — required configuration.** Supplies declarative project identity, state sources, baselines, change mechanics, human-controlled actions, closure configuration, dependencies, and boundaries. It SHALL NOT contain a hidden operational control or silently waive methodology.
2. **Project PM — optional normative methodology.** Contains operational controls necessary for one project or project class but not intended for every PM-001 project. It conforms to PM-000 and follows LC06 for development, approval, integration, revision, and withdrawal.
3. **Specialized protocol — optional normative procedure.** Governs a bounded function or domain such as transcript integrity, assessment, safety, legal review, information-store mechanics, change-system mechanics, or research method. Its operational methodological requirements also conform to PM-000.

A lower layer SHALL NOT weaken, waive, or contradict a higher applicable layer without explicit delegated authority. A profile configures the methodology stack; it does not replace PM-000, PM-001, an applicable Project PM, or an applicable specialized protocol.

# 7. Source Precedence and Conflict Resolution

When applicable sources materially conflict or authority is uncertain, use the precedence in PM-001-LLM05. If precedence does not settle a consequential conflict, the LLM SHALL identify the conflicting claims and obtain the minimum human resolution required. Only the human or other explicitly authorized governing actor MAY approve a case-specific override; its scope and limitation SHALL remain recoverable.

# 8. Traceability Map from PM-001 v17

The v17 controls remain historical traceability references only. They do not define the v18 organizing structure.

| v17 control | Primary v18 destination | Secondary v18 support | Continuity note |
|---|---|---|---|
| R01 — Project Methodology Stack, Primary Activity, and Deliverable | LLM02; LC01 | INT01 | Stack, applicability, one activity/objective/deliverable, and blocking gate preserved |
| R02 — Knowledge Migration, Status, and Provenance | LLM02; LLM05 | LC03 | Migration, status, provenance, false-authority prohibition preserved |
| R03 — Human–LLM Authority Boundary | HUM03; INT01 | LC02; LC04 | Human authority, delegation, and consequential gate preserved |
| R04 — Human Attention and Review Burden | LLM01 | HUM04; INT02 | Strengthened and causally grounded |
| R05 — Working Mode and Execution Authority | LLM03 | LC02; INT01 | Modes, `EXEC`, review/non-modification, ready-work rule preserved |
| R06 — Active Context and Commitment Follow-Through | LLM02 | LC02 | Context, commitments, shorthand, completion gate preserved; v19 adds the LLM02 status record as the register's human-visible form |
| R07 — Interpretive Risk and Clarification | LLM03 | HUM01; HUM02 | Consequence-based clarification and minimum-question rule preserved |
| R08 — Material Work-Product Self Review | LLM04 | LC03 | Two-pass review, Completion Challenge, separate verification, PASS gate preserved; probabilistic/self-validation risk made explicit |
| R09 — Source Precedence and Conflict Resolution | LLM05 | §7 | Precedence and unresolved-conflict gate preserved |
| R10 — Session Startup and Project-State Recovery | LC01 | LLM02; LLM05 | Startup recovery and bounded conceptual-work exception preserved |
| R11 — Session Closure and Outcome Verification | LC05 | LC03 | Closure Pending, cumulative report, Type 1/2 decision, marker gate preserved |
| R12 — Transcript or Authoritative Conversation Record Processing | LC05 | LLM05 | Unchanged original, metadata, `pending_export`, completion gate preserved |
| R13 — Assessment, Failure Classification, and Methodology Escalation | LLM07; LC06 | — | Failure/scope classification, anti-inflation, Type 2 conditions preserved |
| R14 — Normative Development, Review, Approval, and Baseline Activation | LC06 | LLM07; HUM03 | PM-000 lifecycle, Review Brief, approval/integration/activation gates preserved |
| R15 — Authoritative Project Store, Governed Change, and External Boundary Control | LLM06; LC04 | HUM03; INT01 | Isolated change, validation, consequential authority, external boundary preserved |

# 9. Master Control Map

| ID | Primary actor / layer | Short rule | Temporal form |
|---|---|---|---|
| LLM01 | LLM | Protect human time and attention | Continuous/checkpoint |
| LLM02 | LLM | Recover and maintain project context | Mixed |
| LLM03 | LLM | Execute authorized work; clarify proportionately | Mixed |
| LLM04 | LLM | Treat LLM output as probabilistic and unverified until challenged | Event-triggered/recurring |
| LLM05 | LLM | Preserve status, provenance, and source authority | Mixed |
| LLM06 | LLM | Isolate, validate, and govern changes | Mixed |
| LLM07 | LLM | Diagnose before adding methodology | Event-triggered |
| HUM01 | Human | Establish purpose, priorities, and success conditions | Event-triggered |
| HUM02 | Human | Supply only genuinely human-unique facts/context | Event-triggered |
| HUM03 | Human | Retain judgement, accountability, and consequential authority | Continuous/checkpoint |
| HUM04 | Human | Review decisions and correct outcomes at the highest useful level | Continuous/event-triggered |
| INT01 | Interaction | Divide work and authority separately | Continuous |
| INT02 | Interaction | Use the minimum necessary human handoff | Event-triggered |
| LC01 | Lifecycle | Startup and state recovery | Event-triggered |
| LC02 | Lifecycle | Active execution and context maintenance | Continuous |
| LC03 | Lifecycle | Material review, delivery, and completion | Event-triggered |
| LC04 | Lifecycle | Governed project change | Event-triggered/mixed |
| LC05 | Lifecycle | Closure and conversation record | Event-triggered/recurring |
| LC06 | Lifecycle | Assessment and normative change | Event-triggered |

# 10. Activation, Supersession, and Withdrawal

PM-001 v19 is activated after PM-000 development and validation returned `PASS` (third round; record in `History/Reviews/PM-001-v19-Development-and-Validation-Record.md`), the reviewed candidate was frozen with its Review Brief, the human explicitly approved adoption on 2026-12-14 (D-OWN-23), merge to `main` was authorized, and the active MAI methodology baseline was updated to `MAI-METHODOLOGY-BL-2026-12-14-R8`. Post-merge verification on `main` is the final activation evidence.

Upon verified activation, PM-001 v18 is superseded and SHALL remain historical rather than active.

A material revision or withdrawal of v19 after activation SHALL follow PM-000 and PM-001-LC06.

# 11. Success Criterion

Success is high-quality, auditable Human–LLM project work in which:

- the LLM performs the maximum reliable share of authorized work;
- human time and attention are used primarily for uniquely human knowledge, judgement, preference, accountability, and authority;
- the human does not become the routine execution or verification bottleneck;
- ambiguity, generated error, context loss, source conflict, and propagation risk are actively controlled;
- project knowledge, decisions, authority, and state remain recoverable; and
- methodology grows only when evidence justifies the lasting burden it creates.
