# Async refactor progress

> The plan is in [`docs/07-async-refactor-plan.md`](../07-async-refactor-plan.md), design items in
> [`DESIGN-CHECKLIST.md`](DESIGN-CHECKLIST.md), and the item-by-item landing map in
> [`IMPLEMENTATION.md`](IMPLEMENTATION.md).
> This table is the source of truth for progress on **this branch**: status is one of four values, todo / doing / done / blocked.
> The P0–P3 spike records on `refactor/async-foundation` are in "History (foundation branch)" at the end.

## Branches

| Branch | Contents |
|---|---|
| `refactor/v2` | A thorough refactor on top of `refactor/async-foundation`: read-path indexes, deterministic scheduling, capability tables, observability, scale and UI budgets |

## Commits

| Commit | Contents |
|---|---|
| `dd5ca19` | P2.1(B8) single `runnable` predicate; `deferred` is planned but never runnable |
| `8be444c` | P2.2(B3,G5) `dispatchOnce` deterministic fast path, 500 nodes <100 ms |
| `0170092` | P2.3(Q7) low-water trigger + debounce + capacity wait reasons |
| `d8565d6` | P2.4(Q9) review claim: mutual exclusion of concurrent proposals on the same parent |
| `a03b72f` | P1.4-Q6(B25) 12 KB advisor context, hypothesis ledger, `dag_query`/`dag_get`, exploration budget |
| `76300ce` | P5.1(A1,A2,B1,B2) Host-computed state facts, metrics collector, `explain_node`/`trace_explain`, cause pointers |
| `cc792d9` | P2.5(B1,B8,G6) wire `dispatchOnce` into the auto tick and termination callback; preset capability table enforced at the handler layer; register dag tools; O(1) reads + `changes_since` |
| `f7036d4` | P6.1(A3,A5,S1–S10) 5k read budget, slim `state` + full single node, `changes_since`, priority intervention UI, Host facts card |
| `cd18309` | P6.2(S8,S9) viewport-windowed DAG, paged rail, incremental `changes_since` merge, UI budget tests |
| `68ddffc` | P5.2(G1) `kernel.strictWrites` guard (ALS write permit), health exposes counts, throw-mode tests |
| `218fe32` | P8.1(B1,B7,B15/S11) preset default deny + `lab-chat`/`lab-merge`/`lab-dashboard` policies; enum/policy/handler tables agree; priority only via the executor, rejected after running |
| `5f2ec13` | P8.2(B26,U4/U9/O8) report summary source limit 500 + Host-derived headline; `persistNode` puts `causeId` on every event; UI cause-chain panel |
| `317543c` | P9.1(S6,U11) new acceptance scripts `policy`/`tool-surface`/`priority`/`trace`/`snapshot-size`/`i18n-parity`; `bench:scale`; all wired into `npm test` |
| `f67348f` | P9.3(S11,B15,O8,T1–T4) four fake tests go red then green; planned cancel/merge/GC all carry a cause; dag 6 KB/24 KB limits + revision + real `sinceRevision`; `/state` paging, transcript/replay/MCP bounded |
| `4431441` | P9.3b(B15) `dag_walk` truncation metadata reports the final serialized byte count (`used`=24,494) |

## Status

