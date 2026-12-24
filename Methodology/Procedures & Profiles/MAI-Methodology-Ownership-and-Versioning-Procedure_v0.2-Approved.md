# MAI — Methodology Ownership and Versioning Procedure

**Version:** 0.2
**Status:** Approved and active
**Supersedes upon activation:** MAI Methodology Ownership and Versioning Procedure v0.1
**Purpose:** Maintain MAI-owned methodology and product state in the stable MAI repository while preserving external sources and historical product stages.
**Approval authority:** Explicit human approval on 2026-08-06

## 1. Ownership Boundary

MAI owns its active methodology baseline, profiles, local protocols and revisions, templates, assessments, development and validation evidence, approvals, runtime configuration, and implementation. All are developed and versioned in `Drorel/MAI`.

External sources have no automatic authority over MAI. MAI SHALL NOT write back to an external source or adopt later external state without explicit human approval.

## 2. Artifact Layers

MAI distinguishes PM-000, PM-001, the Product Operating Profile, optional Installation Operating Profiles, optional Project PMs, specialized protocols, product software and runtime configuration, historical MAI stages, and external-source provenance. Profiles contain configuration and SHALL NOT hide or waive operational controls.

## 3. Source Adoption

An adopted external artifact SHALL retain recoverable source repository, commit, path, version/status, content identity, disposition, local role, and activation authority. Adoption by reference creates no continuing upstream dependency.

## 4. Local Revision

Every new or materially revised operational methodological requirement SHALL be classified, placed in the narrowest correct artifact, developed and validated under PM-000, separately verified, frozen with its review material, explicitly approved, and activated only through authorized repository change. A Project PM is created only for independently project-specific operational controls.

## 5. Versioning and Status

- Material local change creates a new MAI-controlled version.
- Profiles and installation configuration use their own revisions without changing PM versions.
- Product-software releases, product stages, and methodology versions remain independent.
- Relocation without governed content change does not itself create a new methodology version.
- Presence in the repository does not establish approval or authority.
- Superseded product stages and review records move to their configured historical locations without rewriting their substantive history.

## 6. Active and Historical Product Stages

The stable project identity is `MAI`. Names such as MAI WEEK and MAI MONTH identify bounded product stages. A later stage SHALL NOT silently rewrite the scope, status, evidence, or identifiers of an earlier stage. The active Product Operating Profile and baseline identify the current stage and active artifacts.

## 7. Runtime Rule

The product runtime SHALL load only the approved baseline, Product Operating Profile, applicable installation or project configuration, applicable PMs and specialized protocols, and registered runtime configuration. It SHALL NOT discover authority by scanning historical or provenance directories.

## 8. External-Source Freeze

A retained external-source freeze point is provenance only and has no automatic authority over MAI. Reopening or considering later external state is a new external-source assessment and requires explicit human decision.

## 9. Activation

This procedure becomes active only through explicit human approval, authorized integration, and inclusion in the active MAI methodology baseline.
