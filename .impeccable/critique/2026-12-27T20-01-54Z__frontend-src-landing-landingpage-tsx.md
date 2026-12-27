---
target: the landing page and demo
total_score: 26
max_score: 40
na_heuristics: 
p0_count: 0
p1_count: 3
target_identity: "file:/Users/shashank/Documents/self Projects/package-health-radar/frontend/src/landing/LandingPage.tsx"
target_fingerprint: "sha256:c3a51ec72420d1afa48b699f2d375934b8fa99f6163890b2573472e2bd9481d6"
target_path: /Users/shashank/Documents/self Projects/package-health-radar/frontend/src/landing/LandingPage.tsx
timestamp: 2026-12-27T20-01-54Z
slug: frontend-src-landing-landingpage-tsx
closed: true
---
Method: dual-agent (A: ac86cc87ac19ec679 · B: a5e61483d1557c9e0)

# Critique: landing page and demo

**26/40, Acceptable.** Solid visual craft, but the demo does not yet deliver its two main promises: showing why a package got its score, and letting a visitor follow the source.

## Design health score

| # | Heuristic | Score | Key issue |
|---|---|---|---|
| 1 | Visibility of system status | 3 | On a phone, tapping a risk band filters a list that is off screen |
| 2 | Match with the real world | 3 | Mostly plain, but "High signals" can read as good news |
| 3 | User control and freedom | 2 | Browser Back leaves the app instead of closing a report |
| 4 | Consistency and standards | 2 | Top risk level has three names: "High signals", "Needs review", "Need review" |
| 5 | Error prevention | 3 | One sample row can only open an error |
| 6 | Recognition over recall | 3 | Points per rule appear only on the landing page |
| 7 | Flexibility and efficiency | 2 | Clicked reports have no address; no next/previous report |
| 8 | Aesthetic and minimalist design | 3 | Overview repeats the same three packages in several places |
| 9 | Error recovery | 2 | Unchecked package shows a red error without its name or a next step |
| 10 | Help and documentation | 3 | Good tour, but no in-app explanation of the scoring |
| **Total** | | **26/40** | **Acceptable** |

## Design specificity verdict

App feels authored (0-100 dot scale, shape-coded risk marks, sentence headline, honest copy). Landing structure is generic (hero, screenshot, problem, feature cards, numbered steps); hero text could sell any dependency scanner; scoring rules come near the bottom.

Detector: `detect --json frontend/src` exit 0, 0 findings. In-page: `cream-palette` (true match, owner-chosen ivory) and `nested-cards` (false positive: watchlist inside the inert dashboard picture). Headless run, no user-visible overlay.

## What's working

1. One risk scale used everywhere.
2. Sample data clearly labeled without spoiling the design.
3. Careful basics: contrast at least 5.14:1 at rest, no overflow, visible focus, no console errors.

## Priority issues

**[P1] A report never shows how its score adds up**
- Why: PRODUCT.md defines success as a visitor explaining a score. demo-flask-plugin shows "800 days ago" and "3", then 60; 40 + 20 appears nowhere. The landing lists only each rule's maximum (release: 25 after one year, 40 after two; commits: 35, 20 or 8).
- Fix: show points beside each raising signal and a total line ("155, capped at 100" for demo-legacy-sdk). Correct the landing tiers. Needs an added `points` field per signal; the score does not change. Saved reports lack it, so handle its absence.
- Evidence: PackageDrawer.tsx SignalGroups; LandingPage.tsx RULES; app/scoring.py
- Command: /impeccable clarify

**[P1] Evidence links are dead ends in the demo**
- Why: following the source is the core claim. Every link goes to an invented example.com page; pull-request and unanswered-issue links both end in `#days`.
- Fix: in-app "Sample source", or non-link text naming what live mode opens.
- Evidence: frontend/src/demo/data.json; PackageDrawer.tsx
- Command: /impeccable harden

**[P1] Browser Back leaves the app when a report is open**
- Why: a report fills a phone screen, so Back is the natural close. Reproduced at 390px: `#/app` with report open -> landing page.
- Fix: set `reportHash(name, tab)` on open and tab change; close to the originating view.
- Evidence: App.tsx openPackage/closeDrawer; route.ts
- Command: /impeccable harden

**[P2] The demo never shows the main job**
- Why: job is vetting one package, but the demo has no package search. "numpy" in the watchlist search says no packages match.
- Fix: lead with the same search component using sample suggestions; explain that real checks need the live app.
- Evidence: App.tsx `intro`; OverviewView.tsx
- Command: /impeccable onboard

**[P2] Dead ends take up prime space**
- demo-new-dependency opens a red error; AI tab says "sample investigation" above "No reviews yet"; Projects leads with an import box that cannot import; Research is mostly dashes and the tour stops there.
- Fix: neutral "Not checked yet" state; hide the sentence when empty; one-line import note below projects; use the tour step for the AI quote or the score sum.
- Evidence: PackageDrawer.tsx; ProjectsView.tsx; ResearchView.tsx; tour.ts
- Command: /impeccable distill

## Persona red flags

- Recruiter: landing never names the author, FastAPI or React; GitHub only in the footer; tour skips the History and AI tabs.
- Jordan: "Alerts 3" and "Needs review 3" are the same packages; "Average score 37" is unexplained.
- Casey: Back exits the app; 34px close button at top right; "Alerts" and "Not checked" filters off screen.
- Alex: 29 Tab stops before the first row; two per row for the same action.

Cognitive load: moderate, 3 of 8 failed (minimal choices, working memory, single focus).

## Minor observations

- "This is a picture of the overview" explains the page, not the product.
- "All sources" repeats links beside each signal.
- No sample package improves over time.
- Column widths shift when filtering.
- Small targets: summary numbers 10-19px wide; risk-chart buttons 17.5px wide at 390.

## Questions to consider

1. If a recruiter opens one screen, should it be the overview or a single report?
2. Would one real, dated package with working GitHub links persuade more than twelve fictional ones?
3. Does Research & Data belong in the demo's main navigation when most of it is blank?

Not checked: live mode, screen readers, real phones, slow connections, 200% zoom.
