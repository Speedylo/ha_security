# Capacity under the one supervisor, 10 December 2026

Clone at `8a2a52d`; three rounds of N = 6 then N = 17 (`summary.txt`). Figures from `count*_r*.json`.

| Round | N | Ready / running | PSS per sandbox | Supervisor PSS | Sandboxes + supervisor | MemAvailable at reading |
|---|---|---|---|---|---|---|
| 1 | 6 | 6 / 6 | 139.4 MB | 17.1 MB | 853.4 MB | 2,272 MB |
| 1 | 17 | 17 / 17 | 134.9 MB | 9.8 MB | 2,302.6 MB | 985 MB |
| 2 | 6 | 6 / 6 | 139.9 MB | 19.0 MB | 858.3 MB | 2,410 MB |
| 2 | 17 | 17 / 17 | 135.5 MB | 17.7 MB | 2,320.5 MB | 900 MB |
| 3 | 6 | 6 / 6 | 140.0 MB (139.996) | 19.1 MB | 859.1 MB | 2,379 MB |
| 3 | 17 | 17 / 17 | 135.5 MB | 18.3 MB | 2,321.4 MB | 802 MB |

| # | Verdict |
|---|---|
| K0 | **held.** No "Setup failed" or "Unable to set up dependencies" line in any supervisor log; and every probe, read from (A), reported all ten components loaded (state 10, nothing missing) in every round |
| K1 | **held.** 17 of 17 ready and running in every round; one `confine.supervise` process and one `decisions-*.jsonl`; no restart |
| K2 | **held.** 134.9–135.5 MB per sandbox at 17 (8 December, without the supervisor: 131.7 MB), +2.4% to +2.9% |
| K3 | **held.** 2,302.6–2,321.4 MB with the supervisor, under the 2,430 MB budget by 109–127 MB |
| K4 | **held.** In every round the share at 6 (139.4–140.0 MB) is above the share at 17 (134.9–135.5 MB) |

Reported, not judged: the supervisor-and-mediator process itself is 9.8–19.1 MB (its PSS falls
when more sandboxes share its pages). With 17 integrations the whole confinement, supervisor
included, is 2,321 MB at most; 8 December's figure, sandboxes only, was 2,240 MB.
