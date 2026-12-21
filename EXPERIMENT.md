# Controlled datum study v1

## Question and sample

Does referencing the upper-left square center to a mounting hole change nominal reconstruction success relative to referencing it to the outside edges? The hypothesis is lower success and lower square-center recall with hole references because both coordinates require an extra datum transfer. Report either direction. This is a descriptive study of five reviewed designs, not a blind held-out sample. The three Fluxpad attempts are separate. No result from this series will be used to select or replace a drawing.

Each part supplies two 4680 × 2880 PNGs of one identical DXF. A gives offsets right and down from the upper-left envelope. B gives offsets from the upper-left mounting hole center. Only those values and their associated dimension marks differ. The contrast includes the arithmetic and local visual changes that follow from switching the datum. It cannot isolate a cognitive cause.

## Allocation and collection

Use one fresh attempt per image and one session per attempt. Shuffle the alphabetical design list once using Python Random(20261220), then draw the starting condition with randrange(2), where 0 means A. Alternate conditions across two copies of the shuffled order. Partners are five slots apart. Three designs receive B first and two A first. Ten slots give five paired observations. There is no repeat-based estimate of model variability.

Use the exact protocol-controlled-v1.json prompt, model, packages, inputs and source hashes. The task identifier is the design/variant path in the order list. Local absolute paths are excluded from the portable freeze. The runner checks them against tasks/controlled_v1. Use Hydrogen High only, through agy 1.6.1 ACP. Use direct inline PNG blocks, an empty temporary workspace, a fresh profile, default mode, denied file, command, URL and MCP tools and no external servers. Configuration metadata must match before the first prompt and on subsequent configuration updates. This is application-level isolation on the host account. It does not prove provider-side image resolution or OS containment.

Use 60 replies, 300 attempted operations and 32 per batch. Only explicit submission earns credit. The same document persists until reset or termination. Malformed replies cost one operation. Charge an oversized batch up to the remaining allowance. A rejected operation leaves earlier valid edits intact. Renders return only the current document. The evaluator retains raw ACP events and requests, actions, feedback, scores, usage, elapsed time, saved geometry and before/after quota evidence.

A response has 360 seconds and the session has 1,800 seconds. Check both quota windows before starting. Stop on depleted quota. Add reported per-prompt totalTokens once, keeping cache and thinking counts separate. Above two million reported tokens in a session, stop before applying that reply. This check cannot cap an in-flight request.

Run one approved slot at a time. Inspect the first completed record and its replay before continuing. Never retry, resume, overwrite, replace or silently switch models. Stop on protocol drift, invalid accounting, time or token cutoff, authentication, transport, image_unavailable, unexpected tools, identity, workspace, cleanup, CLI or replay failure. Preserve the attempt ungraded. Report the number and reason for each exclusion and any remaining unrun slots. An incomplete series has no primary estimate. No stopping based on observed performance.

## Scoring and analysis

Use development.grade with 0.05 mm inclusive tolerance, 1e-9 mm numerical slack and reference-only origin normalization. A submitted artifact earns one only on a strict pass. Invalid geometry and operation or turn truncation earn zero. Infrastructure incidents remain ungraded. No Fluxpad comparison or progress signal is used for reward.

The primary endpoint is the mean of B minus A binary rewards across the five complete pairs. Report the five individual pairs, success counts out of five and both discordant directions. Negative differences favor edge references. The prespecified secondary endpoint is the mean paired difference in square-center recall. Recognize axis-aligned square contours that fill their envelope and have equal side lengths within 1e-7 mm. Match centers one-to-one by maximum cardinality within 0.05 mm Euclidean distance plus numerical slack, without alignment or a size requirement. Divide matched centers by expected squares per drawing. Missing, invalid and truncated geometry gives zero recall. Also report predicted counts. Size and other defects remain subject to strict scoring.

Report defects, opening precision and recall, origin, units, profile errors, renders, rejected actions, malformed replies, turns, operations, elapsed time and tokens per attempt where available. Report unmeasurable distances as missing. Avoid treating squares or paired drawings as independent samples. No significance claim or inference to untested designs. Any additional measurements or plots are exploratory.