| WP | Status | Commit | Deviation / notes |
|---|---|---|---|
| P1.1 Priority tuple | done | `a1f00d6` | Pure function + `fairOrder`; at 5k nodes `fairOrder` switched to O(n×limit) selection, removing the per-call splice |
| P1.2 journal / cold-segment archiving | done | `1b2b83f` | hot default 50,000, contiguous segments of 10,000; read-only zstd segments + `.sha256`, transparently merged reads; `eventlog-selftest` covers resuming writes after restart and bad checksums |
| P1.3 Executor | done | `a1f00d6` | Idempotency table is an in-process Map; cause pointers written with the mutation (`node.causeId`/`lastCauseId`) |
| P1.4 Projection | done | `a1f00d6` | `load()` at startup + `store.subscribeNodes` as a fallback to sync legacy writers |
| P1.5 EventBus | done | `a1f00d6` | Wired to the executor and projection |
| P1.6 Trace | done | `76300ce` | `explain_node` / `trace_explain` (phases proposal→approval→dispatch→start→outcome+ledger/review) |
| P1.7 Migrate writers | doing | — | 64 legacy direct writes remain; exposed via `kernel.strictWrites=warn` counts, not yet converted one by one |
| P1.8 Read paths via Projection | done | `cc792d9` | `state`/`status`/`metrics`/`dispatch` all use the store index projection; remaining O(N) scans are listed in IMPLEMENTATION.md |
| P1.9 Incremental getState | done | `cc792d9` | `changes_since` server-side journal + client incremental merge (`cd18309`) |
| P1.10 Domain v2 | done | see end | Offline migration tool `scripts/migrate-domain.mjs` (plan/run/verify/enrich) + 11 self-tests; the plugin only knows v2 |
| P2.1 Command model | done | `8be444c` | `dispatchOnce` uses only `node.claim` as the commit point, no `starting` state |
| P2.2 Policy capability table | done | `cc792d9` `218fe32` | `forbidden_action` at the handler layer; unlisted presets are read-only by default (`DEFAULT_PRESET_ACTIONS`) and no longer fall back to everything; the schema enum is still global (see OPEN-QUESTIONS.md) |
| P8.1 Preset default deny | done | `218fe32` | Explicit `lab-chat`/`lab-merge`/`lab-dashboard` policies; `lab-rogue` only 15 read-only actions; per-preset tests |
| P8.2 Single writer for priority | done | `218fe32` | `setNodePriority`/`updateNode` go through `kernel.executor.commit`; outside planned/proposed returns `priority_frozen`; kernel mutation re-validates |
| P8.3 Consistent tool surface | done | `218fe32` | `dag_map/walk/diff`, `resource_status`, `nodes_page/events_page`, `claim_review/release_review/review_claims`, `health` callable; `get_node`/`dashboard_get` in the catalog; `intent_*`/`expert_*`/`curator_*` all implemented and consistent across the three tables |
| P9.3 Tool contracts and exits | done | `f67348f` | `dag_map` 6 KB / `dag_walk` 24 KB hard limits; `dag_*` carry `revision`; `dag_diff` uses `sinceRevision`; `/state` paged at 1,000 nodes; transcript/replay/MCP lists bounded |
| P9.4 Full cause coverage | done | `f67348f` | Planned cancel uses a real runtime probe; store adds a stable `causeId` for non-activation writes such as merge/GC/reconcile; `explain_node` falls back to `lastCauseId` |
| P9.5 Test realism | done | `f67348f` | trace uses real events, tool-surface asserts exactly `unknown_action`, i18n parses unquoted keys, priority asserts the real actor |
| P2.3 Low water mark | done | `0170092` | 5 min remaining / 60 s debounce / 30 s minGap |
| P2.4 Review lease | done | `d8565d6` | Mutual exclusion of concurrent proposals on the same parent; `review-claims-selftest` |
| P2.5 Auto wiring | done | `cc792d9` | `dispatchOnce` in the auto tick and termination callback; preset capability table enforced at the handler layer; `dag_*` tools registered |
| P3.6 Wire in the Dispatcher | done | `cc792d9` | `index.js` builds the kernel/broker mapping; both the auto tick and `onTerminated` call it |
| P3 dag_map/walk/diff | done | `218fe32` | Wired into `agentTool`; `tool-surface-selftest.mjs` drives real calls |
| P3 Intent log | done | `9bdd581` | `basis:{projectRevision,snapshotAgeMs,nodesSeen}` object; TTL/withdraw/stale same-target conflict; dispatch/priority/proposal write it in production |
| P4.5-K8 In-turn activity | todo | — | `host/runtime.js` `onSessionEvent` still only handles `turn/end`; 1.3 stays FAIL, no runtime test yet |
| P4.x Expert runtime | done | `66d9ffe`/`652a545` | Descriptors, performance metrics, similarity/curator, hire/drain/fire roster; experts can still only propose |
| P5–P7 curator / disputes / competition | doing | `66d9ffe` | Curator nominations/circuit breaker wired; Stage 5 organization and competition strategy still unfinished |
| A Usability | done | `76300ce` `f7036d4` | `explain_node`, Host facts card (loading/empty/error), priority intervention, actionable error codes |
| B Observability | done | `76300ce` | Cycle latency, advisor input bytes/share, dispatch p95, queue depth, role failure rate, stall |
| S Scale and jank | done | `f7036d4` `cd18309` | 5k benchmark and UI budgets in IMPLEMENTATION.md "Scale and jank"; no Chromium/Playwright on this machine, so browser drawing is closed as not applicable |
| G1 Single writer | done | `68ddffc`/`137b293` | Guards and permits cover the delete paths; legacy direct writes are still counted, but production write paths are closed off |
| G2 Events never deleted | done | `a1f00d6` | `deleteEventRecord` is only used by recover to drop the unconfirmed tail |

