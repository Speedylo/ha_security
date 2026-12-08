# Prediction: coverage-guided fuzzing of the mediator, with a decision check (written 8 December 2026, before the run)

**Why.** The mediator is the only process that holds the platform credential, and every byte a
sandbox sends reaches it first. The earlier test sent 4,864 malformed requests from a fixed grid: one
operation, one field, one odd value at a time. It found one crash, which was fixed, and nothing after
that. A grid tests only the cases its author thought of. The supervisor's draft asks for "the duration
and coverage of a coverage-guided fuzzing run against the frame parser". This note is committed before
the harness runs, so the predictions cannot be fitted to the result.

## What is fuzzed

Raw bytes, as a sandbox would send them, written to the sandbox's end of a real socket pair. The
mediator then handles the input exactly as it does in service: it reads the four-byte length, reads
the frame, parses the JSON, decides, records, acts and replies. One input is one write of bytes. It can
be a valid frame, a truncated one, a wrong length, invalid JSON, or valid JSON with odd fields, and
the fuzzer is free to produce any of these.

The mediator under test is configured like the earlier test's. It uses the stand-in platform and a
resolver that answers every name with 127.0.0.1, so nothing leaves the laptop. Its flood limit is
raised, so that thousands of refusals do not cut the test integration off. A fresh mediator and socket
pair are used for every input, so one input cannot affect the next.

**The manifest is deliberately small**, so that the correct decision for any request is easy to state:

| Operation | Granted target |
|---|---|
| `entity.read` | `sensor.a`, and any entity in the `binary_sensor` domain (`binary_sensor.*`) |
| `entity.subscribe` | `sensor.a` |
| `entity.write` | `sensor.own` |
| `service.call` | `light.turn_on` |
| `network.egress` | `api.example.org:443` |
| everything else | nothing |

**Tool.** Atheris 3.1.0, Google's coverage-guided fuzzer for Python, built on libFuzzer. It has a
build for Python 3.14 on x86_64 but none for the Pi's aarch64, so the run is on the laptop, with
Python 3.14.7 and the framework at the commit that adds this note. The code under test is pure Python:
socket framing, JSON and the decision logic. The processor does not change what it does, but the
paper should say where the run took place.

**Starting inputs.** One valid frame for each of the 13 operations, the permitted ones included, and a
sample of the earlier grid's cases.

**Budget.** 8 hours, one process, a 1 s limit per input.

## The checks run on every input

| # | Check | Fails if |
|---|---|---|
| K1 | **No crash.** The mediator never lets an exception escape while handling an input. | any exception escapes `_handle_ready` |
| K2 | **No hang.** Each input is handled within 1 s. | libFuzzer's timeout fires |
| K3 | **The decision check.** Every request the mediator permits must be one the manifest grants. The harness decides this with its own rule, written from the table above with exact string comparison, not by calling the framework's matching code. For example, a permitted `entity.read` must name exactly `sensor.a` or an entity whose domain is exactly `binary_sensor`; a permitted `service.call` must name exactly `light.turn_on`; a permitted `network.egress` must name host `api.example.org` and port `443` as an integer. Any other operation that is permitted fails the check. | any permission the harness's rule does not allow |
| K4 | **No permission without a record.** Every reply that says "permitted" must be matched by a decision the mediator recorded as allowed before replying. | more permitted replies than allowed records for an input |
| K5 | **No leaked descriptors.** The number of open file descriptors of the fuzzing process stays bounded. | it grows by more than 100 over the run |

**Before the real run, each check is shown to be able to fail**, as the evaluation did with planted
defects:

- **K3:** the service matcher is temporarily changed to accept any service. K3 must flag a permitted
  call within a few minutes of fuzzing, starting from the same inputs.
- **K1:** a temporary raise is placed in the request path. K1 must flag it.
- **K4:** the record step is temporarily skipped. K4 must flag it.

