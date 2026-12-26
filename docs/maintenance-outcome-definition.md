# Maintenance outcome definition

This definition is for historical evaluation. The app's current 0–100 score remains a heuristic warning score; it is not a probability of abandonment.

## Unit and prediction window

- **Unit:** one Python package and its resolved source repository at one monthly observation date `t`.
- **Prediction window:** the 12 calendar months after `t`, ending at `t + 12 months`.
- **Feature cutoff:** a feature is allowed only when its underlying event was public by `t`. The outcome window is `(t, t + 12 months]`.
- **Unknown:** if the source history needed to establish an outcome is incomplete, leave the label unknown and exclude that row. No recorded event is not automatically a negative label.

## Keep two outcomes separate

These measure different things and must not be merged into a single “abandoned” label.

### 1. Documented shutdown event

Positive when, during the prediction window, an authorized project maintainer or owner makes a dated public announcement that the package or repository is being deprecated, discontinued, or archived, or the repository is archived with a trustworthy archive date.

Save the event date, event type, source URL, and the author's maintainer role. A present-day `archived = true` flag does not reveal when archiving happened; without a dated event it cannot label earlier observation dates. A package marked inactive today also cannot be assumed to have been inactive at a past date.

Negative only when the full 12-month window has adequate source coverage and no qualifying event is found. Otherwise unknown.

### 2. Sustained inactivity proxy

Positive only when **all three** conditions hold throughout the full 12-month prediction window:

1. No new release is published on PyPI.
2. No non-bot commit is made to the repository's default branch.
3. No non-bot issue or pull-request comment or review is posted by an account GitHub identifies as `OWNER`, `MEMBER`, or `COLLABORATOR`.

This is a deliberately strict activity definition. It describes a year with no observed release, code change, or maintainer response; it does not prove abandonment. A healthy, stable project could meet it. A positive documented shutdown event is tracked separately even if activity continues during a transition period.

Negative when at least one of the three activities is observed during the fully covered window. Unknown when coverage is incomplete, repository ownership cannot be resolved, or maintainer authorship cannot be established well enough to evaluate the third condition.

## Historical backtest rules

- Store each source event with its original timestamp and source URL.
- Filter releases, commits, comments, reviews, and announcements by event timestamp. Do not use today's repository archive flag or today's edited discussion text to claim what was knowable at an earlier date.
- For each monthly observation, calculate the existing heuristic score using only data available by that observation date. Compare its warning threshold with a simple baseline: no default-branch commits in the preceding six months.
- Keep all rows from a package in the same evaluation fold. Report package-level results as well as overall results.
- Report the documented shutdown outcome and inactivity proxy separately, including the number of positive, negative, and unknown rows. Do not describe either proxy as verified abandonment.

## Dataset fields to use

Keep the existing `documented_status_event_in_next_12_months` target for documented events. Keep `inactive_proxy_at_12_months` for the inactivity proxy, but revise its construction to use the three conditions above and leave incomplete windows blank. Preserve an event type, event date, source URL, and coverage/completeness indicator for auditing.