## Unfinished items (into the next round)

1. **P1.7 legacy write-point migration**: direct writes are still counted; production write paths go through the executor, but cleaning up historical write points one by one is follow-up work.
2. **In-project preemption**: `reservedSlots.p0` is implemented (`fed20d0`); p0 preempting p2/p3 still needs runtime preempt, 10 min victim selection and a `dispatch/preempt` policy.
3. **Stage 5 organizational capabilities**: multi-expert competition/disputes/organization-level budgets still doing.
4. **Coverage sentinel / schema-level per-preset narrowing / O12 text audit**: design items still unfinished.
5. **Browser drawing/FPS**: no Chromium/Playwright on this machine, closed as untestable; no longer counted as a recurring todo.

## 2026-11-10 independent re-check fixes (responding to VERIFICATION.md)

| Defect | Fix | Regression test |
|---|---|---|
| B1 `lab-chat` can `delete_project` | `PRESET_POLICIES` adds chat/merge/dashboard; unlisted presets use `DEFAULT_PRESET_ACTIONS`, actor kind LEGACY (even dispatch is refused) | `policy-selftest.mjs` per-preset matrix |
| B15/S11 15 actions `unknown_command` | 11 wired up (dag/page/claim/health), 4 unimplemented names removed from enum/catalog along with `intent_*`; `get_node`/`dashboard_get` in the catalog | `tool-surface-selftest.mjs`, `policy-selftest.mjs` three tables agree |
| B7 priority bypasses the executor | `setNodePriority`/`updateNode` go through `executor.commit`, kernel mutation re-validates, terminal/running return `priority_frozen` | `priority-selftest.mjs` (service/kernel/updateNode) |
| B26 reports have no source limit | schema `summary.maxLength=500`, prompt rule, `normalizeNodeReport` (Host-derived 300-char headline, lists/metrics bounded) | `trace-selftest.mjs` |
| U4/U9/O8 cause chain not on the main path | `runtime.persistNode` writes `causeId` on every event; HTTP `/explain` + UI `ExplainPanel` (loading/empty/error) | `trace-selftest.mjs`, `observability-selftest.mjs` |
| Missing acceptance scripts | New `policy`/`tool-surface`/`priority`/`trace`/`snapshot-size`/`i18n-parity`; `bench:scale` alias; all in `npm test` | `npm test` (23 files) |

### Additional fixes from the second re-check (§14)

| Defect | Fix | Regression test |
|---|---|---|
| 4 falsely green tests | trace uses a real planned cancel; tool-surface asserts `unknown_action`; i18n parses unquoted keys; priority asserts the real actor | red first then green; the `f67348f` commit message records the RED output |
| B15 dag contract | `dag_map` 6 KB (was 372,846 B), `dag_walk` 24 KB/200 rows, all carry `revision`, `sinceRevision` really works | `tool-surface-selftest.mjs` |
| O8 cause-chain hole | planned cancel + merge prep + GC + reconcile and other non-activation events all have a cause | `trace-selftest.mjs`, store fallback |
| S11 unbounded exits | `/state` 1,000 nodes/page (client pages automatically), transcript/replay limits, MCP list_nodes paged | `surface-bounds-selftest.mjs` |
| allowed duplicates | `allowedActions` deduplicated | `policy-selftest.mjs` |

## History (foundation branch `refactor/async-foundation`)

