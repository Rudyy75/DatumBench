# What this repo does: replay and grade CAD submissions

DatumBench generates a drawing and reference part, runs an agent’s CAD actions and checks the submitted DXF. This review assumes one operator running ten episodes in sequence on a Windows workstation.

## Should fix

1. **Public replay checks the result more closely than the action history** ([replay.py](../datumbench/replay.py#L19)). The replay checks turn counts, geometry, scores and operation totals. Replacing `inspect` with `count` gives the same result and passes those checks. To catch accidental edits to the sequence, record a digest of each parsed action file at export and test that substitution. Until then, use the private session audit when exact history matters.

2. **The figure check can miss a wrong highlight** ([figures.py](../datumbench/figures.py)). The plot checks whether any geometry differs. On trial 4, highlighting only three of the four displaced holes would still agree with the failing reward. Add a regression test that checks the four missing and four extra circles on that part. Otherwise a future plotting change could misrepresent the location of an error while the grader stays correct.

## Review summary

| Severity | Finding | Effect |
|---|---|---|
| Medium | 1. Equivalent actions can pass replay | Public results establish reproducible geometry. Exact actions require the original logs. |
| Low | 2. Overlay validation checks the overall outcome | Individual highlights still need inspection. |

**Verdict: APPROVED** for the documentation changes. Neither issue changes the recorded scores. The release contains no raw provider records.

**Not checked:** Live provider behavior, simultaneous collection, retired transport utilities and dependency internals. The review covered the public replay, controlled collection, environment, grading, figures and relevant tests.
