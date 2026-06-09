# Engineering Playbook

## Git Workflow

All production code changes must go through a pull request. Feature branches use the `feature/` or `fix/` prefix. Pull requests require at least one approval and passing CI checks before merge.

## Code Review

Reviewers focus on correctness, security, readability, observability, and tests. Large pull requests should be split when possible. Security-sensitive changes require an additional senior reviewer.

## Testing

New backend features require unit tests for core logic and API tests for critical endpoints. Bug fixes should include a regression test when practical.

## API Versioning

Public APIs use `/api/v1` style versioning. Breaking changes require migration notes, deprecation windows, and backward compatibility checks.

## Observability

Services should emit structured logs, latency metrics, error counters, and trace IDs for cross-service debugging.
