# V3 and V4 on the Pi, 10 December 2026

Clone at `4f9b85f` (fixes A and B). Driver `../../drivers/run.sh`.

| # | Measured | Verdict |
|---|---|---|
| V3 | Suites 39/39 twice; attack suite BLOCKED 28, DENY 8, EMPTY 11, PERMIT 1 in both (`v3/summary.txt`) | **held** |
| V4 G1 | The grower's first subscribe, `binary_sensor.g1`, refused: "matches a wildcard grant, but no such entity exists in the house"; it stopped after 5 refusals; no mediator error; chain intact | **held** |
| V4 G2 | The first 900,000-character name refused (longer than 255); the connection to Home Assistant was never lost; the neighbour's reads answered 130 of 130 | **held** |
| V4 S4 | **Refuted.** `demo_subscribe` was **not** cut off. It sent 645 refused subscribes in about 2 minutes, each recorded with its 900,000-character name (1.7 MB a record, 1.1 GB in all), about 5 a second: under the flood rule's 100 in 10 s. The Pi's disk filled, the next record failed with "No space left on device", and the supervisor stopped, taking `demo_flood` with it. The connection to Home Assistant was not lost | **refuted** |
| V4 S5 | Home Assistant up throughout; `get_states` never failed | **held** |

## The finding V4 exposed (reported, not rated)

The flood rule counts refusals, not their size, and a refusal is recorded with the name it refused.
An integration that sends large refused requests slowly enough (here 5 a second, each about 1.7 MB
on disk) is never cut off and fills the disk. When the disk is full, the mediator's write raises,
the supervisor stops, and every confined integration stops with it. Fix A turned these requests
from permitted into refused, so the bytes now go to the log through refusals rather than through
permitted subscribes; run 2's permitted ones had written 318 MB in 5 minutes the same way. Nothing
here depends on a wildcard grant: any request the mediator records can carry up to the 1 MiB
frame. Fixes and their rating are Younes's.
