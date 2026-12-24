# MAI Methodology Baseline

**Version:** 0.8
**Baseline ID:** `MAI-METHODOLOGY-BL-2026-12-14-R8`
**Status:** Approved and active
**Project:** MAI
**Repository:** `Drorel/MAI`
**Approval and activation authority:** Explicit human approval of the PM-001 v19 change on 2026-12-14 (D-OWN-23) and authorized integration to `main`
**Supersedes upon activation:** `MAI-METHODOLOGY-BL-2026-08-09-R7`
**Change boundary:** Activates PM-001 v19 (PM-001-LLM02 live status record) and MAI Product Operating Profile v0.5 (governing reference to v19; names the status record), updates navigation and registered artifact identities, syncs the MAI-LOC-001 v0.3 header metadata (parent methodology and profile dependency) to PM-001 v19 and Profile v0.5 without changing its obligations, and moves PM-001 v18, Profile v0.4 and baseline v0.7 to `History/` unchanged. MAI product scope and authority boundaries are unchanged.

## 1. Governing Stack

1. PM-000 v0.1.
2. PM-001 v19.
3. MAI Product Operating Profile v0.5.
4. MAI-LOC-001 v0.3.
5. WD-009 v4 subject to MAI-LOC-001.
6. EX-001 v0.4 subject to MAI-LOC-001.
7. Type 1 v0.3, Type 2 v0.3, and transcript metadata v2 subject to MAI-LOC-001.
8. PM Protocol Template v0.1.
9. MAI Methodology Ownership and Versioning Procedure v0.2.

No Project PM or Installation Operating Profile is active at this transition.

## 2. Registered Active-Artifact Integrity

The blob SHA identifies the exact active local artifact.

| Artifact | Active path | Version | Verified blob SHA |
|---|---|---:|---|
| PM-000 | `Methodology/PM/PM-000/PM-000-Operational-Methodological-Requirement-Standard_v0.1.md` | 0.1 | `ca2d8d49ddf6b9ab66d8b39a18aaf037883f88d2` |
| PM-001 | `Methodology/PM/PM-001/PM-001-Human-LLM-Project-Development-Methodology_v19-Approved.md` | 19 | `2d57d4e35d4de5e446b1a279abe15d1d8299ed27` |
| Product Operating Profile | `Methodology/Procedures & Profiles/MAI-Product-Operating-Profile_v0.5-Approved.md` | 0.5 | `9f468473fb22198e8c5b362b65dc081e722da5dc` |
| PM Protocol Template | `Methodology/Templates/PM-Protocol-Template_v0.1-Review-Candidate.md` | 0.1 | `b77db19b29af31eb93444b5bb1c0d57c95c1229a` |
| MAI-LOC-001 | `Methodology/Protocols/MAI-LOC-001-Repository-and-Persistence-Binding_v0.3-Approved.md` | 0.3 | `66ddcfd0581fe90ff0922966cad516a56c203544` |
| Ownership and versioning procedure | `Methodology/Procedures & Profiles/MAI-Methodology-Ownership-and-Versioning-Procedure_v0.2-Approved.md` | 0.2 | `c0b3be266bdc5c12ac30f6672052e93b562757f7` |
| WD-009 | `Methodology/Protocols/WD-009-Conversation-Transcript-Format_v4.md` | 4 | `2a400c12e02cb1b8a73eda4a6dbef43519f94b76` |
| EX-001 | `Methodology/Protocols/EX-001-Conversation-Assessment-and-Execution-Latency-Protocol_v0.4.md` | 0.4 | `19d42e86fe8caca49c8ef108866ab99f84ac7fd4` |
| Type 1 template | `Methodology/Templates/Type-1-Post-Closure-Assessment-Template_v0.3.md` | 0.3 | `1432d8ab94b8ff7e52651c73ba7657a8a10144e7` |
| Type 2 template | `Methodology/Templates/Type-2-Independent-Conversation-Assessment-Template_v0.3.md` | 0.3 | `8c91971177f2660ac92160e34d2a7959ace17de5` |
| Transcript metadata | `Methodology/Templates/Transcript-Metadata.template-v2.yaml` | 2 | `8d67ddf3c584bb6272541c82a7c1b864e52a5414` |

