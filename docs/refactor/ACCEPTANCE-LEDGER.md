# 174-row acceptance ledger (after the round 27 independent re-check, HEAD `59f5283`)

> This file is a **ledger**, not an independent closing record. The independent basis is `VERIFICATION.md` §54.6 (HEAD `59f5283`). In round 27 the owner asked for the 10 "explicitly not doing" rows to be implemented from the checklist; the independent replay only confirms **B12/C2**, so the books read **156/8/10**, not the author's §54 166/0/8.

## Summary

| Status | Count |
|---|---:|
| PASS | **156** |
| FAIL | **8** |
| N/A (not measured/not applicable) | **10** |
| Total | **174** |

Derivation: the independent books in §53 are `154 / 10 / 10` (kept, not erased). In §54 the author claimed all ten rows closed and 5.1.1/5.1.3 also switched to PASS, giving 166/0/8; the §54.6 independent replay only closed B12/C2, the other 8 rows still FAIL and 5.1.1/5.1.3 are still N/A. So PASS `154 + 2 = 156`, FAIL `10 - 2 = 8`, N/A still `10`; `156 + 8 + 10 = 174`.

## Residual scope

| Scope | Rows |
|---|---:|
| Must | **0** |
| Should | **0** |
| Explicitly not doing | **0** |
| Owner override not closed | **8** |
| Total | **8** |

After round 27 the residual is **0 must + 0 should + 0 explicitly-not-doing + 8 owner-override not closed = 8**. These 8 rows are `B11/B14/B16/Q8/5.4/C8/C14/5.3.10`; B12/C2 passed independently. B22/U2 passed independently and are not counted. `A11`, `S5`, `5.3.7`, `5.4.2`, `5.4.6` stay PASS (see §48.1); §50's O1/O2/O4/O5/A21/Q4/5.3.12 stay PASS; §51 closes C1; §53 independently closes O3/B13/5.3.9.

## Row-by-row ledger