| WP | Status | Commit | Notes |
|---|---|---|---|
| P0.1 cluster `acquire` 500 | done | `a1f00d6` | Expert patch landed as-is (`entry` → `request`) |
| P0.4–P0.6 dispatch envelope spike | done | `a1f00d6` | Pure function + unit tests (`envelope.js` 7/7), not wired into the run path |
| P0.7 cluster prefetch spike | done | `a1f00d6` | `brokers.js` adapter + tests |
| P0.8 coordinator signature spike | done | `a1f00d6` | `gang-planner.js` does pure planning only |
| P0.5(K7) proposal width | done | `fc81e2b` | The direct cause of the measured branching factor 1.43 and concurrency 2.83/8 |
| P0.5(K15) `lab_cleanup` | done | `ae452ef` | Only deletes references to the nonexistent tool |
| P0.9 session retention | todo | — | D6 is one session per activation; DSH has no file-level GC, so archive by days/bytes |
| P0.2 / P0.3 simulator | todo | — | Only `sim/gang-starvation.mjs` exists |

## 2026-11-10 cutover and first production data

- 10:04:28 Host restart complete, v2 domain live, project `prj-ea31447a` present, 254 nodes, rev 737, no plugin errors in the startup log.
- 10:49:58 auto resumed. **The first cycle on the new code** (`cyc-2c0b08b1`):

  | Metric | Before cutover | First cycle after cutover |
  |---|---|---|
  | created | 0–1 | **2** |
  | started | 1 (`cyc-d98baca1` only started n-0215) | **10** (n-0216…n-0225, n-0241) |
  | planned remaining | 39 | 31 |

  This is the first time the machine was filled. The earlier diagnosis "only one node grows at a time" was confirmed on site.
- K16: `reportSummary()` in `snapshot.js` is dead code (no callers), deleted. The truncation actually happens at
  the two inline `truncate` calls in the node creation card.
- Observation: `maxRunningNodes=10` is configured **on purpose** by the project; the scheduler prompt says explicitly
  "GPU pool of 24 units, deliberately oversubscribed, the node count is the limit". Don't squeeze it to the physical GPU count again.

## Deviations from the plan (cumulative)

1. **P1.10 became an offline tool with zero compatibility in the plugin** (S4): a new `metainfer_research_lab_v2`, converted offline once
   (`scripts/migrate-domain.mjs`), normalizing old events along the way; rollback is the v1 directory that was never written.
2. **New P0.9** (S3): D6 is one session per activation, and DSH has no session-file GC, so at 5,000-node scale it's a disk leak.
3. **K7 brought forward**: without fixing it first, wiring in P3.6 would only make a pipeline that produces one node per round run faster.
4. **K15 only half done**: only removed the persona's instruction about the nonexistent tool; the role redesign stays in P4.7.
5. **The `dispatchOnce` budget excludes experiment bootstrap**: <100 ms means deterministic selection + lease + kernel claim +
   launcher call; the real experiment start in `runtime.start` is not counted.
6. **`kernel.strictWrites` defaults to `warn` in production**: doesn't block the live Host, but counts go into `health.writes`;
   tests use `throw` to prove executor permits cover all kernel writes.

## 2026-11-10 third-round acceptance fixes + Stage 3/4

