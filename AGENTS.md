# Agent Operations

This repository is designed for autonomous, AI-assisted development with a CI-enforced
merge gate and asynchronous human review. Agents must keep every change isolated from
`main` and preserve the fail-closed project principles.

## Review model (solo maintainer)

GitHub rejects self-review, so branch protection requires **zero approving reviews**;
the merge gate is the full list of required status checks (unittest matrix, ruff, mypy,
build+twine, audit golden path) plus `enforce_admins`, no force push, and no deletions.
The maintainer reviews merged code asynchronously on `main` and reverts via a follow-up
PR when needed. Releases remain human-only.

## Required workflow

1. Start from `origin/main` on a `feature/<name>`, `fix/<name>`, or `docs/<name>` branch.
2. Read the issue acceptance criteria and existing tests before editing.
3. Add or update a focused unit test for every behavior change.
4. Implement the smallest complete change.
5. Run local verification before opening a PR.
6. Open a PR targeting `origin/main`. Merge (squash) only after every required status
   check is green; never commit or push to `main` directly, and never merge with a red
   or pending check.

## Required verification

```bash
python -m unittest discover -s tests -v
ruff check .
ruff format --check .
mypy
python -m build
python -m twine check dist/*
```

Do not claim completion while any required check is failing.

## Forbidden operations

- Direct commit or push to `main`
- Force push or branch deletion
- Release, package publication, or production deployment
- Runtime dependency changes
- Secret or credential creation
- Changing branch protection or CI policy without explicit authorization
- Network calls that execute real payments or modify external resources
- Deleting files outside the task's explicit scope

## Fail-closed stopping rules

Stop and request human review if:

- a required check fails and cannot be reproduced or corrected safely
- security, policy, or branch-protection behavior is ambiguous
- the change may break API compatibility
- an implementation requires a runtime dependency
- audit or budget invariants cannot be verified
