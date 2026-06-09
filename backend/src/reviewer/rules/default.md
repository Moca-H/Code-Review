# Default Review Rules

These rules apply when no project-specific `.reviewer/rules.md` is found.

## Security (critical)

- Never store secrets in code (API keys, passwords, tokens). Use environment variables or a secret manager.
- SQL queries must use parameterized statements, not string concatenation / f-strings.
- Don't trust user input. Validate and sanitize at trust boundaries.
- Avoid `eval`, `exec`, `pickle.loads`, and similar dynamic execution on untrusted data.
- Comparing passwords / tokens must use constant-time comparison.

## Bugs (warning → critical)

- Off-by-one in loops and slicing.
- Silent `except:` or `except Exception: pass` blocks hide failures.
- Resource cleanup (files / connections / locks) should use `with` or `try/finally`.
- Async code: missing `await`, blocking calls in async context.
- Mutable default arguments (`def f(x=[])`).

## Code Quality (warning)

- Functions over 50 lines or doing more than one thing.
- Magic numbers and strings should be named constants.
- Dead code, unused imports, commented-out blocks should be removed.
- Duplicate logic across the diff suggests an extraction is warranted.

## Style (info)

- Variable names should be descriptive (avoid `x`, `tmp`, `data` unless context is obvious).
- Prefer early returns over deep nesting.
- Match the project's existing conventions (indent, quote style, etc.).
