# Package Health Radar

An end-to-end Python dependency health monitoring app combining live PyPI/GitHub signals, a transparent 0–100 heuristic risk score, project-grouped watchlists, a React + TypeScript dashboard, an on-demand tool-using AI maintenance investigator, an MCP server, and a reproducible ML research pipeline.

> **Early warning, not an oracle:** Live scores are transparent rule-based indicators linking back to public source evidence. Historical ML experiments and AI discussion reviews are kept strictly separate for human review.

![CI](https://github.com/ssaumz/package-health-radar/actions/workflows/ci.yml/badge.svg)

It answers one question for Python developers: *which of my dependencies might need a closer look?* Each score links back to the public evidence behind it.

## Demo mode and live mode

| | **Demo** (default on the hosted site) | **Live** (needs the backend) |
| --- | --- | --- |
| Data | **Sample data**: fictional `demo-` packages bundled with the site | Real PyPI and GitHub results |
| Backend, keys, sign-in | None | Backend required; keys stay on the server |
| Network calls | None | Only to your backend |
| What you can do | Explore the dashboard, reports, history charts, projects and sample investigations | Check packages and run AI investigations within daily limits; the owner manages the watchlist |

The site opens on a landing page that shows the dashboard and a small working example of how a score adds up. **Explore the demo** enters the app and, on a first visit, starts a six-step guided tour of the search, a report, an AI investigation and the projects; **Take the tour** in the top-right menu replays it. The demo works without a backend.

Every demo screen carries a **Demo · Sample data** label. Sample scores are calculated by the real scoring rules from invented inputs, and the sample investigations pass through the real quote validation, but **none of it describes a real project**. Evidence links in the demo open invented **sample source** pages inside the app, never the web. Live mode never falls back to sample data: if the server cannot be reached it says so and offers the demo.

Demo mode is chosen with `?mode=demo#/app`, live with `?mode=live#/app`. App screens have their own addresses: `#/app`, `#/app/projects` and `#/app/research`. Every opened report has one too, such as `#/app/package/<name>` or `#/app/projects/package/<name>/history`, so the browser's Back button closes it. Opening an address reads saved data only and never starts a check. To regenerate the samples run `python scripts/build_demo_data.py`.

## Architecture

```mermaid
flowchart LR
    UI["React + TS Dashboard\n(Overview · Projects · Research)"] --> API["FastAPI App\n(app/main.py)"]
    Classic["Classic Page\n(/classic)"] --> API
    MCP["MCP Client\n(stdio)"] --> MCPS["MCP Server\n(app/mcp_server.py)"]

    API --> DB[("SQLite\npackage_health.db")]
    API --> Scoring["Scoring & Evidence\n(app/scoring.py)"]
    API --> Manifests["Manifest Parser\n(app/manifests.py)"]
    API --> Scheduler["Daily Scheduler\n(app/scheduler.py)"]
    API --> Agent["AI Discussion Agent\n(app/agent.py)"]
    API --> External["PyPI & GitHub API\n(app/external.py)"]
    MCPS --> Agent
    Agent --> External
    Agent --> LLM["Groq / OpenAI / Ollama"]
    Dataset["Dataset & Research\n(app/dataset.py)"] --> DB
    API --> Dataset
```

## Key Features

- **Package Search** — The overview opens with package search. In the demo it finds the sample packages; live, it checks any PyPI package, with popular suggestions, inline progress and errors, and the results of your current visit. The owner can add a package to the watchlist with or without checking it. Without permission to run checks, search opens reports that are already saved.
- **Overview** — Names the packages that need review, a watchlist grouped by risk, a risk score distribution with clickable portfolio stats, risk/alert/project filters, sorting, score delta indicators (`+24` / `-8`), inline re-check/remove actions, and sequential batch checks with progress bar and cancel control.
- **Slide-over Package Drawer** — Loads instantly from the latest saved snapshot (`GET /api/package/{name}/latest`) with a **Re-check live** action, Track/Untrack toggle, and three tabs:
  - **Signals & evidence** — How the score adds up (for example `40 + 20 = 60`), with the points each signal added. Reports saved before points were recorded show no sum until re-checked. Covers archive/inactive status, release age, commit activity, stale open PRs, and unanswered stale issues, each linked to PyPI and filtered GitHub views.
  - **History** — Trend chart and table of saved snapshots. Public visitors' checks are never saved on the server; they are listed for the current browser tab only.
  - **AI investigation** — On-demand runs of the bounded tool-using agent (`POST /api/package/{name}/discussions`) showing a summary, what to do next, and each verified quote with why it may matter and a source link. The summary and recommendation are built by rules from verified quotes; the model adds only a filtered, labelled explanation of each thread. Agent steps are folded away.
- **Project Groups** — Drag-and-drop import for `requirements.txt` and `pyproject.toml` (PEP 621, Poetry, `dependency-groups`) without installing packages. Shared dependencies keep a single watchlist entry; project cards display health distribution bars, average scores, one-click project checks, and safe group deletion.
- **Research & Data Hub** — Surfaces the live watchlist training dataset (plus CSV download), historical backfill stats, Top PyPI cohort collection progress, and the real discussion benchmark confusion matrix.
- **Daily Background Checks & Alerts** — While the backend is running, checks tracked packages once every 24 hours, raising alerts when scores hit `>= 60` or jump by `>= 20` points between checks.
- **MCP Server** — Exposes the same read-only repository inspection, issue search, and issue thread reading tools over stdio via `python -m app.mcp_server`.

## Quickstart

### 1. Backend setup

Requires Python 3.10+.

```bash
python -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt   # requirements-research.txt adds the ML scripts and MCP server
cp .env.example .env        # Every value is optional; see Configuration
```

### 2. Build the React + TypeScript dashboard

Requires Node.js 22.6+ (the frontend tests use it).

```bash
cd frontend
npm install
npm run build
cd ..
```

### 3. Start the app

```bash
uvicorn app.main:app --reload
```

Open:
- **http://127.0.0.1:8000/** — Integrated React + TypeScript dashboard (also at `/dashboard`)
- **http://127.0.0.1:8000/classic** — Original single-page view. Its functions are now in the main app, which no longer links to it
- **http://127.0.0.1:8000/docs** — Interactive OpenAPI docs

For frontend hot-reload during development, keep FastAPI running on port `8000` and run `npm run dev` inside `frontend/` (`http://127.0.0.1:5173`).

## Why the public site has limits

The public deployment uses one shared free-tier Groq key and one GitHub token. Allowances are deliberately small so the site stays free and no single visitor can use everything up. When they run out, the app says so; it never shows sample results in their place. For more capacity and your own control, run your own copy with your own keys. Your provider's quotas, limits and terms still apply. The public site never asks visitors for API keys.

## Self-hosting

**You need:** Python 3.10+, Node.js 22.6+, Git, a [Groq API key](https://console.groq.com/keys) and a [GitHub token](https://github.com/settings/personal-access-tokens) with read-only access to public repositories.

```bash
git clone https://github.com/ssaumz/package-health-radar.git
cd package-health-radar
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env
npm ci --prefix frontend
```

Set these in `.env`:

```bash
GROQ_API_KEY=            # your Groq key
GITHUB_TOKEN=            # your GitHub token
LLM_PROVIDER=groq
GROQ_MODEL=openai/gpt-oss-20b
OWNER_PASSWORD=          # 12+ characters: unlimited-by-visitor-rules owner access
VISITOR_SECRET=          # optional, 32+ random characters: lets signed-out visitors run checks
```

Then build and run. The API and dashboard are served together at http://127.0.0.1:8000.

```bash
npm run build --prefix frontend
uvicorn app.main:app
```

For live reload, run `uvicorn app.main:app --reload` and, in a second terminal, `npm run dev --prefix frontend` (http://127.0.0.1:5173). Daily allowances still apply locally, including to the owner; raise them with the `*_LIMIT` variables below.

## Deploying to Vercel

One Vercel project serves both parts, configured by [`vercel.json`](vercel.json) with [Vercel Services](https://vercel.com/docs/services) (in beta): `web` is the Vite site in `frontend/`, and `api` is the FastAPI app, which receives `/api/*` on the same origin. Vercel Hobby is for non-commercial use.

**1. Project settings**

| Setting | Value |
| --- | --- |
| Root Directory | the repository root (leave empty) |
| Framework Preset | Services |
| Build, output and install commands | leave unset; `vercel.json` and framework detection handle them |

If you deployed the earlier demo with Root Directory `frontend`, change it to the repository root.

**2. Add a free Upstash Redis store.** In the project, open Storage, choose Upstash for Redis on its **Free** plan, and connect it. It sets `KV_REST_API_URL` and `KV_REST_API_TOKEN` (`UPSTASH_REDIS_REST_URL` / `_TOKEN` also work). Serverless instances share no memory or disk, so allowances and the one-at-a-time lock live there. **Without it, live checks and investigations stay switched off**; the demo still works.

**3. Environment variables**

| Variable | Required | Secret |
| --- | --- | --- |
| `KV_REST_API_URL`, `KV_REST_API_TOKEN` | yes (added by step 2) | yes |
| `VISITOR_SECRET` (`python -c "import secrets; print(secrets.token_hex(32))"`) | yes | yes |
| `GROQ_API_KEY` (use a free-plan key so it cannot be billed) | yes, for AI | yes |
| `GITHUB_TOKEN` | yes | yes |
| `LLM_PROVIDER=groq`, `GROQ_MODEL=openai/gpt-oss-20b` | optional (these are the defaults) | no |
| `*_LIMIT` variables below | optional | no |
| `ALLOWED_ORIGINS` | only if requests are refused with "Request origin is not allowed" | no |

Do not prefix any of these with `VITE_`: that would publish them in the browser. Leave `OWNER_PASSWORD` and `TRUSTED_PROXY_HOPS` unset.

**4. Deploy**, then open the site, choose **Check real packages**, and run one check and one investigation.

### How the hosted version differs

- **No owner sign-in, watchlist or projects.** They need lasting storage, so they are for self-hosted copies.
- **Nothing is saved on the server.** A visitor's checks and investigations are kept in their browser tab (session storage) until it is closed.
- **No daily background checks.**
- An investigation has 240 seconds (`INVESTIGATION_TIMEOUT_SECONDS`); the function is limited to 300.
- It reads repository issues and their comments, not pull request or GitHub Discussions text.

## Project Structure

```text
app/                 # FastAPI backend: routes, scoring, GitHub client, scheduler, auth, quotas, AI agent
frontend/            # React 18 + TypeScript + Vite dashboard
├── src/landing/     # Landing page, in the app's own look, fed by the sample data
├── src/tour/        # Guided tour
├── src/demo/        # Bundled sample data and the offline request handler
└── tests/           # Demo, routing, tour and backend-unavailable tests
scripts/             # Demo data generator, historical backfill, ML baselines, LLM evals
datasets/            # Curated cohorts, historical CSV, eval fixtures
docs/                # Maintenance outcome definitions
tests/               # Offline pytest suite
```

## Configuration (`.env`)

Copy `.env.example` to `.env` (`.env` is Git-ignored — never commit real keys). On a host, set the same names as environment variables. **Secrets** are marked 🔒:

| Variable | Purpose |
| --- | --- |
| `GITHUB_TOKEN` 🔒 | Raises GitHub API rate limits (recommended for batch checks and historical backfill; read-only public access is enough). |
| `LLM_PROVIDER` | `groq` (default), `openai`, or `ollama` for the on-demand discussion agent. |
| `GROQ_API_KEY` 🔒 / `GROQ_MODEL` | Groq API configuration (default model: `openai/gpt-oss-20b`). |
| `OPENAI_API_KEY` 🔒 / `OPENAI_MODEL` | OpenAI API configuration (default model: `gpt-4.1-mini`). |
| `OLLAMA_BASE_URL` / `OLLAMA_MODEL` | Local OpenAI-compatible Ollama configuration (default: `http://127.0.0.1:11434/v1`, `qwen2.5:7b`). |
| `PACKAGE_RADAR_DB` | Optional override for the SQLite database path (defaults to `package_health.db`). |
| `OWNER_PASSWORD` 🔒 | Enables owner sign-in (12+ characters). |
| `VISITOR_SECRET` 🔒 | Enables visitor checks and investigations (32+ characters). |
| `ALLOWED_ORIGINS` | The dashboard's URL when it is hosted apart from the backend. |
| `TRUSTED_PROXY_HOPS` | Reverse proxies whose `X-Forwarded-For` entry is trusted (default `0`). |
| `SCHEDULER_ENABLED` | `false` stops background checks (default `true`). |
| `VISITOR_DAILY_AI_LIMIT` / `VISITOR_DAILY_CHECK_LIMIT` | Per visitor per UTC day (2 / 3). |
| `IP_DAILY_AI_LIMIT` / `IP_DAILY_CHECK_LIMIT` | Per network address (3 / 6). |
| `PUBLIC_DAILY_AI_LIMIT` / `PUBLIC_DAILY_CHECK_LIMIT` | All visitors together (8 / 30). |
| `TOTAL_DAILY_AI_LIMIT` | Every investigation, owner included (10). |
| `INVESTIGATION_TIMEOUT_SECONDS` | Longest investigation (240). |

LLM calls run **only** when you click **Run investigation** — never during daily checks.

## Access control

Anyone can read the dashboard. Managing the watchlist and projects, imports and saved results require the owner to sign in.

- Set `OWNER_PASSWORD` (12+ characters) in `.env` for owner access.
- Set `VISITOR_SECRET` (32+ random characters) to let visitors run demo checks and investigations. Without it they can only read. Demo checks also need `GITHUB_TOKEN`.
- **Visitor results are returned to that visitor only and are never saved.**
- Set `ALLOWED_ORIGINS` only when the frontend is served from another origin, and `TRUSTED_PROXY_HOPS` only for reverse proxies you control.
- When self-hosting, sessions, the AI lock and the lookup throttle are held in memory, so run one server process; daily quotas are stored in SQLite. On Vercel, quotas, lock and throttle are in Upstash Redis.

| Per UTC day | Live checks | AI investigations |
| --- | --- | --- |
| Visitor | 3 | 2 |
| IP address | 6 | 3 |
| All visitors | 30 | 8 |
| Owner | 20 | 2 |
| Everyone, owner included | | 10 |

Quotas are charged before any GitHub or model call and are not refunded on failure. Defaults are in [app/limits.py](app/limits.py). Days reset at 00:00 UTC. A refused request returns HTTP 429 with `code: "app_quota"` and `reset_at`; a provider limit returns HTTP 503 with `code: "provider_rate_limited"`.

## GitHub limits and daily checks

- All GitHub requests in the server go through one coordinator ([app/github.py](app/github.py)): one request at a time, waiting only when GitHub's rate-limit headers or a failed response say so.
- Before any quota is charged, each operation reserves its GitHub requests (a check 3 + 3; an investigation at most 20 core and 6 search, with 6 tool runs). Unused reservations are released.
- A daily run ends as `completed` or `completed_with_failures`; `/api/status` reports this in `daily_run`.
- A person's request waits at most 10 seconds, then fails with the time to retry. No quota is charged if the budget is already known to be spent.
- Daily checks leave part of each limit free for visitors. Progress is saved per package; a failure is retried up to 3 times, and the run counts as complete only when every package succeeds.
- Run one server process. The rate-limit state and the scheduler lock are in memory.

## Key API Endpoints

| Method | Path | Description |
| --- | --- | --- |
| `GET` | `/api/health` | Basic server health check |
| `GET` | `/api/status` | Non-secret config status and local DB counts |
| `POST` | `/api/package/{name}/check` | Live PyPI + GitHub check, quota limited; saved only for the owner |
| `GET` | `/api/package/{name}/latest` | Instant report from the latest saved snapshot (`cached: true`) |
| `GET` | `/api/history/{name}` | Last 30 saved risk score snapshots |
| `POST` | `/api/package/{name}/discussions` | Run the AI investigator; quota limited, saved only for the owner |
| `GET` | `/api/discussion-history/{name}` | Last 10 saved AI discussion reviews and tool traces |
| `GET` | `/api/tracked` | Watchlist with latest score, delta, level, and alert |
| `POST` / `DELETE` | `/api/tracked/{name}` | Add or remove a package from the watchlist |
| `POST` | `/api/import-manifest` | Parse and import `requirements.txt` or `pyproject.toml` into a project |
| `GET` | `/api/projects` | Project groupings and unassigned watchlist packages |
| `DELETE` | `/api/projects/{project_name}` | Delete a project group (keeps shared packages tracked) |
| `GET` | `/api/dataset/summary` | Live watchlist training dataset summary |
| `GET` | `/api/dataset/training.csv` | Download labeled watchlist rows as CSV |
| `GET` | `/api/research/summary` | Local historical dataset, cohort, and benchmark metrics |

## AI Investigator & MCP Server

The report's **Run investigation** action runs a read-only agent limited to 4 model calls scoped strictly to the selected repository:
1. `inspect_repository` — archived flag, latest push date, recent releases and commits.
2. `search_issues` — search public issues for maintenance topics.
3. `read_issue_thread` — read an issue and up to five recent comments.

Every quote returned by the model is checked verbatim against fetched source text before display (`validate_findings`).

Run the same tools over stdio for compatible MCP clients:

```bash
python -m app.mcp_server
```

## Research Pipeline & Evaluations

Outcome definitions live in [docs/maintenance-outcome-definition.md](docs/maintenance-outcome-definition.md), keeping dated documented shutdown/deprecation events strictly separate from the 12-month inactivity proxy.

- **Historical backfill:** `python scripts/backfill_historical_dataset.py` builds `datasets/package-health-historical.csv` using tracked packages plus curated deprecated/archived controls (`pycrypto`, `nose`, `pep8`, `flask-script`, `onedrivesdk`, `google-generativeai`, `boto`, `pyrogram`, `gurobipy-stubs`, `typed-ast`). Reruns reuse saved rows; pass `--refresh` to rebuild.
- **Top PyPI cohort collector:** `python scripts/collect_package_history.py --limit 25` (or `--limit 250`) populates the resumable local SQLite store `datasets/package-history.sqlite3` from `datasets/package-cohort-top-pypi.csv`. Inspect coverage with `python scripts/analyze_package_history.py`.
- **ML baselines:**
  - `python scripts/train_baseline.py` — logistic regression baseline with leave-one-package-out validation.
  - `python scripts/train_lightgbm.py` (`--target proxy` or `--target both`) — compares LightGBM against logistic regression and saves held-out predictions to `artifacts/lightgbm-heldout-predictions.csv`.
- **LLM discussion benchmarks:**
  - `python scripts/evaluate_discussions.py` — one-shot extractor smoke test on real/synthetic fixtures.
  - `python scripts/evaluate_discussion_agent.py --limit 2` — evaluates the tool-using agent, saving traces and exact-quote checks to `artifacts/discussion-agent-eval-results.json` (resume with `--start`).

## Testing & CI

Install dev dependencies and run the offline test suite (no PyPI, GitHub, or LLM network calls):

```bash
pip install -r requirements-dev.txt
python -m compileall -q app scripts
python -m pytest -q
npm test --prefix frontend
npm run build --prefix frontend
```

GitHub Actions (`.github/workflows/ci.yml`) runs Python syntax compilation, `pytest`, the demo-mode tests, and the TypeScript dashboard build on every push and pull request to `main`.

## Limitations

- Snapshots stay locally in `package_health.db`, and daily checks run only while the local server is running.
- The live 0–100 score is a transparent heuristic, not a validated abandonment probability; exploratory ML models are intentionally not wired into live scoring.
- Monthly watchlist training rows require a full 12-month future observation window before becoming labelable.
- Historical cohort collection does not yet capture maintainer comment/review history or past PR/issue backlogs.
- PyPI project links can be incomplete, and unauthenticated GitHub requests are subject to rate limits.

## License

This project is licensed under the [MIT License](LICENSE).
