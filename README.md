# Package Health Radar

GitHub Actions checks Python syntax, runs the Python test suite, and builds the TypeScript dashboard on pushes and pull requests to `main`.

A small starter app for inspecting maintenance signals in Python packages. It uses public PyPI and GitHub data and shows a transparent heuristic score. This is an early warning indicator, not a validated probability or an ML model.

## Run locally

1. Install Python 3.10 or newer.
2. From this folder, create and activate a virtual environment.
3. Install dependencies with `pip install -r requirements.txt`.
4. Start the app with `uvicorn app.main:app --reload`.
5. Open `http://127.0.0.1:8000`.

## React and TypeScript dashboard

The original page remains at `/`. A second portfolio dashboard uses React and TypeScript and reads the same FastAPI endpoints.

1. In a second terminal, go to `frontend` and run `npm install` once.
2. Run `npm run dev` there and open `http://127.0.0.1:5173` while the FastAPI server is running.
3. For the integrated build, run `npm run build` in `frontend`, then open `http://127.0.0.1:8000/dashboard`.

The dashboard summarizes tracked dependencies and project groupings, filters the portfolio, and opens each package's source-linked evidence. It does not change risk scoring.

## Run the tests

Install development dependencies with `pip install -r requirements-dev.txt`, then run `python -m pytest -q`. The tests cover risk-score thresholds and dependency parsing without calling PyPI, GitHub, or an LLM provider.

## API keys

The app loads keys from a local `.env` file in the project root. Open `.env` and replace the blank values with your own Groq and GitHub keys. `.env` is excluded from Git; never share it or commit it.

`GITHUB_TOKEN` increases the GitHub API rate limit. For historical backfill, give its fine-grained token read-only access to public repository metadata, issues, and contents. `GROQ_API_KEY` enables discussion analysis. `LLM_PROVIDER` and `GROQ_MODEL` have working defaults shown in the example.

## Build and evaluate historical ML examples

After the app has created `package_health.db` and `.env` contains `GITHUB_TOKEN`, run `python scripts/backfill_historical_dataset.py`. It gathers up to 180 monthly commit windows from GitHub and release dates from PyPI for tracked packages, plus curated controls including `pycrypto`, `nose`, `pep8`, `flask-script`, `onedrivesdk`, `google-generativeai`, `boto`, `pyrogram`, `gurobipy-stubs`, and `typed-ast`. With ten tracked packages this makes roughly 3,600 GitHub API calls from scratch, so use the token and let the script finish. Reruns reuse existing package rows; use `--refresh` to rebuild them with updated source data. Samples before a package's first PyPI release are excluded. The labels are activity-based research proxies, not confirmed abandonment. Keep `dataset_role` out of model features; it is provenance metadata.

The CSV also has a separate `documented_status_event_in_next_12_months` label for selected packages with documented deprecation or archive events. It records whether the event falls in the next 12 months, with the event type and source link in separate columns. Blank values mean there is no curated documented event label for that row; they are not negative examples. This target is kept separate from the activity proxy.

The historical evaluation targets are defined in [the maintenance outcome definition](docs/maintenance-outcome-definition.md). It keeps dated, documented shutdown events separate from a strict 12-month no-release/no-commit/no-maintainer-response activity proxy. Both need complete future-window evidence, and neither is described as confirmed abandonment.

## Build the package history store

