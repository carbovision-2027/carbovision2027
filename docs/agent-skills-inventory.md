# Agent Skills Environment Audit

Audit date: 2026-11-30

## Repository baseline

The initial checkout was clean on branch main at 631908ad6043c7c04965290d63b39ee8482db717. It had no root AGENTS.md and no .agents/skills/ directory. The application is a Python/Streamlit/Plotly project with four pytest modules, public CSV/GeoJSON data, and documented import and data-card files. The source code and datasets were not changed for this environment setup.

The project-scoped Codex location is .agents/skills/. OpenAI's Codex guidance documents this location for repo-local skills and the progressive-disclosure pattern used by SKILL.md metadata. See [OpenAI's repo-local skill guidance](https://developers.openai.com/blog/skills-agents-sdk).

## External skills installed

All 12 installed bundles are under .agents/skills/. Source commits were pinned during installation and the upstream license was retained in each bundle where the license lived at repository root.

| Skill | Purpose | Upstream revision and license | Compatibility notes |
|---|---|---|---|
| geopandas | GeoPandas vector analysis, CRS, joins, validation, and I/O | K-Dense 4c84072e38c381581b8217a314211d24cc20a4d3, MIT | GeoPandas, Shapely, and PyProj are absent; only use when needed. |
| exploratory-data-analysis | Bounded local profiling, missingness, leakage, sensitivity, and report scaffolds | K-Dense 4c84072e38c381581b8217a314211d24cc20a4d3, MIT | CSV profiling works with the installed pandas; specialized formats may need optional packages. |
| statistical-analysis | Statistical test selection, assumptions, effects, power, reporting | K-Dense 4c84072e38c381581b8217a314211d24cc20a4d3, MIT | Its documented stack targets Pingouin 0.7.0, SciPy 1.18.1, statsmodels 0.15.0, and a separate Python 3.12 environment. Current SciPy is 1.18.0 and statsmodels is 0.14.6; Pingouin and that isolated environment are absent. |
| scikit-learn | Machine-learning pipelines, preprocessing, evaluation, and clustering | K-Dense 4c84072e38c381581b8217a314211d24cc20a4d3, MIT | Environment has 1.9.0; the skill targets 1.9.1. Package is not declared in requirements.txt. |
| statsmodels | Regression, GLM, discrete models, diagnostics, and time series | K-Dense 4c84072e38c381581b8217a314211d24cc20a4d3, MIT | Environment has 0.14.6; the skill targets 0.15.0. Package is not declared in requirements.txt. |
| scientific-visualization | Truthful, accessible scientific figures using Matplotlib, Seaborn, or Plotly | K-Dense 4c84072e38c381581b8217a314211d24cc20a4d3, MIT | Matplotlib and Pillow are present; Kaleido is absent, so static Plotly export may need additional local tooling. |
| scientific-writing | Evidence-led scientific reports, claim/source checks, and disclosure | K-Dense 4c84072e38c381581b8217a314211d24cc20a4d3, MIT | Bundled local CLI guidance requires Python 3.11+; current Python is 3.14.6. |
| scientific-critical-thinking | Appraise evidence, bias, confounding, and interpretation | K-Dense 4c84072e38c381581b8217a314211d24cc20a4d3, MIT | Analytical guidance is local. Optional OpenRouter figure workflows are not configured or used. |
| developing-with-streamlit | Streamlit UI, state, layout, custom components, performance, and version-matched docs | Streamlit c69a265613f17cdd69d42e6f67b704214178fae5, Apache-2.0 | Upstream archived this repository on 2026-07-23 because the meta-skill moved into Streamlit. Its bundled discovery flow needs Streamlit 1.57+; environment is 1.67.0 but requirements.txt allows 1.50+. On older installs, follow the documented full-docs fallback. |
| ui-ux-pro-max | Searchable UI/UX, accessibility, interaction, and design-system guidance | UI UX Pro Max 8dcc92c1970fa40d204dcdcce42bda9862371501, MIT | Local data and scripts are included. Its 23 stack catalogs do not include Streamlit; use for design reasoning and the Streamlit skill for implementation details. |
| playwright | Browser navigation, screenshots, form flows, and UI debugging via CLI | OpenAI 49f948faa9258a0c61caceaf225e179651397431, Apache-2.0 | Node, npm, npx, and Bash are present. The bundled wrapper uses npx --yes to download and execute the current @playwright/cli package; inspect and pin the package before invoking it. No project Playwright config or npm dependency was added. |
| gh-fix-ci | Read and summarize failing GitHub Actions checks | OpenAI 49f948faa9258a0c61caceaf225e179651397431, Apache-2.0 | GitHub CLI is installed. Auth state was not inspected. A local note was added because this revision's helper initially fetches combined workflow logs; verify every snippet against the exact failed job. |

Pinned source links:

- [K-Dense scientific-agent-skills at 4c84072](https://github.com/K-Dense-AI/scientific-agent-skills/tree/4c84072e38c381581b8217a314211d24cc20a4d3/skills)
- [Streamlit developing-with-streamlit at c69a265](https://github.com/streamlit/agent-skills/tree/c69a265613f17cdd69d42e6f67b704214178fae5/developing-with-streamlit)
- [UI/UX Pro Max at 8dcc92c](https://github.com/nextlevelbuilder/ui-ux-pro-max-skill/tree/8dcc92c1970fa40d204dcdcce42bda9862371501/.claude/skills/ui-ux-pro-max)
- [OpenAI skills at 49f948f](https://github.com/openai/skills/tree/49f948faa9258a0c61caceaf225e179651397431/skills/.curated)

The official pdf:pdf skill was already installed in the host runtime at C:/Users/hamza/.codex/plugins/cache/openai-primary-runtime/pdf/26.1123.11515/skills/pdf/SKILL.md, so no duplicate project skill was added. It covers PDF generation and visual review. See the implementation-phase update below for the ReportLab installation and current render-tool limits.

## Project-specific skills created

| Skill | Purpose |
|---|---|
| carbovision-data-engineering | Official source imports, actual CSV/GeoJSON contracts, joins, missingness, provenance, and safe data refreshes. |
| carbovision-vulnerability-modeling | Existing min-max exploratory score, missing-data policy, interpretability, sensitivity, and ecological safeguards. |
| carbovision-budget-optimization | Objective functions, constraints, feasibility, budget conservation, fairness, and baseline comparisons for the implemented territorial optimizer. |
| carbovision-economic-simulation | Existing fuel shock arithmetic, units, aid coverage, scenario assumptions, and edge-case tests. |
| carbovision-ai-copilot | Current source-grounded deterministic assistant, allowlisted tools, safe refusal, and local PDF reporting without credentials. |
| carbovision-quality-assurance | Project test strategy across calculations, data, Streamlit interactions, scientific claims, and CI. |

Every project skill is in .agents/skills/skill-name/SKILL.md. No LLM provider or API key is configured or required by these instructions.

## Pre-existing Codex skill inventory

The following names were present before project-scoped installation. The direct user skill directory contained 28 skills:

agents-sdk, cloudflare, cloudflare-email-service, cloudflare-one, cloudflare-one-migrations, durable-objects, imagegen, openai-docs, review-agent, sandbox-sdk, skill-creator, skill-installer, trader-alerts, trader-analyst, trader-broker, trader-budget, trader-entry, trader-exit, trader-macroflow, trader-news, trader-orchestrator, trader-risk, trader-scanner, trader-timemachine, turnstile-spin, web-perf, workers-best-practices, wrangler

The installed plugin cache contained 106 SKILL.md files representing 104 unique names. Two cache duplicates predated this task: visualize in the bundled and curated visualization plugins, and react-best-practices in build-web-apps and Vercel. They are outside this project's .agents namespace; CARBOVISION's project skill names are unique. Plugin cache inventory:

access-protected-vercel-deployment, ai-gateway, ai-sdk, artifact-template-analytics-dashboard, artifact-template-business-review, artifact-template-design-report, artifact-template-experiment-analysis, artifact-template-financial-budget, artifact-template-investment-committee-memo, artifact-template-legal-memorandum, artifact-template-market-trends-report, artifact-template-minimal-letterhead, artifact-template-operating-calendar, artifact-template-operating-review, artifact-template-project-kickoff, artifact-template-project-tracker, artifact-template-sales-pipeline, artifact-template-simple-dark-mode, artifact-template-simple-light-mode, artifact-template-strategy-memorandum, artifact-template-system-design, artifact-template-team-alignment, artifact-template-three-statement-forecast, assess-patch-risk, attack-path-analysis, auth, bootstrap, build-agents, canva-instagram-post, cdn-caching, chat-sdk, check-skills, cloud-findings, computer-use, create-a-backend, create-pet, custom-metrics, deep-security-scan, define-security-policy, deployments-cicd, documents, domains, env-vars, eve, excel-live-control, finding-discovery, fix-finding, flags-sdk, frontend-app-builder, frontend-testing-debugging, hypd-get-started, is-agentic, knowledge-update, maintain-space, manage-schedules, marketplace, microfrontends, organize-space, pdf, pets, plugin-management, presentations, propose-security-hardening, publish-findings, queues, react-best-practices, resolve-dependency-alert, roblox-get-started, routing-middleware, runtime-cache, security-diff-scan, security-scan, sentry, shadcn-best-practices, shopify, sites, sites-remix, spreadsheets, stripe-best-practices, supabase, supabase-best-practices, supabase-postgres-best-practices, template-creator, threat-model, threat-model-visualize, track-findings, triage-finding, ucp, update-pet, validation, vercel-agent, vercel-cli, vercel-connect, vercel-firewall, vercel-functions, vercel-sandbox, vercel-services, vercel-storage, verification, verify-fix, visualize, vulnerability-writeup, workflow, write-page

## Audit and security review

- Inspected the selected upstream SKILL.md files, supporting references and scripts before installation. The scientific bundles' bundled Python helpers are local analysis or output-validation tools; no credential collection or network execution path was found in the reviewed helpers. GeoPandas and visualization writers use temporary outputs and guarded file handling. No third-party helper script was executed during the review or installation.
- The Streamlit discovery helper starts the selected local Python interpreter only to import the installed Streamlit package and locate its bundled documentation. It does not download or install a package.
- The UI/UX skill searches checked-in local data. Persistence options can write design-system files, so always supply an explicit project output directory and do not overwrite existing work without authorization.
- The Playwright wrapper intentionally reaches npm through npx --yes and runs a mutable package version. This needs a pinned version or explicit package review at the time of use. The wrapper is Bash-based.
- The GitHub helper invokes read-oriented gh commands using the current authenticated CLI session. Keep logs local, redact secrets, and verify the job-specific log. No GitHub authentication check or live CI query was performed.
- The critical-thinking skill's optional figure workflow mentions OpenRouter credentials; it is not needed for local evidence appraisal and was not configured.
- No paid service was installed, no credential was read or exposed, and no project runtime dependency was changed.
- Reviewed project and imported skill routing for overlap. The custom vulnerability and simulation skills are distinct; statistical-analysis, statsmodels, and scikit-learn have separate trigger criteria in AGENTS.md. Existing host cache duplicates are listed above and do not collide with any of the project-local names.

## Current environment and prerequisites

Python 3.14.6; Streamlit 1.67.0; pandas 3.0.5; NumPy 2.5.1; Plotly 6.9.0; pytest 8.4.2; SciPy 1.18.0; scikit-learn 1.9.0; statsmodels 0.14.6; Matplotlib 3.11.1; Pillow 13.0.0 after ReportLab installation (12.3.0 at initial audit); Requests 2.34.2; Playwright Python 1.63.0; pypdf 6.19.0.

GeoPandas, Shapely, PyProj, pdfplumber, Kaleido, and Poppler tools remain absent. Node/npm/npx, GitHub CLI, Bash, and uv are present. The project declares Streamlit, pandas, NumPy, Plotly, pytest, and ReportLab in requirements.txt; the data import docs separately require Requests. See the implementation-phase update for the new dependency.

## Validation and readiness

- Upstream install helper confirmed each selected bundle has a regular SKILL.md and rejected symlinks/special files before copying.
- Custom SKILL.md frontmatter, names, and placeholders are validated with the Codex skill-creator validator. Codex discovery is confirmed by the official .agents/skills/ location and unique names.
- Existing test suite result: 36 passed. The same command was run after installation; no source or dataset changes were made.
- Local Streamlit smoke check: started the app on loopback and received HTTP 200 from the root page; the temporary server was stopped.
- Root AGENTS.md now defines mission, architecture, skill routing, scientific integrity, coding, tests, UI quality, Git, security, and done criteria.

The initial environment setup left specialized GeoPandas, scikit-learn/statsmodels example APIs, PDF rendering, and Playwright's mutable npm CLI subject to the version or tool prerequisites recorded above. The implementation-phase update below records the current app runtime and local PDF support.

## Implementation-phase update — 2026-11-30

- The audit snapshot above records the setup baseline. This phase added the requested app functionality and did not refresh or rewrite any checked-in source datasets.
- ReportLab **5.1.2** was installed from the official open-source package and declared as `reportlab>=4.0,<6` in `requirements.txt`. The package is BSD-licensed and supports Python 3.10+; the installed runtime is Python 3.14.6. Installation resolved Pillow 13.0.0 as ReportLab's dependency (Pillow was 12.3.0 at the audit snapshot). `python -m pip check` reports no broken requirements.
- `.streamlit/config.toml` sets `browser.gatherUsageStats = false`, and the config command confirms the value. A live browser nevertheless emitted a Streamlit `viewReport` POST to Fivetran containing browser/app/session/machine/route metadata; the inspected request had no project data, scenario values, or credentials. Treat browser operation as not fully telemetry-free until separately verified or controlled.
- `pypdf` 6.19.0 remains available for local PDF text and metadata checks, but is not imported by the application or declared as a runtime dependency. ReportLab PDF generation works. Poppler (`pdftoppm`, `pdfinfo`) and `pdfplumber` remain absent; Chrome's local PDF viewer can be used for layout review.
- The local app now includes a deterministic copilot with no model client, key lookup, or network call, plus local PDF generation. The assistant and report need no paid service or credential.
- Project-specific skill frontmatter was validated with the skill-creator `quick_validate.py`. The selected imported Streamlit skill is discoverable in Codex, although the generic quick validator flags its upstream description for literal angle brackets; the imported upstream skill was preserved unchanged.
