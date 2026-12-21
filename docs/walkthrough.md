# Release review

Scope covers the move into `datumbench/`, test fixtures, public replay, figures and published evidence. The earlier implementation review follows for context.

| Severity | Finding | Resolution |
|---|---|---|
| Blocker | None outstanding | All original frozen modules, protocol files and dependency pins moved unchanged. |
| High | The original report command stops at the excluded third attempt. Raw sessions also contain private identifiers. | Publish only CAD action batches, scores, checksums and selected metrics. Use the offline replay for the ten scored submissions. Keep the original attempts separate. |
| High | Moving files can invalidate source hashing and subprocess paths. | Keep frozen modules together, run historical audits from their directory and resolve test executables from the repository. Recheck the original freeze and all ten private replays. |
| Medium | Reversed DXF endpoints falsely appeared as errors in the first overlays. | Compare geometry in absolute coordinates and fail figure generation on disagreement with the trial outcome. Figures are diagnostic. The strict grader remains authoritative. |
| Medium | The historical pilot requires external drawings. | Skip only fixture-dependent tests in a checkout without the asset folder. Run the full suite separately with the original pair. |
| Low | Exact rendering hashes can change between platforms. | Document the tested interpreter, platform and pinned packages. Report drift instead of relaxing the check. |

**APPROVED** for offline sharing. The public workflow checks reproducibility of geometry and rewards. It cannot authenticate provider telemetry. No live runner was launched for this review.

---

## Earlier implementation review

What this repo does: DatumBench turns a drawing into a sequence of CAD actions and compares the saved DXF with a private reference. This audit assumes one Windows operator, one local process per attempt, at most 60 replies and 300 operations per session, with ten sessions run sequentially.

# Controlled-study code review

Reviewed the project instructions, both protocols' paths, requirements, prior smoke and MCP entry points, ACP configuration and event handling, task creation, grading, replay, reporting, pending changes and tests. The findings below describe the starting risks and the separate cleanup. Historical code and historical artifacts remain pinned.

## Must fix

1. **The pilot applies the wrong scoring rules to new parts** (`acp_pilot.py:121`, `episode.py:92–100`).
   - **What this is:** The pilot requests the plate comparison and uses the frozen grader.
   - **Problem:** Its comparison assumes 14 mm squares and its original tolerance buffer rejects a valid 0.03 by 0.04 mm shift.
   - **Fix:** The new session calls the development environment and retains a separate center measurement. The pilot keeps its original behavior.
   - **If we skip it:** The official score can disagree with the reviewed acceptance rule.

2. **The old placement comparison only accepts four squares** (`compare_pilot.py:16–33`).
   - **What this is:** The original report tries every possible ordering of four openings.
   - **Problem:** A correct 26-square yoke triggers its count check. Removing that check alone would try 26 factorial orderings.
   - **Fix:** The study reuses the one-to-one matching algorithm in grade.py with a center-distance threshold. A test displaces one of 21 squares by 3.25 mm.
   - **If we skip it:** A valid study run cannot be summarized reliably.

3. **A regenerated reference could break the freeze** (`panels.py:109–123`).
   - **What this is:** File hashes include DXF metadata.
   - **Problem:** Creation time was written before fixed metadata was enabled. Two class declarations also changed order across Python processes.
   - **Fix:** Enable fixed metadata before document creation and order the last class deterministically. Compare new references against the reviewed geometry.
   - **If we skip it:** Another checkout can create identical parts with different input hashes.

4. **The old quota reader accepts conflicting readings** (`pilot.py:102–107`).
   - **What this is:** The CLI reports remaining fractions by window.
   - **Problem:** A duplicate bucket can replace zero with a positive balance. Values above one also pass a positivity check.
   - **Fix:** The controlled reader rejects duplicate, absent, nonnumeric, nonfinite and out-of-range evidence. Zero before a prompt stops the attempt.
   - **If we skip it:** An attempt can begin on invalid accounting evidence.

## Should fix

5. **Two valid actions can belong to the wrong image** (`controlled.py:47–89,105–159,235–278`).
   - **What this is:** All parts use the same public instructions and two folder names.
   - **Problem:** A manifest with only the name edge cannot distinguish two designs. An otherwise valid transcript may be associated with the wrong part.
   - **Fix:** Bind each slot to its full relative path, prompt and hashes. Check the bytes before sending. Rebuild the request sequence from the recorded replies and compare every request, score and CAD entity.
   - **If we skip it:** A swapped drawing can be counted in the wrong pair.

6. **Replay kept a redundant copy of every request** (`controlled.py:159–183`).
   - **What this is:** ACP replay rebuilds inline base64 images.
   - **Problem:** An in-memory output stream held the entire outgoing transcript even though requests were already written to disk.
   - **Fix:** Replay sends the unused output stream to the OS null device and compares the stored requests.
   - **If we skip it:** Render-heavy replays use additional memory proportional to the transcript.

7. **Scripted tests regenerated the same ten sheets twice** (`conftest.py:6–10`).
   - **What this is:** The drawing tests and the session tests require the same immutable temporary inputs.
   - **Problem:** Separate setup duplicated rendering and increased test time.
   - **Fix:** A session-scoped fixture prepares them once. Each test still uses independent writable run directories.
   - **If we skip it:** The suite pays for another complete render pass.

## Thermo Nuclear review

| Severity | Findings | Resolution |
|---|---|---|
| Blocker | None remaining | The new path is separate from historical collection. |
| High | 1–4, scoring, matching, reproducibility and accounting | Addressed in the controlled path with offline checks. |
| Medium | 5–6, task binding and replay memory | Addressed. |
| Low | 7, duplicate setup | Addressed. |

No new dependencies. No file approaches the 1,000-line gate. Command dispatch, transport, scoring and analysis have distinct functions. The maintained seam is the existing ACP client and public CAD interface. The previous runner is retained because the historical freeze hashes it.

Verdict: **APPROVED** for offline readiness. Live use requires separate approval and runtime checks.

Lean: -0 additional lines, -0 dependencies proposed. The reviewed cleanup is already applied.

Not checked: No live provider, account, network, provider-side raster handling or OS containment test. The review covered active paths in depth and sampled retired smoke utilities and their tests. It did not inspect the vendor ZIP, dependency implementations beyond the relevant DXF class writer, or private account files. No smaller confirmed findings were omitted.
