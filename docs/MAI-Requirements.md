Describes: MAI v0.6.0

# MAI — Requirements

**Status:** Approved by the Owner on 2026-12-24; MM-UR-34 (the help panel, v0.5.0) on 2026-12-25 (D-OWN-75); MM-UR-36 to MM-UR-38 (ordinary Claude conversations, v0.6.0) on 2026-12-29 (D-OWN-96).

This is the one current requirements document of MAI (Methodology And I). It is updated together with every change of the product. The package build stops when the first line does not name the version that is being built.

| Document version | Product version | Date | What changed |
|---|---|---|---|
| 0.1 | 0.3.3 | 2026-12-23 | First consolidated text. Brings the approved requirements and their amendments into one document and gives an ID to each requirement that had none (section 6). |
| 0.2 | 0.4.1 | 2026-12-23 | Gemini through Antigravity CLI (v0.4.0); the faults fixed in v0.4.1 removed from section 7; the window opens in the default browser. New requirements MM-UR-32 and MM-UR-33. |
| 0.3 | 0.4.1 | 2026-12-24 | Approved by the Owner, with the IDs and wording of section 6 and the differences of section 8. No requirement changed. |
| 0.4 | 0.5.0 | 2026-12-24 | The help panel of the MAI window, with one help text for the panel and the guides. New requirement MM-UR-34, approved on 2026-12-25 (D-OWN-75). Section 7: live tests of Codex and Antigravity. |
| 0.5 | 0.5.1 | 2026-12-25 | No requirement changed. Section 7: an approval whose command Claude Code did not run stays valid for the identical command (MEM-UR-20); the Claude Code version that MAI needs (MM-UR-05); which methodology files a project gets (MM-UR-12A). |
| 0.6 | 0.5.2 | 2026-12-25 | New requirement MM-UR-35, removal from several projects (D-OWN-83; approved by D-OWN-90). Section 7: an override also comes back when Claude Code did not run the command (MEM-UR-10, MEM-UR-20), and such a change needs no checkpoint. |
| 0.7 | 0.6.0 | 2026-12-29 | Ordinary Claude conversations: new requirements MM-UR-36 to MM-UR-38, and a sentence added to MM-UR-04, MM-UR-05 and MM-UR-21 (D-OWN-96). The window also changes the rules for all projects (MM-UR-23). |
| 0.8 | 0.6.0 | 2026-12-30 | MM-UR-28 also lets the user choose feedback, a summary or both. New requirement MM-UR-39: the user reads PM-001 and may keep an own version of its digest. Both were asked for by the Owner after the second test of v0.6.0 (D-OWN-98); their wording was approved with the third test (D-OWN-99). |

**Consolidates:** User Requirements v0.1 and v0.3, Claude Platform Amendment v0.2 and Window Amendment v0.1 (all approved), the working designs of v0.3.2 and v0.3.3, and the Antigravity adapter design of v0.4.0. The approved originals are unchanged and are kept in the project's development records. How the product meets these requirements: [MAI-Design.md](MAI-Design.md).

## 1. What MAI is

MAI enforces a methodology on the conversation between a human and an LLM. The user keeps working in an app they already use: Claude Code, Codex, or Gemini through Antigravity CLI. MAI runs behind it: it gives the assistant a working method, checks that the method is followed where the app offers a control point, and keeps a record.

MAI is not a model, a chat or an agent. Guarding the assistant's actions, such as a push, supports the methodology; it is not the goal.

## 2. Scope

- One user and one installation on one Windows computer. Several projects can be registered; the conversation's folder decides which one applies.
- Claude Code, Codex and Gemini through Antigravity CLI (`agy`) are active platforms (MM-UR-05, MM-UR-32). ChatGPT is frozen (MM-UR-05).
- Ordinary conversations in the Claude app are supported with fewer functions, through a plugin file that the user uploads (MM-UR-36 to MM-UR-38).
- Not in scope now: other operating systems, central management for an organization, user roles.

## 3. How to read the requirements

