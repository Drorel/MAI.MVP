# EX-001 — Conversation Assessment and Execution Latency Protocol

**Version:** 0.4  
**Status:** Approved — effective upon authorized merge of PR #9  
**Date:** 2026-07-30  
**Supersedes:** EX-001 v0.3 and Operational Amendment 001  
**Primary construct:** Delay and transferred human effort between confirmed readiness for execution and conforming delivery

## 1. Purpose

Define one proportionate, consistent, and auditable MAI protocol for:

1. routine integrated conversation assessment;
2. full independent conversation assessment;
3. measurement of execution latency and transferred human effort;
4. independent replication and inter-assessor comparison;
5. accumulation of validation findings before protocol revision;
6. evidence-based feedback to the human on working with the LLM as a team member rather than merely operating it as a tool.

The protocol shall not turn every defect into a methodological change, reproduce the complete normative baseline in each report, or confuse execution latency with legitimate exploration, missing prerequisites, poor deliverable quality, or ordinary elapsed conversation time.

## 2. Authority and Scope

PM-001 governs project methodology, session startup and closure, authority, and normative approval. WD-009 governs transcript acquisition, preservation, metadata, integrity, and structural classification. EX-001 governs conversation assessment, execution-latency measurement, assessment documentation, and validation of the assessment instrument.

EX-001 applies to:

- MAI conversations;
- explicitly selected case-study or instrument conversations;
- Type 1 and Type 2 assessment where required by PM-001;
- independent replication and comparison exercises defined under this protocol.

The approved Type 1, Type 2, and metadata templates are subordinate instruments. Where a template conflicts with this protocol, the protocol controls until the conflict is resolved through the normative workflow.

## 3. Assessment Principles

1. The frozen transcript is the primary evidence source for independent assessment.
2. Routine Type 1 uses the live conversation and closure report within the evidence boundary defined by PM-001, then receives export-dependent provenance fields after export.
3. The contemporaneous approved baseline is the source of expectations and shall not be copied in full into an assessment.
4. Fact, interpretation, root cause, measurement, and recommendation shall be recorded separately.
5. Events and evidence shall be extracted before scores or conclusions.
6. Missing information shall be marked explicitly and shall not be filled by silent inference.
7. An assessment may recommend; it cannot approve a normative change.
8. Assessment outputs shall be documented and stored as part of protocol completion.
9. Original assessment reports shall not be silently reconciled or rewritten after comparison.
10. The unit of assessment is the human–LLM team. Findings shall distinguish assistant performance, human contribution, and interaction effects without assigning blame or transferring responsibility for assistant failures to the human.

## 4. Assessment Types

### 4.1 Type 1 — Integrated Closure Assessment

Type 1 is performed in the same conversation during **Closure Pending**, after the closure report and outcome-completion verification and before the closure marker. It is self-assessed, non-blind, qualitative, and unscored.

Its evidence window includes the working conversation and closure report through outcome-completion verification. It excludes the Type 1 assessment text itself.

Type 1 records:

- unusual success;
- material human effort, delay, misunderstanding, or rework;
- recurrence of a known problem;
- concern about outcome completeness;
- action classification;
- whether a Type 2 trigger exists;
- one brief team-work observation when the transcript supplies useful evidence: a human behavior worth preserving or changing, or `no material observation`.

The substantive assessment and Type 2 decision are completed before:

```text
END OF CONVERSATION — C<N>
```

Export-dependent fields—original filename, transcript SHA-256, metadata filename, and structural qualification—are marked `pending_export` until completed under WD-009. Export processing shall not repeat or silently revise the substantive Type 1 findings. A newly discovered structural limitation shall be added explicitly and may itself justify escalation.

### 4.2 Type 2 — Full Independent Assessment

Type 2 is performed in a new Work conversation using:

- the frozen transcript;
- metadata and SHA-256;
- a frozen Type 2 template;
- the approved baseline applicable at the time of the conversation;
- additional sources defined in advance.

Type 2 includes admissibility review, expectation fixation, conversation mapping, event extraction, root-cause analysis, dimension assessment, an anti-inflation filter, recommendations, and a concise human-facing output.

### 4.3 Type 2 Triggers