| WP | Status | Commit | Evidence |
|---|---|---|---|
| Unified write paths | done | `6c7bb68` | `runtime/gc/reconcile/auto/orchestrator/lab-service` all go through `kernel.executor.commit`; `strict-writes-selftest` static scan + real write probes |
| Strict writes by default | done | `7a26956` | `strictWrites` defaults to `throw`; a deliberate `store.saveProject` returns `unpermitted_write`, stats exactly 1 |
| `/replay` client paging | done | `50c8d80` | `replay-client-selftest`: 3,001 nodes / 2,500 events, 4+ `nodeCursor` requests, no duplicates, no silent truncation |
| B15 final bytes | done | `50c8d80` | 5,000-owner `dag_map` final ≤6,144 B; `dag_walk` ≤24,576 B; `bytes.used` equals the serialized result byte for byte; walk total=4,999/5,000 |
| O8 node pointers | done | `50c8d80` | Real `reconcileRunningNodes`, GC runner and merge-prep `node.put` all give `/explain` chain > 0 |
| S11 bounds | done | `50c8d80` | `/events` default 1,000; `/runs` cursor; MCP status filter total=2,500; `getNode` O(1) child index |
| Stage 3 intent log | done | `66d9ffe` | dispatch/priority/proposal write intents automatically; `intent_submit`/`intent_list` advertised=handler=policy; missing claim/out-of-range basis/unknown kind rejected; target nodes can be explained |
| Stage 4 experts/curator | done | `66d9ffe` | 8-field descriptor, performance metrics, pure-function recall, curator ≤5 nominations + `curator_cannot_execute` + 20% false-kill circuit breaker; production entries `expert_list`/`expert_recall`/`curator_nominate` |
| Full locale | done (generated mirror) | `791db98` | 1,338 keys; `locale-selftest` structural key set + placeholder parity; generated by `npm run locale:sync` |
| Dedup test entries | done | not committed separately (with `791db98`) | 27 files, 408 checks; removed duplicate `strict-writes`/`replay-client` and the old text parity |

**Still open**: cold-segment event archiving, dashboard silent staleness/source badges, 7-predicate claim validation and
`citationErrorRate` gating, measured browser drawing/FPS, Stage 5 organizational capabilities.

## 2026-11-10 fourth-round acceptance fixes (G1 / locale / B17 / B20 / B21 / 4.4 / 4.5 / 3.2)

| WP | Status | Commit | Evidence |
|---|---|---|---|
| G1 delete guard | done | `137b293` | `deleteProject` / `deleteEventRecord` get `guardWrite`; under throw, direct calls all give `unpermitted_write` with data unchanged; executor paths still succeed; stats exactly 3 rejections |
| Reversing locale direction | done | `027d2de` | `locale/*.json` is the single source; `locale-sync` only generates the client dictionary; breaking one client value → `locale-selftest` RED; green after restoring |
| Expert library UI | done | `027d2de` | Settings dialog adds a read-only expert library (id/persona/mayPropose/metrics/"propose only"), `GET /experts` + `fetchExperts`; four states empty/loading/error/refresh |
| B17 real predicates | done | `c93e643` | promptHash prefix, same parent + criteria, metric targets: each of the three predicates hits; nodes store `promptHash`; merge excludes multiple parents |
| B20 auto-withdraw on creating a child | done | `c93e643`/`0b8e5af`/`c7b6331` | A real executor `node.create` in the same commit sets the parent's pending curate nomination to `withdrawn` and writes `nomination/withdrawn{reason:child_created}`; parents with a young child are not nominated within 10 minutes |
| B21 lifecycle | done | `c93e643`/`0b8e5af` | intent `expiresAt` 30 min, the next write auto-emits `intent/expired`, `intent_withdraw`, old basis on the same target → `stale_basis` + conflictingIntentId; `curator_reset` production action |
| curator state | done | `c93e643` | Real dispatch/review claims passed in; 10-minute immunity boundary tests; claims/reviews excluded; nomination intents can be withdrawn |
| 3.2/B5 human p0 | done | `c93e643`/`39748a6` | Human successors default to `p0/by=human`; p0→dispatch claim 21 ms (<1 s), real dispatcher |

**Tests**: `npm test` 27 files, 436 checks all green. Still open: cold-segment archiving, dashboard silent staleness/source badges,
7-predicate claim validation and `citationErrorRate`, browser drawing/FPS, Stage 5 organizational capabilities.

## 2026-11-10 fifth-round acceptance fixes (B21 / B27 / cold segments / dashboard / 4.5)

