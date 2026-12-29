# Sources and provenance

This skill is a small-fit adaptation composed only from two MIT-licensed skills; no original methodology was added. Cached sources:

- `Jeffallan/claude-skills` @ `2a775921812cc1621a104c29adc2a72d0d243b9d`
  - `plugin/skills/the-fool/SKILL.md`
  - `plugin/skills/the-fool/references/*.md` (copied untouched into `references/`)
  - cached at `.reference/claude-skills/`; license copied as `LICENSE-the-fool`
- `obra/superpowers` @ `522986dabe61efd8bee711a6ffe30df679cf6195`
  - `skills/writing-plans/SKILL.md`
  - cached at `.reference/superpowers/`; license copied as `LICENSE-superpowers`

## Taken from `the-fool`

- Intro / purpose
- `When to Use This Skill`
- `Core Workflow` steps 1, 3, 4, 5
- `5 Reasoning Modes` table
- `Reference Guide`
- `Constraints` (`MUST DO` / `MUST NOT DO`, adapted only for mode selection)
- `Output Templates` and final-output list
- `Knowledge Reference`
- All six reference files copied untouched

## Omitted / adapted from `the-fool`

- Mandatory `AskUserQuestion` two-step mode-selection UI and step 2: replaced with the source skill's own "You choose" branch using `references/mode-selection-guide.md`.
- "Output mode selection as plain text when `AskUserQuestion` can provide structured options" constraint (tool-specific).
- Unused business/vendor wording remains only where copied in the source's generic `When to Use` / mode guide; no new business content added.

## Taken from `writing-plans`

- `Overview` principle (omitting "TDD. Frequent commits." and "Announce at start")
- `Scope Check`
- `File Structure`
- `Task Right-Sizing`
- `Step Granularity` (omitting the final `Commit` step)
- `What a Step Contains`
- `Plan Document Header` concepts and `Review Focus`
- `Self-Review` all five checks

## Omitted / adapted from `writing-plans`

- "Announce at start", worktree context, `docs/superpowers/plans/` save path
- `Execution Handoff` and superpowers `subagent-driven-development` / `executing-plans` references
- TDD code-sample block and direct `git add` / `git commit` step
- `Tech Stack` header field
- Plan location mapped to existing repo files per approved project mapping: stage plan in `.opencode/project_plan.md`, active phase in `.opencode/progress/phase_contract.md` + role ToDo files; verification uses existing repo commands/harness; no new plan/progress files.

## Additions

- User-approved routing restriction: Orchestrator may load this skill only on explicit user command or explicit user permission.
- Approved project mapping lines above.
- No additions from research papers were needed.