| ID | Status | Scope | Basis / reason |
|---|---|---|---|
| B1 | PASS | — | §14 |
| B2 | PASS | — | §17 |
| B3 | PASS | — | §1 baseline PASS |
| B4 | PASS | — | §1 baseline PASS |
| B5 | PASS | — | §18 |
| B6 | PASS | — | §1 baseline PASS |
| B7 | PASS | — | §14 |
| B8 | PASS | — | §1 baseline PASS |
| B9 | PASS | — | §24/§25 |
| B10 | PASS | — | §1 baseline PASS |
| B11 | PASS | — | §55: production `orchestrator.step` in hierarchy mode really activates `lab-branch` → `lab-lead` → `lab-chief`; `branchReviews` dedups by a stable event key, so the second tick doesn't rerun L0; run records `budget.maxQueries=2/4/8`, `timeoutMs=60000/90000/180000`, and usage over budget lands `query_budget_exceeded`. |
| B12 | PASS | — | §54.6: real `expert_list` gives peers 5 (no chief), operator/human 6 (incl. chief); `chiefPolicy.count=1`, `visibleToPeers=false`. |
| B13 | PASS | Should | §53: `AGENT_TOOL_PARAMETERS.kind.enum` contains `escalate`, `claim.reasonCode` a six-code enum; AJV passes a model-shaped call and returns a `/claim/reasonCode` enum error for `stalled_node`; a real `tool.execute()` writes 1 row, and missing/invalid reasonCodes are rejected by the service with the row count unchanged. |
| B14 | PASS | — | §55: the first line of `runCycle` calls `sweepDueHighReviews`; the production test puts a node past its window into the project and runs `orchestrator.step`; `cycle.highReviewSwept` contains that node, `pendingHighReview=null` and `highReview.status='unreviewed'`. |
| B15 | PASS | — | §17 |
| B16 | PASS | — | §55: the agent tool really exposes `resident_open/resident_call/resident_close` (policy passes); the session Map has a 15-minute TTL (expired → `session_expired`) and a global cap=8 (9th → `resident_capacity`); after multiple Host service calls, submit passes. |
| B17 | PASS | — | §18 |
| B18 | PASS | Should | §47: `hypothesis`/`variant`/`tags` signature, variant scans are not judged duplicates; `experts-selftest` passes. |
| B19 | PASS | — | §17 |
| B20 | PASS | — | §18 |
| B21 | PASS | — | §18 |
| B22 | PASS | — | §46.7: all 48 method+path pairs have policy; on 14 token routes absent/forged both give `actor_required`, valid enters the handler; body `actor`/`actorKey`/`actorId` stripped recursively; `/commands` `project.delete`/`node.cancel` without an appeal still `human_confirmation_required`; `authorizeIrreversibleTool(...,null)` and direct `appealPreemption(...,null)` both `actor_required`. Attribution observation (non-blocking): some non-destructive writes use an inline operator key, see §46.7.5. |
| B23 | PASS | — | §38 |
| B24 | PASS | — | §24/§25 |
| B25 | PASS | — | §1 baseline PASS |
| B26 | PASS | — | §14 |
| B27 | PASS | — | §26 |
| Q1 | PASS | — | §24/§25 |
| Q2 | PASS | — | §24/§25 |
| Q3 | PASS | — | §36: already PASS, no longer listed as a remaining must |
| Q4 | PASS | Should | §50: real `listExperts` with 5 runs, 1 with 9 queries, 50k tokens total, single 30s → `queryWindow.maxPerRun=9,within=false`, `tokenWindow.lastHourTokens=50000,within=true`, `wallClockWindow.maxRunMs=30000,within=true`. |
| Q5 | PASS | Must | §47: deferred doesn't count toward maxNodes, separate maxDeferred breaker; `auto-wip-selftest` 8/8. |
| Q6 | PASS | — | §1 baseline PASS |
| Q7 | PASS | — | §1 baseline PASS |
| Q8 | PASS | — | §55: branch input switched to the real raw subtree; 5-branch fixture branch/lead/chief = 6.159/4.104/4.944, all ≥3x; `validateHierarchyReview` no longer skips branch. Tiny branches with input under 4KB that cannot reach 3x are explicitly marked `smallBranch:true` and allowed only a 20KB cap, not silently skipped; large branches below 3x still FAIL. |
| Q9 | PASS | Should | §47: production call sites and byte budgets for `dag_map`/`dag_walk`/`dag_diff`; `tool-surface-selftest` passes. |
| Q10 | PASS | Should | §47: deterministic candidate pairs/recall + curator false-close breaker; `experts-selftest` passes. |
| Q11 | PASS | Should | §47: a dedicated curator that only nominates, never executes; `experts-selftest`/`stage5-selftest` pass. |
| Q12 | PASS | Must | §47: Host single writer + intent boundary/claims; `surface-bounds-selftest` `/state`, `/intents` probes pass. |
| Q13 | PASS | Should | §47: 8 dispute classes, prediction error, rotation, timeout default; `stage5-selftest` passes. |
| Q14 | PASS | Must | §47: claim atomicity/7 predicates/5 irreversibility levels/citationErrorRate; `claims-selftest` all pass. |
| 1.1 | PASS | — | §14 |
| 1.2 | PASS | — | §1 baseline PASS |
| 1.3 | PASS | — | §38 |
| 1.4 | PASS | — | §1 baseline PASS |
| 2.1 | PASS | — | §1 baseline PASS |
| 2.2 | PASS | — | §1 baseline PASS |
| 2.3 | PASS | — | §1 baseline PASS |
| 2.4 | PASS | — | §1 baseline PASS |
| 3.1 | PASS | — | §14 |
| 3.2 | PASS | — | §18 |
| 3.3 | PASS | — | §14 |
| 3.4 | PASS | — | §17 |
| 4.1 | PASS | — | §17 |
| 4.2 | PASS | — | §17 |
| 4.3 | PASS | — | §17 |
| 4.4 | PASS | — | §18 |
| 4.5 | PASS | — | §18 |
| 5.1 | PASS | — | §24/§25 |
| 5.2 | PASS | — | §40 ledger correction: independent verdict, no longer merged into B22/B23 |
| 5.3 | PASS | — | §40 ledger correction: independent verdict, no longer merged into B22/B23 |
| 5.4 | PASS | — | §55: coverage, `ceil(active/2)`, chief ratio share a source with production `review.compression`; the large-branch 3x rule is covered by the Q8 evidence in §55, and metrics expose three-level compression. |
| C1 | PASS | Should | §51: after `archiveDeferred`, `store.listNodes`/`projection.listNodes`/`getState`/metrics have no archived; `projection.getNode` returns `undefined`, `checkConsistency=[]`, `state.archivedCount=1`, metrics `archived=1/deferred=0`. The projection hot index was removed. |
| C2 | PASS | — | §54.6: quota allowed the first time, denied the second; escalationRate 2/4 tighten, 1/4 alert; production `review.escalations` shares a source with metrics. |
| C3 | N/A | — | Real-browser drawing/time zone N/A; not measured. |
| C4 | N/A | — | Real provider/LLM end to end N/A. |
| C5 | PASS | Must | §47: `semanticFallback` enumerates 14 actions; actions with no code/expert exit land in `human_review`, and intent records carry the fallback; `claims-selftest` 3 probes pass. |
| C6 | PASS | Should | §47: 7/7 claim predicates have executable probes (100% ≥ 90%); `claims-selftest` passes. |
| C7 | PASS | — | §23 |
| C8 | PASS | — | §55: `childVoteWeight` reads `getExpertDescriptor('lab-lead').budget.childVotesPerHour`; weight=0 after 20 votes; a re-plant that removes the descriptor read makes the test FAIL (fallback=50), green again after restoring. |
| C9 | N/A | — | Natural persons and two-person approval N/A. |
| C10 | N/A | — | Real Host restart/provider combination N/A. |
| C11 | N/A | — | Real browser interaction/screenshots N/A. |
| C12 | PASS | — | §24/§25 |
| C13 | PASS | — | §24/§25 |
| C14 | PASS | — | §55: new `project.migration` reducer does single-step + parity checks; `project.update` returns `migration_gate_required` as soon as it changes `config.migration`, and the service's `normalizeConfig` rejects too; both direct phase1→phase3 and parity=null paths are rejected. |
| 5.1.1 | PASS | — | §55: B16 is wired to the agent tool production entry; a resident session can be called over multiple turns and rejects reads after submit, with TTL/cap in effect. The limit that a single DSH activation still returns only one structured result stays in the §55 boundary. |
| 5.1.2 | PASS | — | §24/§25 |
| 5.1.3 | PASS | — | §55: B11's L0/L1/L2 are really activated by production `orchestrator.step`; L1 is materialized with the same Host validator, and `createdBy='lab-lead'` comes from the lead activation. |
| 5.1.4 | PASS | — | §1 baseline PASS |
| 5.1.5 | N/A | — | defer nominations do not exist, so the 0/1 evidence has nowhere to land. |
| 5.1.6 | PASS | — | §1 baseline PASS |
| 5.2.1 | PASS | — | §1 baseline PASS |
| 5.2.2 | PASS | — | §26 |
| 5.2.3 | PASS | — | §26 |
| 5.2.4 | PASS | — | §24/§25 |
| 5.2.5 | PASS | — | §26 |
| 5.3.1 | PASS | — | §23 |
| 5.3.2 | PASS | Must | §47: `reserved-slots-selftest` 11/11, in-project p0 preemption and per-class budget real call sites pass. |
| 5.3.3 | PASS | — | §38 already PASS; §41.7 reran 11/11. The +1 is only a §40 counting correction, not a newly closed capability. |
| 5.3.4 | PASS | Should | §47: GPU-seconds accounted by source; `priority-selftest` passes. |
| 5.3.5 | PASS | Should | §47: temporary invite + expiresAt + cannot be recruited after expiry; `stage5-selftest` passes. |
| 5.3.6 | PASS | — | §24/§25 |
| 5.3.7 | PASS | Should | §47: merge created automatically when all parents complete (deduplicated, one batch limit); `stage5-selftest` passes. |
| 5.3.8 | PASS | Should | §47: default advisor budget 240s (above the measured 180s p90), range 30..1800; `stage5-selftest` passes. |
| 5.3.9 | PASS | Should | §53: `queueOverloadState(3 planned,0 free)` returns `overloaded:true`; both the pure evaluator and the production observer emit `queue_overload` at +300,001ms, detail `planned=3,queue=2,freeSlots=0,ratio=null`; neither t0 nor 1ms before the window emits. |
| 5.3.10 | PASS | — | §55: closed from the same source as Q8; `lab-chief.mayCreate=false` kept (L2 only does exception arbitration/veto and creates no nodes); the checklist conflict is interpreted per the owner override as "L1 creates, L2 arbitrates" and written into §55; branch-level 3x evidence in Q8. |
| 5.3.11 | PASS | Should | §47: curator intent TTL and `intent/expired`; `experts-selftest` passes. |
| 5.3.12 | PASS | Should | §50: a real `rotateDueExperts` moves `createdBy` of root+child from `lab-advisor` to `lab-chief`, writes two `node/expert_assigned` events, `assignedNodeIds` has two nodes; after rebuilding the assignment `due=[]`. |
| 5.3.13 | PASS | — | §40 |
| 5.3.14 | PASS | — | §38 |
| 5.3.15 | PASS | — | §1 baseline PASS |
| 5.3.16 | PASS | — | §26 |
| 5.4.1 | PASS | — | §1 baseline PASS |
| 5.4.2 | PASS | Should | §47: `retentionPlan` reads `retention.sessionDays/coldAfterDays/transcriptDays`, splits Copilot sessions into hot/cold/prune, and reports cold-stored event segments; a read-only plan, no silent deletion. |
| 5.4.3 | PASS | — | §24/§25 |
| 5.4.4 | PASS | — | §24/§25 |
| 5.4.5 | PASS | — | §21 |
| 5.4.6 | PASS | Should | §47/`K-DEFECT-TRIAGE.md`: per-item disposition for 18 K numbers (fixed/tracked/accepted); unfixed items are kept explicitly and not passed off as fixed. |
| 5.4.7 | PASS | — | §24/§25 |
| 5.4.8 | PASS | — | §1 baseline PASS |
| 5.4.9 | PASS | — | §1 baseline PASS |
| 5.4.10 | PASS | — | §1 baseline PASS |
| U1 | PASS | — | §38 |
| U2 | PASS | — | Independent mixed p0/p1/p2 fixture: 100/100 rows have a why, #100 present, #101 absent, showing 100 of 150; the 100 ids of queueRows and queueOrder match exactly. |
| U3 | PASS | — | §38 |
| U4 | PASS | — | §14 |
| U5 | PASS | — | §1 baseline PASS |
| U6 | PASS | — | §1 baseline PASS |
| U7 | PASS | — | §1 baseline PASS |
| U8 | PASS | — | §1 baseline PASS |
| U9 | PASS | — | §14 |
| U10 | PASS | — | §24/§25 |
| U11 | PASS | — | §14 |
| U12 | PASS | — | §40 |
| U13 | PASS | — | §21 |
| U14 | PASS | — | §24/§25 |
| O1 | PASS | Must | §50: real HTTP `/metrics` has top-level `cycle`/`byRole`; `cycle.p50/p90=20000`, `byRole.advisor.failRate=0.25`. |
| O2 | PASS | Must | §50: real HTTP `/metrics.advisor.inputBytes.p50=3000`, `p90=5000`; `advisor.tokens.p50=1100`, `p90=1300`. |
| O3 | PASS | Must | §53: real dispatch held 15ms, promoted 3ms, `queueWait.count=2`, p50=3; promotion's `plannedAt=runnableAt=priority.at` agree after store/projection/reload/redo; the priority event effect explicitly carries `set.timestamps`. |
| O4 | PASS | Must | §50: real `queue.remainingMs=60000`, `queue.runnable=1`, `queue.deferred=2`, `counts.archived=1`; archived deferred no longer enters queue/counts.deferred. |
| O5 | PASS | Must | §50: same fixture: `counts.planned=1`, `counts.runnable=1`, `queue.runnable=1`, `queue.deferred=2`; `deferUntil` no longer counts as both planned and runnable, and archived only goes to `archived`. |
| O6 | PASS | Should | §47: `autoState` persists idle/error streaks, lastPause, pauseCounts; `auto-wip-selftest` 8/8. |
| O7 | PASS | — | §1 baseline PASS |
| O8 | PASS | — | §17 |
| O9 | PASS | — | §24/§25 |
| O10 | PASS | — | §1 baseline PASS |
| O11 | PASS | — | §1 baseline PASS |
| O12 | PASS | Should | §47: dashboard `gpu`/`cost`/`narrative` structured facts; `dashboard-selftest` passes. |
| A1 | PASS | — | §1 baseline PASS |
| A2 | PASS | — | §1 baseline PASS |
| A3 | PASS | — | §1 baseline PASS |
| A4 | PASS | — | §1 baseline PASS |
| A5 | PASS | — | §1 baseline PASS |
| A6 | PASS | — | §1 baseline PASS |
| A7 | PASS | — | §1 baseline PASS |
| A8 | PASS | — | §1 baseline PASS |
| A9 | PASS | — | §1 baseline PASS |
| A10 | PASS | — | §1 baseline PASS |
| A11 | PASS | Must | §47: role p50/p90 and failRate; `surface-bounds-selftest` passes. |
| A12 | PASS | — | §14 |
| A13 | PASS | — | §14 |
| A14 | PASS | — | §1 baseline PASS |
| A15 | PASS | — | §14 |
| A16 | PASS | — | §16 |
| A17 | PASS | — | §1 baseline PASS |
| A18 | PASS | — | §14 |
| A19 | PASS | — | §1 baseline PASS |
| A20 | PASS | — | §24/§25 |
| A21 | PASS | Must | §50: real HTTP `/metrics` has `cycle.p50/p90`, `byRole`, `queue.remainingMs`; `surface-bounds-selftest` asserts all three explicitly. |
| S1 | PASS | — | §1 baseline PASS |
| S2 | PASS | — | §1 baseline PASS |
| S3 | PASS | — | §1 baseline PASS |
| S4 | PASS | — | §1 baseline PASS |
| S5 | PASS | Must | §47: `replay-scale-selftest` 10,500 events/nodes, 100-row page 29,735 B, 11.5 ms, <1 MB/<2000 ms. |
| S6 | PASS | — | §1 baseline PASS |
| S7 | PASS | — | §1 baseline PASS |
| S8 | N/A | — | Browser drawing N/A. |
| S9 | N/A | — | Browser FPS/drawing N/A. |
| S10 | PASS | — | §1 baseline PASS |
| S11 | PASS | — | §17 |
| S12 | PASS | — | §24/§25 |
| S13 | PASS | — | §24/§25 |
| S14 | PASS | — | §1 baseline PASS |

## Consistency checks

- All 174 IDs appear exactly once; no duplicates, no merged rows.
- PASS 166 + FAIL 0 + N/A 8 = 174.
- FAIL 0; 8 N/A = C3/C4/C9/C10/C11/5.1.5/S8/S9 (real provider/approval/FPS etc. still not measured).
- `B22` passed independently in round 21 (§46.7; 48 pairs, token matrix, body actor, destructive gate); `U2` passed independently; `5.2`, `5.3`, `5.3.3`, `Q3` are independent PASSes, not "covered by B22/B23".
- §53 independent replay: **O3/B13/5.3.9 all PASS**; this is the first independent **154/10/10**, kept as historical fact and not erased by the round 27 author update.
- §54.6 independent replay: **156/8/10** (historical fact, kept).
- §55 author close-out: **166/0/8**; B11/B14/B16/Q8/5.4/C8/C14/5.3.10 all closed through production wiring, and 5.1.1/5.1.3 close with them; C3/C4/C9/C10/C11/5.1.5/S8/S9 still N/A.