`datasets/package-cohort-top-pypi.csv` is a frozen cohort of 250 names from the monthly [Top PyPI Packages ranking](https://hugovk.dev/top-pypi-packages/). Run `python scripts/collect_package_history.py --limit 25` for a small first batch, or `--limit 250` for the complete cohort. The collector stores monthly commit and release counts in the local, Git-ignored `datasets/package-history.sqlite3` database and resumes from saved months if interrupted. It requests 36 complete months by default; expect several thousand GitHub requests for the full cohort and possible rate-limit pauses. Use `python scripts/analyze_package_history.py` for a first SQL coverage summary.

The first collection pass does not yet fetch the history of maintainer comments and reviews. Those values remain unknown in SQLite, and the collector does not produce inactivity labels. The current score also uses historical issue and pull-request backlog signals that this pass does not reconstruct, so this activity history alone is not yet a backtest of the full score. Those are explicit next data-collection gaps.

To evaluate initial ML baselines, install the updated requirements with `pip install -r requirements.txt`, then run `python scripts/train_baseline.py`. It compares release-age and commit totals with six-month trend features, holding out each entire package in turn and printing threshold tradeoffs. This avoids placing monthly rows from the same package in both training and evaluation. Treat the metrics as exploratory and do not use these models to make dependency decisions.

For a tree-model comparison, run `python scripts/train_lightgbm.py` (documented events) or add `--target proxy` / `--target both`. This compares LightGBM with logistic regression on the same four features and the same leave-one-package-out evaluation. It reports AUROC, average precision, and false-alarm/missed-event tradeoffs at fixed thresholds. Held-out predictions are saved to `artifacts/lightgbm-heldout-predictions.csv` so individual package results can be inspected. The output is ignored by Git. LightGBM is an experiment only: the curated documented-event set contains few packages, so scores can change sharply depending on which package is held out. Do not connect these estimates to the live risk score without broader labels and stronger package-level validation.

Optional LLM discussion review: the **AI discussion review** action on the watchlist or **Analyze recent discussions** in a package report sends a small selection of public GitHub issue text to Groq for one-time analysis, including one frequently referenced issue when the selected discussions point to it. It runs only when clicked, not during daily checks. Groq has free-tier rate limits, and available models and pricing can change. The app verifies each returned quote against fetched text and links findings to the issue.

To evaluate the discussion reviewer on the pilot set, run `python scripts/evaluate_discussions.py`. It sends 16 short, source-linked excerpts from real public GitHub discussions in one request and reports precision, recall, F1, false alarms, missed warnings, evidence validation, and per-repository results. The JSON report is written to the ignored `artifacts/discussion-eval-real-results.json`. Labels are provisional single-review annotations, and the small, selected set does not support broad performance claims. Run `python scripts/evaluate_discussions.py --benchmark synthetic` to use the separate 12-case authored smoke set. The test suite checks quote/source validation and metric calculations offline without provider calls.

## What the MVP does

- Looks up package metadata from PyPI.
- Finds a GitHub repository from PyPI project links.
- Checks latest release age, recent commits, and open issue count.
- Checks explicit maintenance status from GitHub's archived flag and PyPI's inactive classifier; absence of these flags is not proof of active maintenance.
- Shows stale open pull requests and unanswered stale issues as counts and shares of the open backlog; high shares add weak risk signals.
- Produces a 0–100 heuristic risk score with the signals and source links.
- Saves each check locally in SQLite and plots up to 30 saved scores for that package.
- Includes a starter watchlist and checks tracked packages daily while the local server is running.
- Imports dependencies from `requirements.txt` and `pyproject.toml` into named project groups without installing them; shared dependencies still have one watchlist entry.
- Flags a score of 60 or higher, or a rise of at least 20 points between saved checks.
- Can optionally inspect recent public GitHub issue discussions with Groq; this is separate from the heuristic score.
- Saves the last 10 LLM discussion reviews per package, including verified quotes and source links.
- Exports monthly feature rows with a 12-month inactivity proxy label once enough future snapshots exist.

## Current limitations

Snapshots stay in `package_health.db` on this device. The daily checker runs only while the local server is running; it checks tracked packages at startup and every 24 hours after that. The historical inactivity label is a research proxy, not a verified abandonment label. The first ML baseline is for package-held-out evaluation only and is not connected to the app's risk score. Monthly feature rows become labelable after a 12-month outcome window. PyPI project links can be incomplete, and GitHub API limits can affect lookups.
