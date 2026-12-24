# WD-009 — MAI Conversation Transcript Preservation and Metadata

**Version:** 4  
**Status:** Approved — effective upon authorized merge  
**Project:** MAI  
**Supersedes after approval:** WD-009 v3 adaptation

# Purpose

Define how MAI conversation transcripts are acquired, preserved, identified, structurally classified, and linked to assessments.

Transcripts are research evidence and Project Memory. They do not replace the normative baseline, closure report, or assessment.

# Authority Boundary

WD-009 governs transcript provenance and integrity. PM-001 governs session startup and closure, including the timing of Type 1. EX-001 governs Type 1 and Type 2 analysis.

# Original Export

After the conversation cutoff, the human exports and retains the original transcript unchanged and supplies it for inspection.

The assistant shall:

- read but not modify or resave the original;
- compute SHA-256 over the supplied bytes;
- validate the available structure;
- create metadata from the approved template;
- complete the export-dependent identification and integrity fields in the Type 1 record produced during closure.

The assistant shall not claim that it retained the original export. Export processing shall not silently revise the substantive Type 1 findings. Any structural limitation discovered after export shall be recorded explicitly and escalated when it affects assessment reliability.

# Source Boundaries

The preserved conversation ends at:

```text
END OF CONVERSATION — C<N>
```

The Type 1 evidence window ends immediately before the Type 1 assessment begins. It includes the working conversation, closure report, and outcome-completion verification, but not the Type 1 text itself. The Type 1 assessment and closure marker remain part of the preserved conversation export.

Messages after the closure marker are administrative processing. They shall not be added to the preserved transcript or assessed as part of that conversation.

# Conversation Identity and Filenames

Use one conversation identifier across artifacts.

- original export retained by human: filename may remain exporter-supplied;
- metadata: `C<N>-Metadata.yaml`;
- Type 1 assessment: `C<N>-Type-1-Assessment.md`;
- Type 2 assessment, when performed: `C<N>-Type-2-Assessment-v<version>.md`;
- normalized reading edition, when needed: `C<N>-Normalized-Reading-Edition.md`.

Historic filenames may be retained. Derivatives must remain distinguishable from the original.

# Metadata

Metadata shall record, where available:

- conversation identifier and date;
- source platform and environment;
- export date, method, exporter version, and original filename;
- SHA-256 and human retention of the unchanged original;
- natural start and end;
- participant roles and chronology;
- timestamps;
- attachments, links, tool actions, and results;
- branches, regenerations, duplicates, suspected truncation, and alignment;
- structural classification and notes;
- linked Type 1 and Type 2 assessment filenames.

Unavailable values shall be marked `unknown`, not inferred silently.

# Structural Classification

Use one:

- `adequate_for_full_assessment`;
- `adequate_with_qualifications`;
- `adequate_for_partial_assessment`;
- `not_adequate`.

Structural validation assesses provenance, sequence, ordering, role attribution, continuity, duplication or regeneration, and available independent evidence. Logical continuity alone does not prove completeness.

# Normalized Reading Edition

A normalized reading edition is optional and derivative. It may improve readability but shall:

- preserve original wording and order;
- label inferred roles, identifiers, or boundaries;
- disclose documented corrections and uncertainty;
- reference the original filename and SHA-256;
- never replace or modify the original.

# Storage

MAI stores assistant-created metadata and assessments in the configured Project Store's designated conversation evidence directory. Original exports remain human-retained unless a later approved policy explicitly changes this rule.

# Validation Result

The assistant shall report:

- original filename;
- SHA-256;
- structural classification and limitations;
- metadata filename;
- completed Type 1 record filename and any required Type 2 assessment.

# Non-Goals

WD-009 does not define project methodology, closure content, assessment criteria, scoring, experiment findings, or normative approval.
