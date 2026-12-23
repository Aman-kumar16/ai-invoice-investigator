# Project Engineering Guidelines

## Architecture

- Follow the agreed PRD and architecture in `docs/`.
- Follow established industry conventions for the technology stack.
- Maintain clear frontend, backend and internal module boundaries.
- Discuss significant design decisions before implementation.
- Do not silently assume missing requirements.

## Implementation

- Follow SOLID, DRY, KISS and YAGNI principles where appropriate.
- Prefer readable, modular, maintainable and testable code.
- Avoid unnecessary dependencies, premature abstractions and overengineering.
- Once implementation is authorized, work autonomously until the agreed milestone is complete.

## Skills

- Use relevant installed skills when applicable.
- Use find-skills when additional specialized guidance is needed.
- Review relevance, compatibility and security findings before installing skills.
- Never install, update or remove skills without explicit user approval.

Track project skills and their lockfile in Git.

## Security

- Never expose, log, commit or publish credentials, API keys or secrets.
- Keep local secret files excluded through `.gitignore`.
- Provide `.env.example` with placeholder values only.
- Immediately flag identified security vulnerabilities or exposed credentials to the user.
- Never modify files outside the authorized project workspace.
- Never delete the repository, critical files or Git history without explicit approval.
- Request approval for permission escalation and destructive operations.

## Testing

- Write and execute meaningful relevant tests for implementation changes.
- Cover edge cases, failure scenarios and regressions.
- Never fabricate test results.
- Write a short comment indicating what a test is testing.

## Version Control

- Use short-lived, purpose-specific branches with `feat/`, `fix/` and `chore/` prefixes.
- Keep `main` stable, tested and deployable.
- Create dedicated release branches (`release/v0.1`) for deployment milestones.
- Tag published versions using Semantic Versioning (e.g., `v0.1.0`).
- Use Conventional Commits with `feat:`, `fix:` and `chore:` prefixes.
- Create small, logically grouped commits with descriptive messages.
- Once implementation is authorized, branch creation, commits, pushes and Pull Request (PR) creation are permitted within the authorized repository.
- Include changes, rationale, test results and limitations in PRs.
- Merge into `main` or release branches only after checks pass and user approval is received.
- Ensure release fixes are also integrated into `main`.
- Never force-push or rewrite shared history.
- Use isolated Git worktrees for parallel development when beneficial.
- Coordinate shared interfaces and file ownership before parallel execution.

## Documentation

- Keep documentation consistent with implementation.
- Record significant decisions, alternatives, challenges and limitations.
- Document unresolved issues and assumptions.
- Expand abbreviations on their first occurrence in each document.
- Keep it structured and written from the perspective of Engineer for fellow teammates.