## 3. PM-001 v19 Review and Approval Evidence

| Evidence | Historical path | Identity |
|---|---|---|
| Development and validation record, with the frozen Review Candidate wording (§3) and Review Brief (§8) | `History/Reviews/PM-001-v19-Development-and-Validation-Record.md` | Git blob `5f1f4cb681bdcf8025b2743b2aefdccdac8fb669`; SHA-256 `43c210a119b52a37815753155ef9e56aae6a38d8b07f1abdee37a5926bda5375` |
| Approval and activation record | `History/Reviews/APPROVAL-PM-001-v19.md` | Git blob `15fe178f383131e9f2e5ad7eb587a3eb02c359ff` |

The active v19 artifact contains the record's §3 operative wording verbatim; its other differences from v18 are header, activation, and traceability metadata. The v18 evidence remains as registered by baseline R7 (`History/Methodology/Baselines/MAI-METHODOLOGY-BASELINE_v0.7-Approved.md`).

## 4. Product Inputs

- `README.md` — stable MAI product definition.
- `MAI-MONTH-Execution-Plan_v0.1.md` — active stage plan.
- `Development/MAI-MONTH-User-Requirements_v0.1-Approved.md` — approved requirements.
- `Development/MAI-MONTH-General-Design_v0.1-Approved.md` — approved general design.
- `Development/MAI-MONTH-Gate-1-Enforcement-Feasibility-Plan_v0.1-Approved.md` — approved Gate 1 plan.

These are product artifacts, not normative methodology merely because they are registered here.

## 5. Runtime and Persistence Bindings

- repository: `Drorel/MAI`;
- protected branch: `main`;
- active methodology: `Methodology/`;
- active product work: `Development/`;
- retained conversations: `History/Conversations/`;
- assessments: `History/Assessments/EX-001/`;
- validation evidence: `History/Assessments/EX-001/Validation/`;
- historical methodology: `History/Methodology/`;
- historical development and reviews: `History/Development/` and `History/Reviews/`;
- external provenance: `History/Provenance/`.

## 6. Supersession and Historical Disposition

Upon activation, each superseded artifact is moved without changing its content:

| Former path | Historical destination |
|---|---|
| `Methodology/PM/PM-001/PM-001-Human-LLM-Project-Development-Methodology_v18-Approved.md` | `History/Methodology/PM-001/PM-001-Human-LLM-Project-Development-Methodology_v18-Approved.md` |
| `Methodology/Procedures & Profiles/MAI-Product-Operating-Profile_v0.4-Approved.md` | `History/Methodology/Profiles/MAI-Product-Operating-Profile_v0.4-Approved.md` |
| `Methodology/MAI-METHODOLOGY-BASELINE_v0.7-Approved.md` | `History/Methodology/Baselines/MAI-METHODOLOGY-BASELINE_v0.7-Approved.md` |

## 7. Activation Gate

Activation is complete only when:

1. PM-001 v19 development, validation and approval evidence is preserved;
2. explicit human approval and merge authorization are recorded;
3. the v19 file exists at its active path with blob `2d57d4e35d4de5e446b1a279abe15d1d8299ed27`;
4. Product Operating Profile v0.5 exists and identifies PM-001 v19;
5. PM-001 v18, Product Operating Profile v0.4 and baseline v0.7 are historical rather than active;
6. `Methodology/README.md` identifies this R8 baseline and PM-001 v19;
7. no active methodology reference or MAI runtime registration still requires PM-001 v18; and
8. post-merge verification on `main` returns `PASS`.