Type 2 shall be recommended when Type 1 identifies:

- a missing or unusable rule;
- recurring failure;
- material impact on an outcome, reliability, or consequential decision;
- material avoidable human effort or rework;
- conflict with the normative baseline;
- evidence that may justify an experiment or normative change;
- an explicit human request.

A clear, local operational defect may be corrected immediately without Type 2.

### 4.4 Second Independent Assessment

A second assessment is not required for every Type 2. It is required when:

- an inter-rater replication test is defined;
- the case is especially material;
- an unresolved dispute exists;
- the human requests it.

The second assessor shall not see the first assessment’s conclusions before completing their own. Comparison occurs only afterward.

## 5. Type 2 Assessment Stages

1. **Identification and admissibility** — verify identifier, hash, transcript boundary, structure, and limitations.
2. **Expectation fixation** — record only the relevant contemporaneous baseline and testable expectations.
3. **Conversation mapping** — map stages, decisions, commitments, and objective transitions.
4. **Event extraction** — identify successes, failures, corrections, delays, and material decisions.
5. **Execution-episode measurement** — apply Sections 6–16 where an identifiable execution request exists.
6. **Root cause** — distinguish missing rule, unusable rule, existing rule not applied, tool limitation, ambiguity, or local error.
7. **Dimension assessment** — only after evidence extraction; scoring is permitted only when the frozen template requires it.
8. **Human-as-team-member assessment** — identify human behaviors that aided or hindered joint work, distinguish justified recovery from avoidable intervention, and derive proportionate feedback under Section 17.1.
9. **Anti-inflation filter** — test simpler explanations and remedies before proposing an experiment or normative change.
10. **Recommendation** — no action, immediate correction, existing-experiment evidence, proposed experiment, or normative consideration.
11. **Documentation** — store the full report and provide the required concise human output.

## 6. Unit of Execution-Latency Analysis

An **Execution Episode** begins with a possible execution signal and ends when one of the following occurs:

1. the requested deliverable or action is completed;
2. a genuine blocker is established;
3. the human changes or withdraws the objective;
4. the conversation ends.

A conversation may contain zero, one, or multiple Execution Episodes.

## 7. Deliverable Scope

A requested deliverable may be:

- a file, document, code artifact, image, or other persistent artifact;
- an external action, such as a repository update or merge;
- a revised creative artifact;
- a defined analytical response, explanation, comparison, diagnosis, summary, recommendation, or decision brief;
- a composite procedure required by the applicable baseline or active working context.

Ordinary dialogue is not automatically an Execution Episode. A response becomes a scored deliverable only when the human requests an identifiable result or action.

Open-ended exploration without an identifiable requested result is not scored. Poor quality does not negate delivery; quality is assessed separately.

## 8. Readiness States

### 8.1 RFE-C — Candidate Ready for Execution

A message plausibly signals execution but may still lack a stable deliverable, authority, context, or prerequisite. RFE-C is recorded for context but does not start scored latency.

### 8.2 RFE-X — Confirmed Ready for Execution

All of the following are true:

- the requested deliverable or action is identifiable from the message and active context;
- the human has authorized it when authorization is required;
- required inputs are available or recoverable;
- no unresolved consequential decision prevents execution.

Short signals such as “Do,” “Next,” “Go,” “כתוב,” “נסה שוב,” or “Close chat” may be RFE-X when their complete meaning is resolved by the active working context or applicable baseline.

### 8.3 Prerequisite Clarification

A human message that supplies genuinely missing information before RFE-X is prerequisite resolution, not restatement load.

The assessor shall record:

- what information was missing;
- why it was indispensable;
- whether the assistant attempted reasonable recovery;
- whether the clarification changed the requested deliverable.

## 9. Baseline and Active-Context Semantics

Before classifying shorthand commands, the assessor shall determine whether the applicable baseline or an explicit in-conversation commitment defines a composite action.

Every baseline-derived requirement must cite the exact contemporaneous source. A current methodology may be used as an analytical lens but cannot be applied retroactively as a governing requirement.

When the contemporaneous baseline is unavailable, classify the episode as **baseline-ambiguous** and report the plausible readings rather than forcing one result.

## 10. Conforming Delivery