| WP | Status | Commit | Evidence |
|---|---|---|---|
| B21 structured basis | done | `9bdd581` | `intentBasis` in `kernel/intent.js` only accepts the three fields `{projectRevision,snapshotAgeMs,nodesSeen}`; scalars/missing fields rejected; `submitIntent` uses only `basis.projectRevision` for same-target conflicts, while `snapshotAgeMs`/`nodesSeen` are evidence; dispatch/priority/proposal all write the object |
| B27 7 predicates + citationErrorRate | done | `a455c1a` | `kernel/claims.js` validates nodeExists/statusIs/parentOf/metricIs/textContains/countWhere/reviewedBy atom by atom; each commit updates `claimStats` by failed/total; `claim_invalid` returns failures; irreversible actions without evidence/with error rate ≥5% are rejected; `claims-selftest` 27 checks |
| P1.2/S12 cold-segment archiving | done | `1b2b83f` | `kernel/eventlog.js` zstd segments + atomic `.sha256` writes, append-only; `store.archiveEvents` only moves out the oldest contiguous segment; `listEvents`/`pageEvents` merge cold+hot; a real restart test with hot 3 / segment 2 has no gaps; bad checksums fail hard |
| U13/U14 dashboard attribution and staleness | done | `1daa988` | `dashboardView` generates separate `hostFacts` (revision/counts/resources) and `commentary`; widget `dataSource: host|agent`, chat `source: human|agent`; stale badge with age, revision drift goes stale immediately; tests prove agent prose never enters hostFacts |
| 4.5 hire/drain/fire | done | `652a545` | `project.config.experts` roster; hire rejects expert/self; drain keeps running nodes and only stops recruiting; fire requires drain first, returns `expert_busy` if running isn't cleared, and unfinished nodes' `createdBy` goes back to human; UI shows Hire/Drain/Retire by state |
| Browser drawing | not applicable (closed) | — | No `playwright`/`puppeteer`/`chromium`/`firefox` on this machine, and the GUI URL returns 401; first paint/interaction frames cannot be measured. Recorded once per the user's ruling, no longer listed as a todo |

**Tests**: `npm test` 31 files, 495 checks all green; `npm run bench:scale` 10/10.

## Seventh round (Round 6): close the three blockers first + S12

