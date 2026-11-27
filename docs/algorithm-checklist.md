# Checklist of algorithms: feature to algorithm mapping

For the ALGOCOM video (10 to 20 minutes): App demo, this checklist, benchmarking results. Only the app, its features and its algorithms.

**How to record it.** One row per app feature. For each: the algorithm, where it lives in the code (so it can be checked), its cost, the evidence (test or benchmark), and what to click in the demo. Show this table as one slide, then do the demo cue of each row in order. Status is `Yes` (runs in the game), `Partly` (runs, with a stated difference) or `Support` (not one of the two core engines, but a real algorithm the app uses).

## A. Core engines (the two algorithms in the Milestone 1 proposal)

| # | App feature | Algorithm | Where in the code | Time | Follows the proposal? | Evidence | Demo cue |
|---|---|---|---|---|---|---|---|
| 1 | Each AI teammate remembers only what fits its token budget | E1: 0/1 knapsack, dynamic programming (exact) | `pbl_engine/engine/context_chaining.py: select_segments`; used by `src/fixit/engines/e1.py: select_segments`, called from `gateway/chat.py`, `gateway/drama.py`, `gateway/gateway.py` | O(m·R) | Yes | `pbl_engine/tests`, `tests/test_engines_real.py`; optimal vs exhaustive search | Instructor, Engines tab, E1 workbench: run exact mode, show chosen segments and `dp_cells` |
| 2 | Long chats still answer fast | E1: density greedy with gap bound; `auto` picks exact below 2×10⁶ cells | `context_chaining.py: select_segments_greedy`, `select_context`, `estimate_cells` | greedy under 1 ms | Yes | Benchmark endpoint, notebook timings | Engines tab, Benchmark: greedy vs exact, show the switch policy |
| 3 | What a teammate may remember depends on the stage | E1: finite-state stage machine plus eligibility map | `context_chaining.py: advance`; `engines/e1.py: can_transition`; `rules/reducer.py:842` | O(1) | Partly: the engine has PLANNING, STANDUP, BUILD, REVIEW; the game adds RETRO edges itself in `ALLOWED` | `test_state_machine`, `tests/test_engines_real.py` | Move a run Planning to Standup to Build, try an illegal jump and show it refused |
| 4 | Which line of history matters most | E1: relevance model v = 0.4·e^(−ln2·age/20) + 0.2·stage match + 0.4·flag | `engines/e1.py: relevance` | O(n) | Yes (same formula as the paper) | formula in Milestone 1, Task 1 | Show relevance values in the E1 workbench |
| 5 | "Did the team learn?" (instructor class view) | E2: normalized gain (Hake improvement, Marx and Cummings loss) | `pbl_engine/engine/learning_gain.py: normalized_gain`, `cohort_summary`; `engines/e2.py: learning_gain` | O(N) | Yes | `pbl_engine/tests` | Engines tab, E2 workbench: class gain and individual gains |
| 6 | Is the gain real or luck | E2: bootstrap 95% confidence interval (Monte Carlo) | `learning_gain.py: bootstrap_ci` | O(L·N + L log L) | Yes | seed gives the same interval every time; benchmark table of draws vs ms | Same workbench: change the draws, show the interval and the warnings |
| 7 | Process score cannot be gamed by repeating one behaviour | E2: saturating accumulator, each category capped by its weight share | `learning_gain.py: ProcessAccumulator`; `engines/e2.py: saturating`; shown in the run summary (`api/app.py`, `process_saturating`) | O(1) per event | Partly: it runs beside the game's linear `process_score`, which still decides the Grade, so balance does not move | `tests/test_engines_real.py` | E2 workbench "Process score from a real run": linear vs saturating curve |
| 8 | One entry point for both engines | Request router with validation and limits | `pbl_engine/engine/solve.py: solve`; `POST /api/v1/algorithm/solve`; JSON schemas in `pbl_engine/schemas` | O(1) plus the engine | Yes | `test_responses_conform_to_response_schema` | Not needed in the video; mention the schema validation in one sentence |
| 9 | Live proof that the real engines run | Call recorder and feed (timing of each call) | `engines/real.py: record`, `feed`; `GET /api/v1/instructor/engines/feed` | O(1) | Yes | the Engines tab live feed | Play a few chat lines, watch E1 calls appear in the feed |

## B. Other algorithms the app uses (mention in 30 seconds, they show the app is engineered)

| # | App feature | Algorithm | Where | Status |
|---|---|---|---|---|
| 10 | Classroom what-if simulation (admin) | Discrete-event simulation, binary-heap event queue, Poisson arrivals (exponential gaps) | `src/fixit/sim/des.py` (`heapq`), `sim/model.py` | Support |
| 11 | Passwords | Argon2id hash | `api/account.py`, `api/app.py` | Support |
| 12 | Sign-up, login, reset: bot check | Self-hosted CAPTCHA, HMAC-signed, single use, 5 minute expiry | `api/captcha.py` | Support |
| 13 | Spam clicking and VPN abuse | Sliding-window rate limiter, VPN-like detection (listed range, shared address, address hopping) | `api/app.py: _rate`, `api/vpn_limit.py` | Support |
| 14 | Emails and names in the database | Field encryption plus a blind index for lookups | `store/db.py` (`PiiCipher`) | Support |
| 15 | Old logs and accounts | SQL retention and archiving, dormant-account policy | `tools/maintain.py`, `docs/retention-policy.md` | Support |
| 16 | Instructor codes | Random 6 digit code from the entropy pool, global wrong-guess lockout | `api/entropy.py`, `api/admin_routes.py` | Support |

## C. Honest limits to say out loud (the guide asks to separate implemented from planned)

- The pilot with 8 to 10 students (pre/post test) is a plan. In the app, E2 runs on a synthetic cohort or on the real cohort's first and latest runs, so say "demonstrated", not "pilot result".
- The proposal's measured timings come from the notebook on a free Colab CPU. Re-measure on this PC with the Benchmark button before quoting numbers.
- The Grade uses the linear process score. The saturating score is shown next to it and is not the graded one (row 7).
- The relevance weights (0.4, 0.2, 0.4) are design values, not tuned on pilot transcripts.

## D. Suggested video order (about 15 minutes)

1. 1 min: title, team, the two engines.
2. 6 min: app demo (play a run, chat with the AI team, stage changes).
3. 3 min: this checklist as one slide, then jump to the Engines tab for rows 1, 2, 5, 6, 7.
4. 3 min: benchmark (exact vs greedy, bootstrap draws vs time) with the real numbers.
5. 2 min: other algorithms (rows 10 to 16) and the limits in section C.