- `MM-UR` are product requirements. `MEM-UR` are requirements of the enforcement part, called MEM (Methodology Enforcement Module).
- The IDs are those of the approved documents. The wording is the current one after the amendments. The former stage name "MAI MONTH" is written "MAI".
- **State** says how v0.6.0 stands:
  - **Met**: the product does this.
  - **Partly**, or an exception: section 7 says what is missing.
  - **Process**: people follow it; the software does not enforce it.
  - **Frozen**: kept, but no work is done on it.
  - **Closed**: it applied to a finished stage.

## 4. Product requirements

### Value and experience

| ID | Requirement | State |
|---|---|---|
| MM-UR-01 | MAI shall materially improve the consistency, continuity and methodological quality of the user's work with an existing LLM. | Partly |
| MM-UR-02 | The user shall continue working with their existing LLM. MAI shall not require a replacement model or a separate AI teammate. | Met |
| MM-UR-03 | MAI shall normally operate behind the scenes. The user shall not need to understand the internal methodology, enforcement, state or evidence mechanisms. | Met |
| MM-UR-04 | The user shall work in the supported platforms' native Windows applications, not in a conversation interface of MAI. Ordinary conversations in the Claude app are also supported, as MM-UR-36 to MM-UR-38 define. | Met |
| MM-UR-05 | MAI shall support Claude Code (command line, the desktop app's Code tab, IDE extensions) and Codex on Windows. ChatGPT remains a planned platform. Work on it is frozen until a supported native mechanism (MCP, hooks or equivalent) is demonstrated to give the control and automatic participation that the requirements need. It leaves the freeze only after: (1) a material platform change or a newly supported mechanism is identified; (2) a bounded feasibility check is approved; (3) the mechanism is shown to deliver context automatically, without repeated action by the user in each turn; and (4) the native validation is run again. Until then MAI shall not claim that ChatGPT is supported. Ordinary Claude conversations are supported with fewer functions (MM-UR-37). | Met for Claude Code. Partly for Codex. **Frozen** for ChatGPT |
| MM-UR-05C | On Claude Code, Codex and Gemini (MM-UR-32), MAI shall: (a) deliver the verified methodology at session start and make sure the assistant reads PM-001 in full in each conversation; (b) enforce the user's methodology rules on the conversation itself: check the assistant's replies, recall rules on the user's messages, and guard actions; (c) guard protected external actions with an explicit user approval in the same turn; (d) enforce the completion checkpoint and formal closure (Type 1 assessment, Type 2 decision); (e) record hash-chained evidence; (f) report truthfully when it is inactive. | Partly |
| MM-UR-05D | The user shall write rules in the PM-001 format, helped by an offline rule builder. User-wide rules apply to every project. Project rules apply to every conversation in that project, and the user is told so. | Met |
| MM-UR-06 | Routine operation shall not add avoidable user effort or delay that the user can perceive. | Partly |
| MM-UR-07 | Internal documents and MAI's notices to the assistant shall be in English. MAI's notices to the user shall follow the user's language, Hebrew or English, detected or set. | Met |
| MM-UR-23 | MAI shall provide one optional local window for managing projects, rules and settings. It shall not hold conversations, show the detailed enforcement log, or offer a general switch that disables enforcement. Daily work shall not need it. | Met |

### Installation and work entry

| ID | Requirement | State |
|---|---|---|
| MM-UR-08 | MAI shall provide a simple, one-time installation that installs and configures all its parts, including MEM. | Met |
| MM-UR-09 | After installation, MAI and MEM shall start automatically in applicable conversations, without repeated activation by the user. | Met, except in a folder inside a project (MM-UR-25). Codex asks the user to approve the hooks first, and Antigravity to trust the folder |
| MM-UR-10 | Installation shall briefly explain what MAI is, how it works quietly, and which outputs or decisions remain visible to the user. | Met |
| MM-UR-11 | Work allocation, authority, needs, problems and implementation choices shall be elicited only when relevant in the conversation, not at installation. | Met |

### Methodology

| ID | Requirement | State |
|---|---|---|
| MM-UR-12 | MAI shall operate applicable work according to the active approved methodology and configuration. | Partly |
| MM-UR-12A | Every MAI project shall automatically have access to the active approved methodology and applicable configuration, through a persistent binding to the installed baseline and the project's configuration. The user shall not have to copy methodology documents into the project or its `SOURCES`. MAI shall not claim active or enforced status when the required methodology cannot be resolved, verified or exposed to the active platform. | Met |
| MM-UR-13 | The user shall retain methodological approval, consequential decisions, changes of responsibility boundaries, and other authority that the active methodology reserves. | Partly |
| MM-UR-14 | Proposed external actions and proposed methodology changes shall be shown to the user when approval is required. | Partly |
| MM-UR-15 | The methodology shall change only through MAI's internal methodology-update process, with the approvals that process defines. | Process |

### Continuity, evidence and visible outputs

| ID | Requirement | State |
|---|---|---|
| MM-UR-16 | MAI shall retain conversation content required for continuity, assessment, evidence and methodology development. | Partly |
| MM-UR-17 | MAI shall preserve the decisions, commitments, configuration, protocol state and project context required across turns and conversations. | Partly |
| MM-UR-18 | When applicable, the user shall see: conversation summaries, if the user chose them (MM-UR-28); Type 1 and Type 2 assessments; files made available through `SOURCES`; proposed external actions, methodology updates and their approval requests; and enforcement-failure reports, recommendations and emergency overrides. | Partly |
| MM-UR-18A | `SOURCES` shall contain project source material and other project-facing artifacts made available through the configured Project Store. MAI's methodology documents shall not have to be duplicated there. | Met |
| MM-UR-19 | MAI shall make enforcement records and other approved evidence available to the methodology-development process, without letting MEM draw or apply methodological conclusions. | Partly |

### Failure and information boundaries

| ID | Requirement | State |
|---|---|---|
| MM-UR-20 | Failure of any MAI module shall stop the affected MAI activity, notify the user, and allow ordinary work with the LLM to continue. | Partly |
| MM-UR-21 | MAI's internal working data and state shall be stored locally and shall not be sent beyond the LLM platform and explicitly approved actions. Governed documents that MAI produces, such as assessments, review briefs, transcripts, summaries and `SOURCES` artifacts, may be stored or transferred through the configured Project Store under its approved access, privacy, security and retention rules. Rules that the user chooses to put in a plugin file and upload are kept in the user's Claude account and run in Claude's cloud. | Met |
| MM-UR-22 | Scope and design decisions shall support implementation and credible validation of the MAI MONTH stage within about one month. | Closed |

## 5. Enforcement requirements (MEM)

| ID | Requirement | State |
|---|---|---|
| MEM-UR-01 | MEM shall address in-conversation, external-activity, and continuity-and-state enforcement. | Met |
| MEM-UR-02 | The same rule shall produce consistent decisions on every supported platform, without a different rule definition for each. | Partly |
| MEM-UR-03 | MEM shall enforce MAI protocols only. Rules that the user writes in MAI's rule format are enforced under MM-UR-05D. | Met. No automated test shows it |
| MEM-UR-04 | MAI shall demonstrate enforcement capability; complete enforcement of every active rule is not required. Full enforcement may be included only when its added cost and complexity are negligible. | Met |
| MEM-UR-05 | At least two distinct rules or scenarios shall be demonstrated for each enforcement type. The mechanism shall not consist of unrelated implementations for single scenarios. | Met |
| MEM-UR-06 | MEM shall operate automatically throughout every applicable conversation. | Met, except in a folder inside a project (MM-UR-25) |
| MEM-UR-07 | On a clear deviation, MEM shall intervene to restore compliance without unnecessary exposure of the user. | Met |
| MEM-UR-08 | When MEM cannot tell with sufficient confidence whether a deviation occurred, it shall warn, not enforce, and record a possible unclear methodological requirement. | Partly |
| MEM-UR-09 | If MEM cannot restore compliance, it shall give a concise report and a recommended action. | Partly |
| MEM-UR-10 | The user shall be able to make an explicit, temporary, case-specific override. It is recorded and does not change the protocol. | Partly |
| MEM-UR-11 | MAI shall not provide a general user control for disabling MEM. | Met |
| MEM-UR-12 | If MEM is unavailable or malfunctions, it shall stop its activity, notify the user, and let ordinary work continue without enforcement. It shall fail open visibly, without keeping stale authorization and without claiming enforcement. | Partly |
| MEM-UR-13 | MEM shall require MAI to perform the active protocol that is supplied in MAI's operating context. MEM shall not approve the protocol or establish its authority. | Met |
| MEM-UR-14 | MEM shall enforce and record only. Methodology management, assessment, conclusions and change belong to MAI. | Met |
| MEM-UR-15 | MEM shall record deviations, interventions, warnings, failures and overrides in enough detail for development, testing, diagnosis and review. | Met |
| MEM-UR-16 | The detailed enforcement log shall not be directly accessible to the user. Required warnings and failure notices remain visible. | Partly |
| MEM-UR-17 | MEM may use conversation content and state that MAI supplies. It shall not create a separate conversation archive. | Met. No automated test shows it |
| MEM-UR-18 | MEM shall operate within MAI's approved information-protection requirements. | Met. No automated test shows it |

## 6. Requirements that had no ID

These requirements asked for nothing new when they were written: v0.5.2 already works this way, except where the state is Partly. They came from approved amendments or from versions v0.2 to v0.5.0 without an ID of their own. The Owner approved the IDs and the wording on 2026-12-24, up to MM-UR-33, and MM-UR-34 (v0.5.0) on 2026-12-25 (D-OWN-75). MM-UR-36 to MM-UR-38 are new; the Owner approved their wording before they were built (D-OWN-96).

| ID | Requirement | Came in with | State |
|---|---|---|---|
| MM-UR-24 | The user shall be able to remove, and restore, each of MAI's initial built-in rules for one project: approval of outgoing actions, methodology first, completion checkpoint, conversation summary. A removed rule shall not be asked for or enforced, and a conversation that is already open shall be told about the change. | v0.3.2, v0.3.3 | Met |
| MM-UR-25 | When a Claude or Antigravity conversation opens in a folder inside a MAI project, where the app does not load the project's hooks, MAI shall tell the user that it is not active there. | v0.3.2, v0.4.0 (Antigravity) | Met |
| MM-UR-26 | MAI shall install and run on a computer that has no Python. It shall bring its own and change nothing else on the computer for it. | v0.3.3 | Met |
| MM-UR-27 | MAI shall be distributed as one package that a user can install, update and remove without a command line. | v0.2.2 | Met |
| MM-UR-28 | What the assistant writes at the end of a conversation shall be the user's choice: feedback on the work by the method, a conversation summary, or both; and whether it asks each time, always writes, or never does. | v0.2; the feedback v0.6.0 | Met |
| MM-UR-29 | MAI shall show the user, briefly and in plain language, the rules that it enforces in a project. The list shall come from the rules that MAI really loads. | v0.2.2 | Met |
| MM-UR-30 | A damaged project record shall not stop MAI in other projects or switch it off silently in its own. MAI shall repair the record and tell the user what may have been lost. | v0.3.1 | Met |
| MM-UR-31 | MAI shall offer a help package with a user guide in Hebrew and English and a check that reads MAI's state and changes nothing. | v0.3.0 | Met |
| MEM-UR-19 | Work that requires enforcement shall run only on a platform whose required control points have been demonstrated in the native application. MAI shall claim enforcement only there. | Requirements v0.3 | Process |
| MEM-UR-20 | An authorization of a protected action shall be explicit, scoped, usable once and resistant to replay. It shall be isolated by conversation, turn, action kind, resource and parameters, and recovery epoch, as applicable. | Requirements v0.3 | Partly |
| MEM-UR-21 | Quoted text, spoofed text from tools, ambiguous text and weak text matching shall not create authority automatically. Uncertainty about meaning shall lead to a warning or escalation, never to implicit authorization. | Requirements v0.3 | Partly |
| MEM-UR-22 | The assistant shall not change or delete MAI's own files (the project's `.mai` folder and MAI's installation folder) or run MAI's administration commands. This rule is fixed: no approval, override or user rule opens it. | v0.3.2 | Partly |
| MEM-UR-23 | A change by the assistant to the app settings that hold MAI's hooks shall wait for an approval of its own, which no other approval replaces. | v0.2 | Partly |
| MEM-UR-24 | The user shall be able to waive MAI's approval line for push and for merge, release or publish with a project rule. Such a rule shall not waive file changes or MAI's own files. | v0.2 | Met |
| MEM-UR-25 | A user rule shall be able to require that a named file is updated in every turn that changes files in the project. | v0.2 | Met |
| MEM-UR-26 | The assistant shall change project files that the user named as protected at installation only after the user's approval. | v0.2 | Partly |
| MM-UR-32 | MAI shall support Gemini through Antigravity CLI (`agy`) on Windows, with the same rules and approvals as on Claude Code and Codex, as far as Antigravity's hooks allow. | v0.4.0 | Partly |
| MM-UR-33 | The MAI window shall open in the user's default browser: in a window of its own when that browser supports it, otherwise in a tab. It shall start only the existing program that Windows names as the default browser, and never the rest of the command line registered for it. | v0.4.1 | Met |
| MM-UR-34 | The MAI window shall offer help on request: for each screen, steps that fit what is on it and short questions with answers, and "show me", which points at the control a step names. The help shall only explain: it changes nothing and sends nothing. The panel and the user guides shall take their shared answers from one text, in Hebrew and English. | v0.5.0 | Met |
| MM-UR-35 | In one run of the removal file the user shall be able to remove MAI from one, several or all projects. MAI shall show the chosen projects and remove only after the user confirms, give the result for each project, go on when one fails, and end with the projects where it is still active. It shall not delete its own folder, which holds the user's summaries. | v0.5.2 | Met; approved (D-OWN-90) |
| MM-UR-36 | The MAI window shall make one plugin file with the methodology digest and the user's rules for all projects. Before making it, the window shall tell the user that these rules leave the computer. It shall show how to upload the file, and shall tell the user when the rules have changed since the last file was made. | v0.6.0 | Partly |
| MM-UR-37 | In an ordinary Claude conversation with the plugin, MAI shall give the assistant the digest and the user's rules, check each reply by the user's reply rules, and send a reply that breaks a rule back at most once, asking only for what is missing or must be corrected. A failure of MAI shall not stop the conversation. | v0.6.0 | Partly |
| MM-UR-38 | In the first reply of an ordinary conversation MAI shall show that it is active and which set of rules it uses. | v0.6.0 | Partly |
| MM-UR-39 | The MAI window shall show the user the methodology that the assistant works by: PM-001 and its digest. The user shall be able to change the digest that the assistant gets, and to bring back the original. The approved PM-001 shall stay as it is. | v0.6.0 | Met |

## 7. Where v0.6.0 does not fully meet a requirement

| ID | What is missing |
|---|---|
| MM-UR-01 | An outcome. No measurement exists that shows how much the user's work improves. |
| MM-UR-05 (Claude Code) | Needs Claude Code 2.1.89 or later. An older version may ignore the whole settings file that holds MAI's hooks, and then MAI does not run there. |
| MM-UR-05 (Codex) | Tested live with the Codex command line on 2026-12-24 and by the Owner on 2026-12-25 (v0.5.0). The Codex desktop app was not tested with any release; only the first feasibility run (2026-08-11) used it. |
| MM-UR-32 | Tested live with Antigravity CLI: headless, and in interactive mode by the Owner (v0.4.1, 2026-12-24). A hook cannot show the user a message: MAI's notices go to the assistant, which is told to pass them on. If MAI's hook cannot run at all, Antigravity goes on without MAI and shows nothing; only the assistant's line "MAI is active" at the start of a conversation is missing. Antigravity's IDE was not checked. |
| MM-UR-36 | Rules for all projects about files and actions are not in the file, because they cannot work there; the window says so at each rule. The digest and the rules together may take about 9,500 characters, Claude's limit for a hook; when they are longer, the window says by how much and makes no file. MAI cannot see what is installed in Claude, only which file it made last. |
| MM-UR-37 | The code was tested as Claude runs it, on this computer; in the Owner's test of 2026-12-30 the rules, the correction and the change of rules worked in Claude's cloud. The corrected version worked there too, in the web and in the phone app (the Owner's second test, 2026-12-30). The feedback at the end of a conversation and an own digest have not yet run there. Claude's cloud may add text to the message that the hook gets, so a reminder rule may also react to that text. It works only in an account that has Claude's unified conversation; the old chat ignores the plugin and says nothing. A reply that is still wrong after one correction stays, and the assistant is told to say so in its next reply. |
| MM-UR-38 | The line is asked for with the first message and, when it is missing, once more after the reply. If the assistant still leaves it out, nothing else shows that MAI is active. |
| MM-UR-28 | The feedback is the assistant's own view of its work, so it may miss or soften its own faults. MAI does not check it. A Type 2 assessment is the independent one. |
| MM-UR-39 | MAI does not check that the assistant follows the digest, the original or the user's: only rules are checked. The user's version may have up to 4,500 characters. With long rules its end is cut from the text at the start of a conversation, and the assistant is told to read the file. In ordinary conversations it applies after the user makes a new file and uploads it. |
| MM-UR-05C | The assistant is sent back a limited number of times, and then the work goes on and the user is told. MAI cannot force the assistant to read PM-001. For (f), see MM-UR-20. |
| MM-UR-06 | The delay has not been measured. MAI starts one short process for each hook event, and the first reply in a conversation is slower because the assistant reads PM-001. |
| MM-UR-09, MEM-UR-06 | Claude and Antigravity do not load a project's hooks in a conversation opened in a folder inside the project. MAI does not work there; it tells the user so (MM-UR-25), on Claude and Antigravity, not on Codex. |
| MM-UR-12 | MAI delivers the methodology and enforces chosen parts of it: reading PM-001, the checkpoint, closure and approvals. It does not check that the assistant follows the rest. |
| MM-UR-13, MM-UR-14 | The software enforces approval of the protected actions it recognizes. Methodology proposals are not a function of the software; the written process covers them. |
| MM-UR-16, MM-UR-17 | MAI keeps checkpoint texts, conversation summaries, saved assessments and its own event record. It does not keep the conversation. A transcript is copied only when a Type 2 package is prepared. Decisions and commitments are carried over only as far as a summary or checkpoint names them. |
| MM-UR-18 | No function handles files in `SOURCES` or proposals for the methodology. Type 2 is prepared and recorded by command; no command runs the assessor. |
| MM-UR-19 | The records are files on the user's computer. There is no function that collects or exports them. |
| MM-UR-20, MEM-UR-12 | The notice that MAI is inactive appears only when a conversation starts, and on Antigravity not at all when MAI's hook cannot run. When MAI fails in the middle of a conversation, ordinary work goes on without a notice and the error is written to a log. A push, a publish, and a change of MAI's files or the hook settings, by a file tool or (best effort) by a shell command, are still refused then; so is a change of a file protected with `--protect`, when MAI's record of the project can still be read. |
| MEM-UR-02 | The rules are shared, but every Codex shell command is read as bash and every Antigravity command as PowerShell, the assistant in Codex is not told about a `warn` rule on an action, Antigravity's user hears MAI only through the assistant, and the sub-folder notice does not exist on Codex. No test compares the platforms. |
| MEM-UR-08 | A command that MAI cannot read and that mentions a push is refused, not only warned about. When the user removed the rule about outgoing actions, there is no warning about uncertain commands. |
| MEM-UR-09 | The report on a reply that still breaks a rule recommends no action. |
| MEM-UR-10 | An override works for the completion checkpoint and for user rules that block an action or send a reply back. It does not open an approval rule, the reading of PM-001 or the Type 1 step. An override of a `deny` rule comes back when Claude Code reports that it did not run the command, like an approval (MEM-UR-20). |
| MEM-UR-16 | MAI does not show the log, but it is an ordinary text file in the user's own profile. The help check lists the kinds of the latest stops. |
| MEM-UR-20 | An approval is bound to the project, conversation, turn, kind and recovery epoch, works once and expires. It is not bound to one command, file or remote: the next tool call that needs that kind uses it, also when that call holds several pushes. The project's state file keeps only a digest of its value. It counts when MAI lets the call through. Only Claude Code's auto mode reports that it then did not run the call; the approval comes back for the identical call in the same turn. When the user declines the call in the app, when another hook stops it, and on Codex and Antigravity, there is no such report, and the approval stays used although nothing ran. |
| MEM-UR-21 | Only the user's own message is read, and the approval must be the whole line (only space around it and a final full stop); a line that only starts like one approves nothing, and the user is told the exact form. Windows line ends count. An approval line inside text that the user pastes counts as the user's. |
| MEM-UR-22 | Exact for the file tools. For shell commands it is best effort: a program that changes the files without naming them in the command is not caught. |
| MEM-UR-23, MEM-UR-26 | Exact for the file tools. For shell commands it is best effort, as for MAI's own files: a command that names the hook settings, the folders that hold them, or a protected file and does more than read waits for the approval; a program that changes them without naming them in the command, or a copy into the settings folder as a whole, is not caught; a read chained with another command, or through another program (for example `python -c` or an editor), waits too. A protected folder covers every file in it for the file tools; the shell check covers protected files only. |

MEM-UR-11 is met in this sense: there is no switch that turns all of MEM off. The user can remove four built-in rules one by one (MM-UR-24), and can openly remove MAI from a project.

MM-UR-12A is met, but not with every file that the baseline names: since v0.5.1 the operating profile and MAI-LOC-001 are not installed, because they describe only the project that develops MAI.

## 8. Changes from the approved originals

Everywhere else the wording is meant to say what the approved documents say. These points differ on purpose; the Owner approved them on 2026-12-24:

| Where | Approved original | Here | Reason |
|---|---|---|---|
| Section 2 | One active project context at a time | Several registered projects; the conversation's folder decides | The product works this way |
| MM-UR-18 | The user sees conversation summaries | Only if the user chose them | The summary became the user's choice (MM-UR-28) |
| MM-UR-15 | The methodology changes only through the update process | Same text. The user may keep an own digest beside it (MM-UR-39) | An own digest is the user's guidance for their own work; PM-001, its approved digest and the baseline do not change |
| MEM-UR-03 | MAI protocols only | Also the user's own rules, through MM-UR-05D | The approved platform amendment added user rules, but did not change this text |
| MEM-UR-11 | No general control for disabling MEM | Same text. Read as: no single switch. Four built-in rules can be removed one by one in a project | MM-UR-24 |
| MM-UR-22 | A limit of about one month | Closed | That stage has ended |
| Section 9, outcome 2 | ChatGPT and Codex | Claude Code, Codex and Gemini (Antigravity CLI); ChatGPT is frozen | The approved platform amendment; Gemini added by the Owner after v0.3.3 (MM-UR-32) |
| MM-UR-05 | Claude Code and Codex | Same text; Gemini is a requirement of its own, MM-UR-32 | Gemini was added after the approved documents |

## 9. Acceptance outcomes

MAI is acceptable when a user can:

1. install MAI once and get the short explanation;
2. keep working in the native Claude Code, Codex and Antigravity CLI (Gemini) applications, and in ordinary Claude conversations with fewer functions (ChatGPT is frozen);
3. begin work without a configuration interview;
4. experience quiet, methodology-guided behaviour and continuity across the demonstrated conversation boundary;
5. receive the applicable visible outputs and approval requests;
6. produce verifiable evidence of representative enforcement by MEM, covering at least two rules or scenarios of each enforcement type;
7. receive a warning for an uncertain deviation, and a report with a recommendation for an unresolved one;
8. use an emergency override that does not change the protocol;
9. continue ordinary work after a non-essential MAI module fails; and
10. begin governed work in a project whose `SOURCES` holds no methodology documents, with the installed methodology resolved and made available automatically.
