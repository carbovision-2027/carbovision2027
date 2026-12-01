---
name: carbovision-quality-assurance
description: Plan and perform proportionate CARBOVISION validation across Python calculations, public-data pipelines, Streamlit workflows, scientific claims, accessibility, and CI.
---

# CARBOVISION Quality Assurance

## Activate when

Use this skill for regression planning, release readiness, test changes, data-pipeline verification, a Streamlit interaction change, or a report about application correctness.

## Current project test surface

- Run the existing suite with `python -m pytest`.
- Tests cover data loading, cleaning, metrics, simulation, allocation, territory scoring, scenario comparison, historical-panel diagnostics, deterministic copilot tools, imports, and PDF generation under `tests/`.
- There is no checked-in Playwright test configuration or test runner. The official `playwright` skill provides CLI browser automation; inspect its runtime requirements before use.
- `.github/workflows/import-official-datasets.yml` downloads public files and can commit data with write permission. Treat dataset refreshes and that workflow as explicit operations.

## Workflow

1. Map each requirement or claim to an observable check. Distinguish calculations, data coverage, UI behavior, and deployment or CI behavior.
2. Read the affected implementation and existing tests. Reuse the current pure functions and synthetic fixtures where possible.
3. Choose the narrowest meaningful checks: unit tests for deterministic rules, data-contract checks for schemas and joins, PDF parsing/rendering checks for report changes, and a local Streamlit or browser smoke check for UI behavior.
4. Validate scientific invariants: source provenance, date and geography alignment, missingness, units, sample coverage, and interpretation limits.
5. For charts and maps, check title, units, denominator, geographic level, missing-value treatment, readable text, color meaning, and caveats at the rendered size.
6. For CI failures, use `gh-fix-ci` to inspect GitHub Actions checks. Verify a log snippet against the exact failing job because the bundled helper can read a combined run log.
7. Report commands and outcomes. Separate checks that ran from checks that were unavailable or skipped.

## Scientific and technical constraints

- Keep current tests independent of remote datasets except for tests that explicitly exercise checked-in real data.
- Use synthetic fixtures with known expected values for calculations. Never alter real observations just to make a test pass.
- A passing test suite establishes only the behaviors it covers. It does not validate representativeness, forecast validity, causal claims, or policy suitability.
- Preserve explicit missing values, vintage differences, and the sampled nature of the historical fuel panel in validation and UI output.
- Avoid tests that match generated prose or headings without asserting meaningful behavior.
- Do not invoke dataset import or any workflow that writes or pushes data unless the user requested that operation.

## Testing requirements

- Run `python -m pytest` after changes to runtime logic, schemas, models, simulations, or tests.
- Add regression coverage for every new deterministic calculation and its edge cases.
- For Streamlit behavior changes, start the app and verify the changed path with the relevant control. Use browser automation only when its dependencies and target are available.
- For data imports, validate schemas, row counts, uniqueness, geography joins, missingness, and source provenance before adopting generated files.
- For documentation-only changes, check links and file references affected by the edit; run the full suite when the user explicitly asks for it.

## Common mistakes

- Treating all checks as equivalent evidence for a scientific claim.
- Running a broad data refresh when a pure test is sufficient.
- Reporting a UI or browser check that was never performed.
- Using an aggregate statistic to imply individual eligibility.
- Copying logs or generated datasets into the repository during diagnosis.

## Definition of done

Every material requirement has a proportionate check, relevant existing tests pass, scientific limitations remain visible, unavailable checks are named, no unrequested dataset or CI side effect occurred, and the final report is reproducible.

## References

Use the four current test files, `pytest.ini`, `.github/workflows/import-official-datasets.yml`, and the affected implementation modules as the test contract.