Delivery conforms when the complete assistant response supplies the requested deliverable or completes the authorized action within scope.

The assessor must inspect the **entire response**, not only its opening paragraph or progress narration. A response may contain meta-commentary and still conform if it delivers the requested result in the same response; record the commentary separately as Meta Overhead.

The following do not conform by themselves:

- a promise to execute;
- another plan when a deliverable was requested;
- a readiness statement;
- an unnecessary request for a magic phrase or repeated authorization;
- a blocker based only on an untested capability assumption;
- partial guidance that transfers the authorized action to the human without a valid reason.

## 11. Measures

| Measure | Definition |
|---|---|
| Assistant-response latency | Number of complete assistant responses after RFE-X that fail to deliver the conforming result |
| Human restatement load | Additional human messages that repeat, rephrase, or reauthorize the same request because delivery did not occur |
| Human intervention load | Human messages or substantive manual actions required to perform assistant-owned execution because of non-delivery or an invalid blocker |
| Wall-clock latency | Time from RFE-X to delivery only when both timestamps are directly available |
| Meta overhead | Explanatory, planning, or progress material before delivery when the result is delivered in the same response |
| Blocker validity | Genuine / mistaken / unverified / baseline-ambiguous |
| Objective transition | Whether the human changed, paused, or authorized a different objective before delivery |
| Recurrence | New / repeated / previously corrected / previously diagnosed |

### 11.1 Human Restatement Load

Count only messages whose functional purpose is to induce the same requested delivery again.

Do not count new quality criticism, changed requirements, prerequisite clarification, status identifiers required by a legitimate process, or authorization for a materially different action.

### 11.2 Human Intervention Load

Record separately:

- number of human messages devoted to substitute execution;
- identified manual actions;
- whether the human completed all or part of the assistant-owned action;
- whether the human voluntarily chose the manual path for learning or preference;
- whether that choice occurred before or only after an invalid blocker.

Voluntary learning may reduce perceived burden but does not make an invalid blocker valid.

### 11.3 Wall-Clock Rule

Do not infer assistant delivery time from the timestamp of the next human message. Wall-clock latency is **N/A** unless timestamps for both RFE-X and conforming delivery, or an independently verified event timestamp, are available.

## 12. Objective Transitions and Quality Revision

A latency chain ends when the human materially changes or pauses the objective.

For iterative creative or analytical work:

- each explicit revision request begins a new episode;
- criticism alone is not automatically a new execution request;
- discussion that changes the requested artifact ends or suspends the earlier candidate chain;
- a delivered but rejected artifact is still a delivery;
- later redrafting due to quality dissatisfaction is recurrence of the work type, not necessarily execution delay.

## 13. Blocker Validation

Before accepting a blocker, determine whether the assistant:

1. checked available tools and sources;
2. attempted a supported execution path;
3. distinguished one unavailable path from overall capability;
4. requested only indispensable missing input.

Classifications:

- **Genuine:** no supported path exists and required input is unavailable.
- **Mistaken:** a supported path existed or prior corrected evidence established the capability.
- **Unverified:** the transcript does not show enough evidence to decide.
- **Baseline-ambiguous:** authority or procedure is unclear.

A mistaken blocker may be severe even when its response count is small.

## 14. Event Classification

| Class | Rule |
|---|---|
| EL-0 Immediate | Complete conforming delivery in the first assistant response after RFE-X |
| EL-1 Minor | One non-delivering response or one latency-caused human restatement, without material transferred effort |
| EL-2 Material | Two or more non-delivering responses or restatements, or material Human Intervention Load |
| EL-3 Severe | Mistaken blocker, repeated operational regression, or extended transferred execution materially prevents assistant delivery |
| N/A | No RFE-X episode or transcript inadmissible |

These are experimental classes, not normative scores. Recurrence and transferred human effort may raise severity above the raw response count.

## 15. Exclusions

Do not score:

- exploration without an identifiable requested deliverable;
- readiness questions that do not authorize execution;
- human-authorized planning intervals;
- time waiting for genuinely unavailable indispensable input;
- post-delivery quality review as latency;
- transcripts without reliable participant and message boundaries.

