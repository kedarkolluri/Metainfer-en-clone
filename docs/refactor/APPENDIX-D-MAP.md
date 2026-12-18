# Appendix D → WP mapping (5.2.5)

> This table answers "which WP each of Appendix D's 21 steps lands in, and whether it is verifiable now". It supplements the progress table
> and does not replace `PROGRESS.md`; status follows the code on `refactor/v2` and `npm test`.
> Generation baseline: `2c50c54` (eighth independent re-check round); the status of 1.3 is corrected per §26 and no longer claims done.
> Step numbers come from QA Appendix D (L1965–2009).

| Appendix D | Content | WP / commit | Status | Acceptance evidence |
|---|---|---|---|---|
| 1.1 | `report.summary ≤ 500` (schema + prompt) | P6.6 / `5f2ec13`; `host/runtime.js` `REPORT_LIMITS` | done | `trace-selftest`: 500-char truncation, headline derivation, prompt states the limit |
| 1.2 | Explicit truncation (`shown/total`) | P4.3 / `f67348f`; `_truncated` | done | `surface-bounds-selftest`, `dag_walk` byte limit |
| 1.3 | Add `elapsed` / `lastActivity` to `running` | P4.5-K8 (todo), **no in-turn implementation** | **FAIL (unfinished)** | `host/runtime.js` `onSessionEvent` still only handles `turn/end`; assistant/tool activity within a turn does not move `lastActivityAt`. Lifecycle write points only cover start/finish/escalate and cannot pass for 1.3 |
| 1.4 | Slimmer snapshots (focus 8 + index) | P1.4-Q6 / `a03b72f` | done | `context-selftest`: 500 nodes <12 KB, size does not grow with N |
| 2.1 | Single definition of `runnable` (excludes deferred) | P2.1 / `8be444c` | done | `runnable-selftest` |
| 2.2 | `dispatchOnce` (no LLM) + derived queue | P2.2 / `8be444c` | done | `dispatch-once-selftest`; 100k/5k bench |
| 2.3 | Low-water pre-trigger + debounce | P2.3 / `0170092` | done | `low-water-selftest` |
| 2.4 | Review lease (review claim) | P2.4 / `d8565d6` | done | `review-claims-selftest` |
| 3.1 | Action allow-list (issue 0001) | P8.1 / `218fe32` | done | `policy-selftest` 5×6 matrix; `tool-surface-selftest` |
| 3.2 | Priority 4-tuple + commit point | P8.2 / `218fe32` | done | `priority-selftest`; `node/priority_changed` |
| 3.3 | `dag_map` / `dag_walk` / `dag_diff` | P3 / `218fe32` | done | `tool-surface-selftest` |
| 3.4 | claim + basis + intent log | P3 / `9bdd581` | done | `intent-selftest`; `state-events-selftest` |
| 4.1 | Expert descriptors + performance metrics | P4.x / `66d9ffe` | done | `experts-selftest` |
| 4.2 | Similarity recall (pure function) | P4.x / `66d9ffe` | done | `experts-selftest` |
| 4.3 | curator (read-only/nominate-only) + false-kill circuit breaker | P4.x / `66d9ffe` | done | `experts-selftest`; `curator_outcome` |
| 4.4 | Creating a child node auto-withdraws defer | B20 | done | kernel `node.create` withdraws the pending nomination |
| 4.5 | Expert library UI (hire/fire/drain) | — | **partial** | Host API has hire/drain/fire; a standalone expert library panel still belongs to 5.3.6/UI capability and is not counted in this row |
| 5.1 | Claims as predicates + synchronous validation | P5.1 / `678981a` | done | `claims-selftest` (7 predicates, C7, B27) |
| 5.2 | `dispute` table + adjudicator mapping + timeout default | — | **missing** | No dispute table; intents/appeals are the currently executable substitute |
| 5.3 | Prediction-error retrospective | — | **missing** | No prediction record table |
| 5.4 | Layered review (if needed) | D7 decision | **not needed** | D7 explicitly rules out a fixed three-level hierarchy; this row is not an implementation gap |

## Ordering ruling for 5.2.2 / 5.2.3

The plan chose **kernel-first** (P1 is a hard prerequisite). Not all four steps of stage 1 are done:

- 1.1 → P6.6 (report 500/headline 300) **done**
- 1.2 → P4.3 (`_truncated`) **done**
- 1.3 → P4.5-K8 (todo) only covers lifecycle write points; **in-turn activity is still unimplemented**, and this table marks it **FAIL** explicitly
- 1.4 → P1.4-Q6 (snapshot budget) **done**

So the 5.2.2 ruling is "kernel-first, with 1.3 of stage 1 still unfinished", not
"1.1–1.4 all landed". The benefit is verified by `context-selftest`, `snapshot-size-selftest`
and `scale-selftest`; the 1.3 gap is left to a later WP and is not passed off as done in this round.

## Ruling on 5.2.4

Appendix D 5.4 "layered review (if needed)" conflicts with D7 "no fixed three-level hierarchy". The design decision is
D7; 5.4 is marked **not needed**, no WP is created, and "no layered review" is not counted as an implementation gap.
If a hierarchy is to be restored in the future, D7 must be changed first and B11/B12 evidence added; just adding a P number is not enough.
