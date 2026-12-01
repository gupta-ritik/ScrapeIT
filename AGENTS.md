# Repository instructions
Read MASTER_PROMPT.md, PRD.md, ARCHITECTURE.md and TASKS.md first; consult topical docs for each change. User instructions take precedence. Inspect git status and preserve existing edits. Never force-push or commit secrets. Keep changes scoped and reviewable.

## Engineering rules
Python typed modules, Pydantic boundary validation, async I/O with bounded concurrency; TypeScript strict mode. Use request-scoped state, structured errors, parameterized queries, migrations, Decimal money, UTC timestamps and explicit currency. Keep provider logic separate from core business rules. Prefer deterministic logic before ML. Never mix variants or fabricate live prices. Provider access must be approved and documented. No bypassing access controls.

## Verification
Run relevant lint/typecheck/unit/integration/build commands; discover actual package scripts before use. Tests must default to offline fixtures, no real retailer calls in CI. Update TASKS.md only after evidence. Report skipped tests and blockers. Never claim success merely because code was generated.

## Skills
Use matching .agents/skills/*/SKILL.md for domain workflows. Do not assume a skill is automatically loaded: explicitly read it when relevant.