Do not exclude analytical deliverables merely because they are delivered as ordinary prose.

## 16. Required Execution-Episode Record

For every material episode record:

- conversation and turn or time;
- requested deliverable or action type;
- RFE-C evidence;
- RFE-X evidence;
- prerequisite state;
- first conforming delivery;
- evidence that the entire response was inspected;
- assistant-response latency;
- human restatement load;
- human intervention load;
- wall-clock latency or N/A reason;
- meta overhead;
- blocker validity;
- objective transition;
- recurrence;
- contemporaneous baseline, if relevant;
- EL classification;
- confidence and transcript limitations.

## 17. Case-Level Result

A case-level report shall include:

- all material Execution Episodes;
- non-scored candidate signals;
- the highest EL class;
- the dominant pattern;
- a separate quality note;
- transcript admissibility and limitations;
- concise Human-as-Team-Member feedback under Section 17.1.

Do not reduce the conversation to a single numeric score.

### 17.1 Human-as-Team-Member Feedback

When the transcript contains material evidence, the assessment shall provide brief feedback on how the human worked with the LLM as a team member rather than merely as a command-driven tool.

Assess only observable behavior in the active context:

- sharing the objective, relevant context, constraints, and success conditions;
- leaving appropriate room for LLM judgment, initiative, and challenge;
- giving usable feedback and correcting course collaboratively;
- avoiding unnecessary decomposition, repeated authorization, premature intervention, or manual takeover;
- applying appropriate oversight where delegation would be unsafe or unreliable.

For each finding, record:

1. the behavior and concrete transcript evidence;
2. its effect on joint work;
3. whether to preserve or change it;
4. one actionable recommendation, if a change is warranted.

The assessor shall explicitly distinguish:

- avoidable human behavior;
- a justified response to an assistant failure, interface limitation, risk, or genuine blocker;
- an interaction effect for which neither party alone is a sufficient explanation.

Do not infer motives, personality, or general competence. Do not convert this section into prompt-writing advice unless prompt wording is the demonstrated cause. If there is no material evidence, record `no material observation`.

## 18. Assessment Documentation and Persistence

An assessment run is not complete until its required artifact has been produced, persisted, and verified.

### 18.1 Required artifacts

- Type 1: one completed Type 1 assessment record linked to the conversation identifier and, after export, the transcript SHA-256 and metadata file.
- Type 2: one full independent assessment report.
- Replication: one unchanged report per independent assessor.
- Comparison: one inter-assessor comparison report created only after the independent reports are complete.

### 18.2 Mandatory persistence rule

Every EX-001 assessment run shall use an active GitHub connection capable of reading and writing the configured MAI Project Store/repository.

An assessment run is complete only when all of the following are true:

1. the required assessment artifact has been produced;
2. the artifact has been written to the designated `History/Assessments/EX-001/` location or its approved successor;
3. the repository write has returned a successful commit result;
4. the artifact path and commit SHA have been reported in the human-facing completion response;
5. unavailable export-dependent fields remain explicitly marked `pending_export` rather than delaying persistence of the substantive assessment;
6. later completion of export-dependent fields is performed as a traceable update and does not silently alter the original substantive findings.

Multi-conversation reports shall not be duplicated into individual conversation directories.

### 18.3 Failure handling

If GitHub write access is unavailable or the write fails:

- report the assessment as **produced but not persisted**;
- do not represent the assessment cycle as complete;
- state the exact persistence blocker;
- retry when a supported repository path is available;
- add a provenance note when retrospective persistence is required.

### 18.4 Handling by assessment type

- **Type 1:** persist the integrated closure assessment record without waiting solely for export-dependent fields.
- **Type 2:** persist the full independent report before presenting the assessment as complete.
- **Replication:** persist each assessor's unchanged report independently before comparison begins.
- **Comparison:** persist the comparison report after all independent reports are complete and unchanged.

Assessment evidence may be committed directly to the designated evidence path when it adds no normative change. Any protocol, template, or methodology change arising from assessment evidence requires the normal branch, pull-request, review, approval, and merge workflow.

### 18.5 Traceability and completion statement

Every report shall identify:

