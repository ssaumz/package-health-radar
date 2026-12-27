<div align="center">

# Package Health Radar

**A Python dependency maintenance monitor that helps you spot packages that might need closer attention, before maintenance problems become bigger issues.**

[![CI](https://github.com/ssaumz/package-health-radar/actions/workflows/ci.yml/badge.svg)](https://github.com/ssaumz/package-health-radar/actions/workflows/ci.yml)
![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-009688?logo=fastapi&logoColor=white)
![React 18](https://img.shields.io/badge/React-18-20232A?logo=react&logoColor=61DAFB)
![TypeScript](https://img.shields.io/badge/TypeScript-3178C6?logo=typescript&logoColor=white)
[![License: MIT](https://img.shields.io/badge/License-MIT-4c6b57)](LICENSE)

[**Live demo**](https://package-health-radar.vercel.app/) · [**GitHub repository**](https://github.com/ssaumz/package-health-radar) · [**Run it yourself**](#installation-and-local-setup)

</div>

## Why it exists

Your project depends on code other people maintain. When one of those packages stops being looked after, nothing breaks right away. The problems show up later: a security fix that never arrives, no support for a new Python version, or a bug report that sits unanswered while you are blocked by it. Replacing a dependency is much easier when you have time to plan it.

The warning signs are usually public, but scattered across PyPI, GitHub releases, commit history, pull requests and issue threads. Package Health Radar brings them together:

| Source or method | What it adds |
| --- | --- |
| **PyPI** | Package details, the linked repository and any "inactive" status |
| **GitHub activity** | Archive status, releases, commits, stale pull requests and unanswered issues |
| **Transparent scoring** | A 0–100 heuristic risk score from fixed rules, with a source link for each signal |
| **AI-assisted discussion review** | An optional read of public issues, showing quotes checked against their source |

A higher score means more warning signs. It is a prompt to look closer, not a verdict.

## Screenshots

The landing page, both dashboards and the health report come from the [deployed site](https://package-health-radar.vercel.app/); the rest from a local run. Screens marked **Demo · Sample data** show fictional `demo-` packages.

<table>
  <tr>
    <td width="50%" valign="top"><img src="docs/screenshots/landing.webp" width="100%" alt="Landing page with the headline and a preview of the dashboard"><br><sub><b>Landing page.</b> Open the demo or check real packages.</sub></td>
    <td width="50%" valign="top"><img src="docs/screenshots/projects.webp" width="100%" alt="Two sample projects with their dependencies grouped and scored"><br><sub><b>Projects.</b> Dependencies grouped by the file they came from.</sub></td>
  </tr>
  <tr>
    <td width="50%" valign="top"><img src="docs/screenshots/dashboard-demo.webp" width="100%" alt="Demo dashboard with risk scores for fictional packages"><br><sub><b>Demo mode.</b> The dashboard on fictional sample data.</sub></td>
    <td width="50%" valign="top"><img src="docs/screenshots/dashboard-live.webp" width="100%" alt="Live mode package search with the daily check allowance, before any checks"><br><sub><b>Live mode.</b> Real package search, before the first check.</sub></td>
  </tr>
  <tr>
    <td width="50%" valign="top"><img src="docs/screenshots/score-report.webp" width="100%" alt="Live health report for the requests package, scoring 12 out of 100 with its signals and source links"><br><sub><b>Health report.</b> A live check of <code>requests</code>, captured December 2026.</sub></td>
    <td width="50%" valign="top"><img src="docs/screenshots/ai-investigation.webp" width="100%" alt="Sample AI investigation with a recommendation, a quotation and a source link"><br><sub><b>AI investigation.</b> A sample report with a checked quotation.</sub></td>
  </tr>
  <tr>
    <td width="50%" valign="top"><img src="docs/screenshots/score-history.webp" width="100%" alt="Sample score history rising over five checks"><br><sub><b>History.</b> How a score changes between saved checks.</sub></td>
    <td width="50%" valign="top"><img src="docs/screenshots/research-data.webp" width="100%" alt="Research page listing datasets and their row counts"><br><sub><b>Research and data.</b> Offline datasets, separate from live scoring.</sub></td>
  </tr>
</table>

## How it works

1. **Search** for a Python package by name.
2. **Retrieve** its information from PyPI, then from the GitHub repository that PyPI links to.
3. **Analyze** the maintenance signals.
4. **Score** them from 0 to 100 using fixed rules. No AI is involved in the score.
5. **Show the evidence**, with the points each signal added and links to check them.
6. **Investigate** (optional): an AI agent reads public GitHub issue threads.
7. **Present** verified quotations, plain-language explanations and source links.

### Demo mode and Live mode

| | Demo | Live |
| --- | --- | --- |
| Data | Fictional sample packages bundled with the site | Real PyPI and GitHub information |
| Needs a backend or keys | No | A backend; keys stay on the server |
| Good for | Exploring every screen, including a guided tour | Checking real packages |

The hosted site opens in Demo mode. A copy served by your own backend opens in Live mode. Sample results are always labelled, and Live mode never substitutes them when a request fails.

### How the score adds up

> **The score is a heuristic.** It is not a probability of abandonment or a guarantee about future maintenance. A stable, finished library can score high, and a troubled project can score low.

| Signal | Condition | Points |
| --- | --- | ---: |
| Published status | GitHub repository archived, or PyPI classifier says inactive | +60 |
| Latest GitHub release | Over 2 years old / over 1 year old | +40 / +25 |
| Commits in the last year (latest 100 examined) | None / fewer than 5 / fewer than 20 | +35 / +20 / +8 |
| Stale open pull requests (no update in 90 days) | At least 3, and at least 25% of open PRs | +12 |
| Unanswered stale issues (no comments, no update in 90 days) | At least 3, and at least 20% of open issues | +8 |

The total is capped at 100: **0–29** few signals, **30–59** some signals, **60 or more** needs review. A missing GitHub release is shown as unknown and adds nothing. The rules are in [`app/scoring.py`](app/scoring.py).

## AI investigation and model selection

Numbers show *that* activity has slowed, not *why*. A maintainer may have written "we are archiving this" or "looking for a new maintainer" in an issue, and the investigator looks for statements like that.

### What the investigator does

- Starts from a few recently updated issues in the package's repository.
- Uses three read-only tools: inspect the repository, search issues, and read an issue with up to five comments.
- Stops after at most **4 model calls** and **6 tool runs**.

It reads issues and their comments, not pull request text or GitHub Discussions.

### How it is kept honest

- **Quotes are checked.** A quotation is shown only if it appears word for word in the text fetched from GitHub. Anything else is discarded.
- **Conclusions come from rules.** The headline and recommendation are built from verified quotes and repository facts. "Consider alternatives" requires an archived repository, an inactive PyPI classifier, or a clear statement from a maintainer.
- **Explanations are labelled.** The model's plain-language note on each quote is filtered and marked as unverified.
- **Weak evidence stays inconclusive.** The report says "Not enough evidence to draw a conclusion" rather than inventing one. Only some threads are read, so finding no concern is not proof there is none.
- **Issue text is untrusted.** The model is told to treat it as data, never as instructions.

A matching quote proves the words exist, not that they have been interpreted correctly. Follow the source link.

### Default provider and model

**Groq** with **`openai/gpt-oss-20b`**. It suits this job for practical reasons:

- **Speed:** an investigation makes several calls in sequence, and Groq serves this [model](https://console.groq.com/docs/model/openai/gpt-oss-20b) quickly.
- **Capability:** it supports the tool calling the agent relies on.
- **Cost:** it can be used on Groq's free plan, within that plan's [rate limits](https://console.groq.com/docs/rate-limits).

This is not a claim that it outperforms other models. Self-hosted copies can switch with `LLM_PROVIDER`:

| `LLM_PROVIDER` | Default model | Key |
| --- | --- | --- |
| `groq` (default) | `openai/gpt-oss-20b` | `GROQ_API_KEY` |
| `openai` | `gpt-4.1-mini` | `OPENAI_API_KEY` |
| `ollama` (runs locally) | `qwen2.5:7b` | none |

The model you choose must support tool calling.

## Rate limiting and resource protection

The public site runs on shared free-tier API resources. Without limits, a few visitors could use up the day's quota for everyone else. These limits keep it reliable and free to use.

| Per UTC day (defaults) | Live checks | AI investigations |
| --- | ---: | ---: |
| Per visitor | 3 | 2 |
| Per IP address | 6 | 3 |
| All public visitors together | 30 | 8 |
| Signed-in owner (self-hosted only) | 20 | 2 |
| Overall, visitors and owner | — | 10 |

A request must fit every limit that applies to it. Days reset at 00:00 UTC, and the numbers come from [`app/limits.py`](app/limits.py).

- **Charged up front.** Allowance is taken before any GitHub or model call and is not refunded if the request then fails.
- **Shared in production.** The hosted site counts usage in Upstash Redis, so all server instances see the same totals. If the store cannot be reached, live requests pause instead of running unlimited. A self-hosted copy counts in SQLite.
- **One investigation at a time**, and at most two public checks at once per server process. Each IP address gets 20 package lookups per 10 minutes.
- **Clear errors.** A reached app limit returns HTTP 429 (`app_quota`) with the reset time. An exhausted AI provider returns HTTP 503 (`provider_rate_limited`), with a retry time when the provider gives one.

<details>
<summary><b>How provider rate limits are handled</b></summary>

- **AI provider:** waits for the token window to reset when the wait is short, retries a 429 at most twice, and never waits more than 120 seconds in total during one investigation.
- **GitHub:** all server requests pass through one [coordinator](app/github.py) that sends them one at a time and follows GitHub's rate-limit headers. A person's request waits at most 10 seconds before returning the retry time.
- **Reservation:** before charging your allowance, the app reserves the GitHub requests the operation could need, so it does not start work it cannot finish.

</details>

## Bring your own keys

| | Hosted public demo | Self-hosted copy |
| --- | --- | --- |
| Credentials | Configured centrally by the project | Your own, in your local `.env` |
| Quota | Shared with other visitors | Your own provider quotas |
| Saved watchlist and projects | No | Yes, for the signed-in owner |

Running your own copy gives you control over usage, independent provider quotas, no competition with public visitors, and your choice of supported AI provider. Your provider's terms and limits still apply. The hosted website has **no** screen for entering API keys.

- **Groq key:** [create one](https://console.groq.com/keys) · [quickstart](https://console.groq.com/docs/quickstart)
- **GitHub token:** [how to create a personal access token](https://docs.github.com/en/authentication/keeping-your-account-and-data-secure/managing-your-personal-access-tokens) (read-only access to public repositories is enough)

> **Your own copy has app limits too.** The signed-in owner's 20 checks and 2 investigations a day are fixed in the code, and `TOTAL_DAILY_AI_LIMIT` (10) covers everyone. For more, set `VISITOR_SECRET`, stay signed out, and raise the `VISITOR_DAILY_*`, `IP_DAILY_*`, `PUBLIC_DAILY_*` and `TOTAL_DAILY_AI_LIMIT` values. Signed-out results are not saved on the server.

## Installation and local setup

### Prerequisites

- [Python](https://www.python.org/downloads/) 3.10 or newer
- [Node.js](https://nodejs.org/) 22.6 or newer (includes npm)
- [Git](https://git-scm.com/downloads)

### 1. Clone the repository

```bash
git clone https://github.com/ssaumz/package-health-radar.git
cd package-health-radar
```

### 2. Install backend dependencies

**macOS and Linux**

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```

**Windows (PowerShell)**

```powershell
py -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
```

In Command Prompt, activate with `.venv\Scripts\activate.bat` and copy with `copy .env.example .env`. If PowerShell blocks activation, run `Set-ExecutionPolicy -Scope Process RemoteSigned` first.

### 3. Install frontend dependencies

```bash
npm ci --prefix frontend
```

### 4. Configure `.env`

```ini
# For AI investigations
GROQ_API_KEY=your_groq_key
# For live checks (strongly recommended)
GITHUB_TOKEN=your_github_token
# Owner sign-in, 12 characters or more
OWNER_PASSWORD=choose_a_long_password
# Optional: allow signed-out checks, 32 random characters or more
VISITOR_SECRET=
```

**Set `OWNER_PASSWORD` or `VISITOR_SECRET`.** With neither, the app is read-only and cannot run live checks. To generate a secret:

```bash
python -c "import secrets; print(secrets.token_hex(32))"
```

`.env` is ignored by Git. Values in it override variables already set in your shell.

### 5. Build and start

```bash
npm run build --prefix frontend
```

```bash
uvicorn app.main:app
```

Open **http://127.0.0.1:8000**. Sign in from the menu at the top right to use owner features. Interactive API documentation is at http://127.0.0.1:8000/docs.

### Frontend hot reload

Run the backend with reload in one terminal:

```bash
uvicorn app.main:app --reload
```

In a second terminal, start Vite and open **http://127.0.0.1:5173**:

```bash
npm run dev --prefix frontend
```

### What works without keys

| Feature | Requirement |
| --- | --- |
| Demo mode (`http://127.0.0.1:8000/?mode=demo#/app`) | None |
| Research page, watchlist editing, manifest import | No API keys (changes need owner sign-in) |
| Live checks as owner | `OWNER_PASSWORD`; works without `GITHUB_TOKEN` at GitHub's much lower anonymous limits |
| Live checks signed out | `VISITOR_SECRET` and `GITHUB_TOKEN` |
| AI investigations | `GROQ_API_KEY` (or another provider), plus owner or visitor access as above |

## Features

- **Package search** for any PyPI package that links to a GitHub repository
- **Reports** with a score breakdown, evidence links and saved history
- **Watchlist** with risk grouping, filters, sorting and batch checks (owner)
- **Projects** imported from `requirements.txt` or `pyproject.toml`, without installing anything (owner)
- **Daily checks** while your server is running, with alerts at a score of 60 or a rise of 20 points
- **MCP server** that exposes the investigator's read-only tools to compatible clients

## Technology stack and architecture

| Technology | Role |
| --- | --- |
| **Python** | Backend language: scoring, data collection, research scripts |
| **FastAPI** (with Uvicorn) | HTTP API; also serves the built dashboard locally |
| **React 18 + TypeScript** | Landing page and dashboard, with type checking |
| **Vite** | Frontend development server and production build |
| **PyPI JSON API** | Package metadata, classifiers and repository link |
| **GitHub REST API** | Repository activity and issue threads |
| **Groq** | Default model provider for investigations |
| **SQLite** | Local watchlist, projects, history and quota counts |
| **Upstash Redis** | Shared quota counts and the investigation lock on Vercel |
| **MCP** | Optional stdio server for the same repository tools |

```mermaid
flowchart LR
    User([You]) --> UI["React dashboard"]
    UI -- "Live mode" --> API["FastAPI backend"]
    UI -. "Demo mode" .-> Sample[("Bundled sample data")]
    API --> PyPI["PyPI API"]
    API --> GitHub["GitHub API"]
    API --> Score["Scoring rules"]
    API -- "on request" --> Agent["AI investigator"]
    Agent --> GitHub
    Agent --> LLM["Groq (default)"]
    API --> Store[("SQLite locally<br/>Upstash Redis quotas on Vercel")]
```

To use the MCP server, install the extra dependencies and start it over stdio:

```bash
pip install -r requirements-research.txt
```

```bash
python -m app.mcp_server
```

## Project structure

```text
app/                  FastAPI backend: routes, scoring, GitHub client, AI agent, auth, quotas
frontend/
  src/components/     Dashboard views and reports
  src/landing/        Landing page
  src/tour/           Guided tour
  src/demo/           Sample data and the offline request handler
  tests/              Frontend tests
scripts/              Demo data generator, data collection, ML baselines, LLM evaluations
datasets/             Package cohort, historical data, evaluation fixtures
docs/                 Outcome definition and screenshots
static/               Classic single-page view (/classic); the dashboard builds here
tests/                Python test suite
```

## Testing

From the repository root, with the virtual environment active:

```bash
pip install -r requirements-dev.txt
```

```bash
python -m compileall -q app scripts
```

```bash
python -m pytest -q
```

```bash
npm test --prefix frontend
```

```bash
npm run build --prefix frontend
```

The tests need no API keys. [GitHub Actions](.github/workflows/ci.yml) runs these checks on pushes and pull requests to `main`. On macOS, LightGBM (a development dependency) may also need `brew install libomp`.

## Configuration reference

All settings are environment variables, usually set in `.env`. See [`.env.example`](.env.example).

| Variable | Purpose | Default |
| --- | --- | --- |
| `GITHUB_TOKEN` | GitHub access with higher rate limits | unset |
| `LLM_PROVIDER` | `groq`, `openai` or `ollama` | `groq` |
| `GROQ_API_KEY`, `GROQ_MODEL` | Groq settings | model `openai/gpt-oss-20b` |
| `OPENAI_API_KEY`, `OPENAI_MODEL` | OpenAI settings | model `gpt-4.1-mini` |
| `OLLAMA_BASE_URL`, `OLLAMA_MODEL` | Local Ollama settings | `http://127.0.0.1:11434/v1`, `qwen2.5:7b` |
| `OWNER_PASSWORD` | Enables owner sign-in (12+ characters); not used on Vercel | unset |
| `VISITOR_SECRET` | Enables signed-out checks and investigations (32+ characters) | unset |

<details>
<summary><b>Server, hosting and limit settings</b></summary>

| Variable | Purpose | Default |
| --- | --- | --- |
| `PACKAGE_RADAR_DB` | SQLite database path | `package_health.db` |
| `SCHEDULER_ENABLED` | Daily background checks | `true` |
| `ALLOWED_ORIGINS` | Permitted web origins, comma-separated | same host |
| `TRUSTED_PROXY_HOPS` | Trusted reverse proxies for client IP addresses | `0` (`1` on Vercel) |
| `INVESTIGATION_TIMEOUT_SECONDS` | Longest investigation | `240` |
| `KV_REST_API_URL`, `KV_REST_API_TOKEN` | Upstash Redis (`UPSTASH_REDIS_REST_*` also works) | unset |
| `VISITOR_DAILY_CHECK_LIMIT`, `VISITOR_DAILY_AI_LIMIT` | Per visitor | `3`, `2` |
| `IP_DAILY_CHECK_LIMIT`, `IP_DAILY_AI_LIMIT` | Per IP address | `6`, `3` |
| `PUBLIC_DAILY_CHECK_LIMIT`, `PUBLIC_DAILY_AI_LIMIT` | All public visitors | `30`, `8` |
| `TOTAL_DAILY_AI_LIMIT` | All investigations | `10` |

</details>

## Deployment overview

The public site is one Vercel project with two [services](https://vercel.com/docs/services), defined in [`vercel.json`](vercel.json): the Vite frontend and the FastAPI backend, both on the same origin.

<details>
<summary><b>Deploy your own copy to Vercel</b></summary>

1. Import the repository. Leave **Root Directory** empty, choose the **Services** framework preset, and leave the build and install commands unset.
2. Under **Storage**, add **Upstash for Redis** (a free plan is available) and connect it. This sets `KV_REST_API_URL` and `KV_REST_API_TOKEN`. Without it, live requests stay off.
3. Add `VISITOR_SECRET`, `GITHUB_TOKEN` and `GROQ_API_KEY`. A free-plan Groq key avoids charges.
4. Deploy, then run one live check and one investigation.

Never prefix a secret with `VITE_`, which would publish it to browsers. Leave `OWNER_PASSWORD` unset. Vercel's Hobby plan is for non-commercial use.

</details>

The hosted version differs from a self-hosted one: there is no owner sign-in, watchlist, projects or daily checks, and nothing is saved on the server. Visitors' results stay in their browser tab.

## Security considerations

- API keys stay on the server and are never requested from visitors.
- Writes are protected by origin and CSRF checks. Cookies are `HttpOnly` and `SameSite=Strict`.
- Quota counters identify visitors and IP addresses by keyed hashes, not raw values.
- The repository to read comes from PyPI metadata, never directly from the person making the request.
- Request bodies are size-limited, and provider error details are hidden from visitors.
- An investigation sends public issue text to your chosen AI provider.
- The hosted frontend includes Vercel Web Analytics.
- Self-hosted copies should run as **one server process**, because sessions and locks are held in memory. Use HTTPS if you expose one beyond your own machine.

## Known limitations

- The score is a heuristic and has not been validated as a predictor of abandonment.
- Only packages whose PyPI page links to a GitHub repository can be checked.
- Release age uses GitHub releases, so projects that publish only to PyPI show it as unknown.
- Commit counts include bot commits.
- Investigations read a small sample of issue threads.
- The AI evaluation set is a small pilot with provisional labels, not proof of accuracy.
- Daily checks run only while a self-hosted server is running.

## Future improvements

These are gaps already identified in the research pipeline, not committed release plans:

- Rebuild the inactivity label to match the [maintenance outcome definition](docs/maintenance-outcome-definition.md), which also considers maintainer comments and reviews and leaves incomplete histories unlabelled.
- Collect the maintainer comment, review, pull request and issue history that definition needs.

The offline experiments (`scripts/train_baseline.py`, `scripts/train_lightgbm.py` and the `scripts/evaluate_*` scripts) do not affect live scores.

## Contributors

<table>
  <tr>
    <td width="50%" align="center" valign="top">
      <a href="https://github.com/Shashankdotio"><img src="https://avatars.githubusercontent.com/u/88132226?v=4&s=160" width="80" alt="Shashank"></a><br>
      <b><a href="https://github.com/Shashankdotio">Shashank</a></b><br>
      <sub>Interface redesigns and demo mode, AI evidence safeguards, authentication and visitor quotas, GitHub request pacing, and the Vercel deployment.</sub>
    </td>
    <td width="50%" align="center" valign="top">
      <a href="https://github.com/ssaumz"><img src="https://avatars.githubusercontent.com/u/146360461?v=4&s=160" width="80" alt="Saumya Poojari"></a><br>
      <b><a href="https://github.com/ssaumz">Saumya Poojari</a></b><br>
      <sub>Initial application and React dashboard, the tool-using AI agent, research datasets, ML and LLM evaluations, and the first tests and CI.</sub>
    </td>
  </tr>
</table>

## License

Released under the [MIT License](LICENSE).