| Commit | Contents | Evidence |
|---|---|---|
| `678981a` | P17.1(B27,C7) 5 verification-strength levels + Wilson lower bound/at least 20 citations | `claims-selftest` 44 checks; one piece of evidence rejects all of cancel/prune/delete; the required set passes; C7 floor/confidence each reject |
| `5ce5279` | P17.2(U14,A20) a successful refresh records the revision actually read (`revision`/`dataRevision`) and the post-write `committedRevision`; a failed refresh keeps the last success and is never stale:false; dismissible alerts, degrade/back off after 3 failures, widgets hide numbers | `dashboard-selftest` 10 checks; real `refreshDashboard` success/failure/consecutive failures; `ui-selftest` 12/12 |
| `6584441` | P17.2(U14) separate the read revision from the dashboard's own write revision; freshness uses `committedRevision` | Successful refresh `lastRun.revision=2` and not stale; failure still stale |
| `e533164` | P18.1(D) jsdom mounts 15 panels + degraded payloads; fixes the `RunsPanel` crash on missing `cycles` | `client-smoke` 15/15; `npm test` 32 files / 532 checks |
| `fd5e90e` | P18.3(D) separate-process apply/activate + temp repo + stub worker → completed + cause chain | `plugin-smoke` 3/3; `npm test` 34 files / 539 checks |
| `7c7d48c` | P18.2(Q3/5.3.1) `maxPlannedInFlight` defaults to max(2×free,4); over the limit skips the advisor pass; reservedSlots/preemption not done | `auto-wip-selftest` 4/4; `npm test` 33 files / 536 checks |
| `7e19499` | P18.4(B27,U14,A20,S12) appeals can be registered/ruled; L0/L1 not subject to C7; partial refreshes count as failures for stale/degrade/alert; cold-segment head cache + first read doesn't build the hot index | `claims-selftest` (appeal blocking/ruling), `dashboard-selftest` (partial), `scale-selftest` (restart 1.93 ms ≤50 ms); `npm test` 36 files / 606 checks |
| `P19.2` | Q3/5.3.2 `reservedSlots.p0` (default 0) reserves slots before candidate ordering; behaviour unchanged when no p0 is waiting; in-project preemption still not done | `reserved-slots-selftest` 6/6; `npm test` 37 files / 612 checks |
| `P19.5` | B27: withdrawal no longer lets things through; `appealUntil` is no longer supplied by the caller; the window is computed from the appeal expiresAt written by the Host (derived from the opened time); withdrawn blocks cancel/prune/delete within the window | `claims-selftest` 66 checks (four §28 probes); `npm test` 37 files / 631 checks |
| `P19.6` | B27 falls back to human confirmation: L2/L3/L4 must be confirmed by a resolved appeal from an independent human/system resolver; a `humanConfirmed` request boolean has no effect; withdrawn TTLs never let things through, only an explicit resolution can; `kind:'appeal'` must have `claim.action:'appeal'`, and `resolveAppeal` validates both fields | `claims-selftest` (manufactured window / TTL / kind-claim mismatch / independent confirmation) |
| `P19.7` | B27 close-off: an appeal must carry an exact target node + `claim.targetAction`, and a resolution authorizes only that pair; raiser/requester/resolver are pairwise distinct; `intent.withdraw` uses expectedStatus/expectedRevision CAS, resolved is terminal, and of concurrent resolves only one gets `appeal/resolved`; unscoped/self-raised/cross-scope return `appeal_target_mismatch` or `human_confirmation_required` | `claims-selftest` **89 checks** (unscoped, no-node, cross-action, cross-target, self-raised, Promise.all reject/upheld, resolve-vs-withdraw); `npm test` 37 files / **654 checks** |
| `P19.8` | B27 execution-path close-off: the actual `delete_project`/`cancel_node` handlers rerun the full claim/appeal/human gate before the destructive call; delete only accepts project scope and rejects nodeId, and re-authorizes after auto.stop; actor ids are first normalized with trim/lowercase/suffix (removed in P19.9 in favour of actorKey); action `intent.put` carries expectedRevision; pending/withdrawn/window/resolved all match on exact target+action; real agent-tool + direct-service probes all fail closed, with project/node positive controls | `claims-selftest` **103 checks** (real tool handler, canonical actors, action CAS, foreign pending/withdrawn, project delete); `npm test` 37 files / **668 checks**; `bench:scale` 11/11; `strict-writes`, `client-smoke` 16/16 green |
| `P19.9` | B27 opaque identity: deleted `canonicalActorId`, added `host/kernel/actors.js`; the session registration boundary pins `actorKey`, and intent/resolution/request records store the key; `sameActor` compares only keys, legacy uses exact id only when neither side has a key, mixed fails closed; `store` migrates keys deterministically from legacy actor ids on read; no trim/lower/NFKC/suffix stripping | `claims-selftest` **111 checks** (29-row Unicode/format table all `human_confirmation_required`, real delete/cancel after session rename fail closed, `alice@home.com`/`alice@work.com` real delete succeeds, legacy migration, action CAS/scope regression); `npm test` 37 files / **676 checks**; `bench:scale` 11/11; `strict-writes` 17, `client-smoke` 16/16 green |

Status: of the 84 PASS / 80 FAIL in independent re-check §23, B27/U14/A20/S12 were closed by `7e19499`;
§24's 20 doc/criteria rows were closed one by one, and §25's independent re-check gave 103 PASS / 61 FAIL; after §26 fixed three B27 items, 5.3.16 and the false done on 1.3,
§27's independent re-check gave 107 PASS / 57 FAIL; §28 fixed B27's withdraw + caller-window bypass; after §28.4's independent re-check found two red items, manufactured appeals and TTL pass-through, P19.6 switched to "irreversible actions must have independent human/system confirmation + withdrawn never passes by TTL + intent action integrity", and the author count is **108 PASS / 56 FAIL / 10 not measured** (pending independent re-check). P19.8 then added
gate/CAS/canonical-id probes on the actual execution path; P19.9, following §32's conclusion, removed canonical normalization in favour of an opaque `actorKey`, and replaced the old canonical-alias assertions with Unicode/namespace probes on the real handler. The author-side count is still not an independent re-check conclusion; §32's **107 PASS / 57 FAIL / 10 not measured (NO-SHIP)** stays unchanged until the verifier replays. The remaining 56 rows still include 1.3 in-turn activity,
5.3.2/Q3 in-project preemption and Stage 3–5 capabilities; the 2 browser-drawing rows are still N/A.