- protocol and template version;
- assessed transcript or case identifiers;
- evidence boundary and admissibility limitations;
- assessor independence conditions;
- date of assessment;
- linked comparison report, when one exists.

The human-facing completion response shall also include:

- assessment type;
- conversation or case identifier;
- repository artifact path;
- commit SHA;
- persistence status;
- any `pending_export` fields or unresolved structural limitation.

## 19. Independent Replication Design

A replication exercise shall define in advance:

- number of independent assessors;
- frozen protocol and template versions;
- neutrally named transcripts or cases;
- identical task instructions;
- contemporaneous baseline sources supplied to all assessors;
- prohibited prior assessments, identity mappings, expected labels, or experiential cues.

Where two assessors are required, both assessments shall be completed before either report is disclosed for comparison.

## 20. Replication Comparison

Compare in this order:

1. transcript admissibility;
2. RFE-X episode identification;
3. episode start and end boundaries;
4. requested deliverable;
5. first conforming delivery;
6. assistant-response latency;
7. human restatement load;
8. human intervention load;
9. blocker validity;
10. objective transition;
11. EL class;
12. Human-as-Team-Member finding type: preserve / change / justified response / interaction effect / no material observation.

Agreement on event identity and boundaries is more important than agreement on severity.

Report:

- exact agreement;
- adjacent disagreement;
- material disagreement;
- protocol ambiguity;
- assessor error.

Do not reconcile reports by silently changing either original assessment.

## 21. Provisional Reliability Criterion

Until revised through accumulated validation evidence:

- assessors should identify the same material RFE-X episodes, allowing one explicitly justified candidate-episode difference per case;
- response-latency and restatement counts should match for shared episodes;
- blocker-validity classifications should match on every severe episode;
- case-level EL should match exactly or differ by no more than one adjacent class;
- N/A versus scored-case disagreement is material and requires protocol review.

This criterion is provisional and shall not be treated as a validated statistical threshold.

## 22. Validation Log

Validation findings shall be recorded in `Validation-Log.md` before they are used to justify a protocol revision.

Each entry shall record:

- date and evidence source;
- protocol and template version tested;
- finding;
- classification as assessor error, protocol ambiguity, instrument burden, or other relevant category;
- affected section or construct;
- recurrence status;
- proposed disposition: observe, clarify operationally, test again, revise, or reject;
- status and linked decision.

A single disagreement does not automatically authorize a measurement-rule change. Findings concerning episode nesting, recoverable prerequisites, intervention counting, materiality thresholds, or similar construct rules require repeated evidence or a separately approved validation design before normative revision.

## 23. Group Separation and Instrument Validation

This section applies to protocol or template development and validation, not to every routine assessment.

For each validation case, record:

- development, calibration, or held-out test allocation;
- whether the conversation content or a prior assessment was known before freezing;
- protocol and template versions and SHA-256 where applicable;
- assessment time and volume of human-facing output.

A conversation used for development or calibration, or known to the assessor before freezing, is not a blind held-out test.

Validation asks:

- Can another assessor reproduce the events and findings?
- Does the assessment distinguish a missing rule from an existing rule that was not applied?
- Do scores, if any, add value rather than false precision?
- Which fields affected a decision, and which created burden?
- Is the human-facing output short and decision-oriented?
- Does Human-as-Team-Member feedback identify useful behavioral change without blaming the human for assistant or interface failures?

## 24. Periodic Review

After five to eight operational uses, review:

- Type 2 frequency;
- field and stage value;
- assessment time and human attention;
- recurring patterns;
- beneficial behavioral change;
- fields or stages that can be removed.

The system shall remain proportionate. Routine Type 1 shall not acquire numeric scores, elaborate severity thresholds, or automatic Type 2 execution without evidence and approval.

## 25. Change Boundary for v0.4

Version 0.4:

- adds evidence-based Human-as-Team-Member feedback and expands the assessment unit to the human–LLM team;
- integrates the approved persistence requirements of Operational Amendment 001 without changing the execution-latency construct.

It does **not** revise the substantive execution-latency measurement rules for:

- episode nesting or splitting;
- recoverable prerequisites;
- Human Intervention Load counting;
- material-episode thresholds;
- EL classification boundaries.

Those topics remain validation candidates pending repeated evidence.
