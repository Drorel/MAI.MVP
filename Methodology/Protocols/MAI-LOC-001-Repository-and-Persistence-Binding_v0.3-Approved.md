# MAI-LOC-001 — Repository and Persistence Binding Protocol

**Version:** 0.3
**Protocol scope:** Specialized
**Status:** Approved and active
**Applicability:** MAI use of adopted source-origin protocols containing external project, repository, or persistence bindings
**Design standard:** PM-000 v0.1
**Parent methodology:** PM-001 v19
**Normative dependencies:** MAI Product Operating Profile v0.5 and the activating MAI methodology baseline
**Control namespace:** MAI-LOC-001-Rxx
**Supersedes upon activation:** MAI-LOC-001 v0.2
**Approval authority:** Explicit human approval on 2026-08-06

## 1. Purpose and Boundary

Bind adopted generic controls to the stable MAI project, repository, and persistence locations without carrying external project authority or changing substantive protocol obligations.

## 2. Operational Controls

### MAI-LOC-001-R01 — Project, Repository, and Writable-Path Binding

**Temporal form:** Continuous.
**Trigger:** An adopted protocol refers to an external project, repository, persistence target, or source-history path while applied to MAI.
**Obligation:** The actor SHALL bind the governed project to `MAI`, repository to `Drorel/MAI`, and protected branch to `main`. Generated or modified MAI artifacts SHALL use writable locations identified by the active profile or baseline. The actor SHALL NOT modify an external-source repository, `History/Provenance/`, or an immutable adopted file.
**Evidence and continuing compliance:** Active baseline plus the repository path or commit containing the artifact.
**Verification and gate:** Before write, completion, or repository-identity claim, verify the target repository and path. Mismatch, uncertainty, or protected destination blocks the action or claim.
**Failure response:** Stop, preserve the work product, correct the destination, and reverify.
**Exception and traceability:** Only explicit human authorization may select another repository or location; its scope and destination remain recoverable. No exception permits altered content to retain immutable status.

### MAI-LOC-001-R02 — Local Conversation, Assessment, and Enforcement Persistence

**Temporal form:** Event-triggered.
**Trigger:** An active protocol or MAI MONTH runtime obligation requires retained conversation, assessment, validation, or enforcement evidence.
**Obligation:** The actor SHALL use the active profile's local bindings. Unless replaced there, defaults are `History/Conversations/`, `History/Assessments/EX-001/`, and `History/Assessments/EX-001/Validation/`; runtime enforcement records use the implementation-defined local state location registered by MAI MONTH. Original exports remain unchanged.
**Evidence and completion:** Verified local artifact or an explicitly permitted pending state.
**Verification and gate:** Persistence SHALL NOT be claimed complete until the artifact exists at the configured destination and the result is verified.
**Failure response:** Report failure, preserve the artifact for retry, retain accurate pending status, and do not claim completion.
**Exception and traceability:** An approved profile may replace paths; the profile version and replacement remain recoverable.

### MAI-LOC-001-R03 — Adopted-File Immutability

**Temporal form:** Mixed.
**Trigger:** An immutable adopted file is loaded, copied, relocated, interpreted, or proposed for change.
**Obligation:** Each adopted file SHALL remain byte-identical to its registered source blob. Material change SHALL create a distinct MAI-controlled version with provenance, review, approval, and activation. Local bindings SHALL NOT be inserted into an adopted file.
**Evidence and continuing compliance:** Baseline manifest, source/local hashes, and absence of modified adopted content.
**Verification and gate:** Activation, relocation completion, and integrity claims are blocked unless hashes match or an approved replacement is registered.
**Failure response:** Recover the approved source, correct the state, reverify, and inspect downstream reliance.
**Exception:** No exception permits altered content to retain immutable-adopted status.

## 3. Control Map

| ID | Control | Temporal form |
|---|---|---|
| MAI-LOC-001-R01 | Project, Repository, and Writable-Path Binding | Continuous |
| MAI-LOC-001-R02 | Local Conversation, Assessment, and Enforcement Persistence | Event-triggered |
| MAI-LOC-001-R03 | Adopted-File Immutability | Mixed |

## 4. Activation

This protocol becomes active only through explicit human approval, authorized integration, and inclusion in the active MAI methodology baseline.