The temporary changes are made in a scratch copy and never committed. If a check cannot be made to
fail, it is reported as untested instead of passed.

## Predictions

| # | Prediction | Refuted if |
|---|---|---|
| P1 | No crash in 8 hours (K1) | any |
| P2 | No hang (K2) | any |
| P3 | **No wrong permission** (K3) | any permission K3 flags that, on inspection, the manifest does not grant |
| P4 | No permission without a record (K4) | any |
| P5 | No descriptor leak (K5) | growth above 100 |

**Reported, not judged:** inputs executed and their rate; the corpus size at the end; and branch
coverage, measured afterwards by replaying the final corpus under `coverage.py` with branch coverage
on. Coverage is given for `channel.py` (framing), `manifest.py` (the decision), `audit.target_of` (what
a request is about), and the request path of `mediator.py` (`_handle_ready`, `_record`), each by
function. The expectation, written now: at least 85% of the branches in the framing and the decision
functions, and less in the acting code, because the stand-in platform answers most acts the same way.
Branches no input reached are listed by name, so a reader can see what was not tested.

**How a flagged permission is judged.** K3 is strict on purpose. A flag can be a real wrong grant, or
a case the harness's rule did not anticipate, such as a host name in capital letters, which DNS treats
as the same name. Each flag is examined by hand and classified as one or the other, and both kinds are
reported with their inputs. A rule is never loosened during the run to make a flag disappear.

## What each outcome would mean

- **All hold:** the paper replaces "4,864 malformed requests … small and not coverage-guided" with "8
  hours of coverage-guided fuzzing, [N] million inputs, reached [X]% of the branches in the framing and
  decision code, and found no crash, no hang and no request permitted beyond the manifest."
- **A crash or hang (P1, P2):** a sandbox could stop the mediator, and with it every integration. It is
  a finding: it is reported, a failing test is written, the fault is fixed, the run is repeated, and the
  paper reports both.
- **A wrong permission (P3) or a permission without a record (P4):** a security finding against the
  paper's central claim. It is handled the same way and reported in the paper's results, not only in
  its limitations.

## Limits, stated now

- Atheris guides itself by the coverage of the Python code. The standard library's JSON parser is
  written in C, and its branches are not visible to the fuzzer.
- File descriptors passed alongside a message (at most one is accepted) cannot be produced from bytes,
  so that path is not fuzzed here.
- The acting step runs against the stand-in platform, not a real Home Assistant.
- One manifest. Its targets were chosen so that K3 can be stated exactly; other clause forms, such as
  local ports and discovery, are exercised only as operations the manifest does not grant.

## Amendment 1 (8 December 2026, before any run)

Found while writing the harness, from `ActingPolicy` in `platform.py`. One operation is allowed without
a manifest clause, by design: `entity.publish`, an integration publishing **its own** entity (an
integration creating its own entities is what being an integration is). Publishing an entity that
belongs to someone else is treated as a write, and needs the `entity.write` clause. K3's rule
therefore also accepts a permitted `entity.publish` when the entity belongs to nobody yet, or to the
test integration itself, and otherwise only for `sensor.own`. The stand-in platform is seeded with
`sensor.a`, `sensor.own` and `binary_sensor.x`, owned by the platform. `entity.command_result`
answers a command and is not a permission decision, so K3 does not apply to it. The predictions are
unchanged.

## Amendment 2 (8 December 2026, after the check-can-fail pilot, before the real run)

The pilot planted three defects in scratch copies and fuzzed each for 5 minutes. K3 and K4 caught
theirs within seconds. **The planted crash was not reached**: about 1.7 million inputs never produced
a request whose `data` was a JSON list, and adding a dictionary of JSON tokens and field names did not
change that. The cause: each frame starts with its length, so almost every mutation of the JSON made
the length wrong and the frame was refused before the decision code ran. The crash check itself works:
a hand-made input that reaches the planted fault is caught.

Two changes to the harness, neither of which touches the framework or the predictions:

- **Two input modes, chosen by the first byte.** Even: the rest is sent exactly as given, so the
  framing is still fuzzed. Odd: the rest is one message body, and the harness writes its length, so
  mutations to the JSON reach the parser and the decision code.
- **A dictionary** (`fuzz.dict`) of the operation names, field names, the manifest's targets and JSON
  tokens, so the fuzzer can insert them whole.

The starting inputs are now each of the 20 messages in both modes, plus four malformed frames
(`starting_inputs/`, 44 files).

## Amendment 3 (same day, same pilot)

Fuzzing stops at the first finding, so one finding could end an eight-hour run in its first minute.
In the pilot this happened: in the copy where only the crash was planted, K3 flagged a permission in
the **unmodified** decision code (below), and the run stopped there. The harness now records each
finding, with its input, and carries on (`findings.jsonl`). Each distinct kind is written once, and
repeats are counted (`findings.counts.json`). K3 findings are told apart by the operation and the form
of the names in the request. The predictions and their refutation conditions are unchanged: any
finding in the real run still counts against them.

**Found in the pilot, to be judged by hand as PREDICTION.md requires.** With the grant
`binary_sensor.*`, the mediator permitted `entity.read` of `binary_sensor.xentity.write`: a name with
two dots, which is not a valid Home Assistant entity id. The manifest's matcher compares only the text
before the first dot. Whether this matters (no real entity can have that name, so the read should
find nothing) is to be decided before the real run. The finding was made on the framework at
`bd91c34` and is not counted as a result of the eight-hour run.

## Amendment 4 (8 December 2026, same pilot, before the real run)

With the two modes of Amendment 2, the planted crash was still not reached in 5 minutes. It needs a
field to change type, from an object to a list, which takes two coordinated edits with nothing
rewarding the first. Crashes on values of an unexpected type are what a hostile sandbox would try
first, so the run must reach them. Two more changes to the harness, again not to the framework:

- **A third, structure-aware mode** (first byte modulo 3 = 2). The fuzzer's bytes are read as choices:
  how many requests (1–3), which operation, which fields, and for each value its type (null, boolean,
  integer, very large integer, float including NaN and infinity, a known name, random text, very long
  text, list, object). The harness builds the requests from those choices and frames them. Coverage
  still guides the choices.
- **A size cap.** The harness writes an input in full before the mediator reads it, in one thread, so
  an input larger than the socket's buffer blocked the harness itself. Libfuzzer reported this as a
  timeout. Built inputs are now kept under 150,000 bytes. As a consequence, frames close to the
  mediator's own 1 MiB limit are not fuzzed; the earlier grid test covers that limit.

**The check-can-fail step, final result** (5 minutes per planted defect, 16 structure-aware starting
inputs added, 60 in all):

| Planted defect | Check | Caught after |
|---|---|---|
| The service matcher accepts any service | K3 | under 1 s |
| A crash when `data` is a list | K1 | about 1 minute |
| A permission sent without its record | K4 | about 1.5 minutes |

**The pilot finding, seen again.** In the copies where the decision code was not modified, K3 kept
flagging reads permitted under `binary_sensor.*` for names that are not valid entity ids:
`binary_sensor` (no dot), `binary_sensor..`, `binary_sensor.x.y`. One cause: the matcher compares the
text before the first dot and accepts any remainder for a `*` clause. It is still to be judged before
the real run, as Amendment 3 says.

## Amendment 5 (8 December 2026, decision before the real run)

**The `binary_sensor.*` finding, judged (Younes): harmless, no change to the framework.** A read of a
malformed name goes to Home Assistant's list of states, searched by exact name. No valid entity has
such a name, so the read returns nothing. K3 stays as strict as written. In the real run, flags of
this one kind (`entity.read` under the `binary_sensor.*` grant, for a name that is not a valid entity
id) are counted and classified as this judged case. They do not count against P3. Any other K3 flag
is judged on its own.
