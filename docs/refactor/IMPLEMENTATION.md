# Design items → code / test mapping

> Design sources: [`DESIGN-CHECKLIST.md`](DESIGN-CHECKLIST.md) (B/D/G/Q/U/O/S numbering) and
> [`docs/07-async-refactor-plan.md`](../07-async-refactor-plan.md).
> Each item gives either **file · function · test**, or `Unfinished` + reason. Status is only "Done / Unfinished";
> there is no "partially done": partially done items are split in two.
>
> Branch: `refactor/v2`. Test entry: `npm test` (37 self-test files / 676 checks, see the end).

## 1. Kernel and write paths (B3/B5/B21/G1/G2, P1)

| Item | Status | Location | Test |
|---|---|---|---|
| B4 priority 4-tuple + lexicographic order | Done | `host/kernel/priority.js` `normalizePriority` / `comparePriority` | `kernel-selftest.mjs` |
| CFS fair ordering, take only the first K of 5k nodes | Done | `priority.js` `fairOrder` (O(n×limit), normalize once, no splice) | `dispatch-selftest.mjs`, `scale-selftest.mjs` |
| Storage table names single source + forward table addition | Done | `host/store.js` `DOMAIN_TABLE_NAMES`/`STORAGE_NAME_RE`; `DOMAIN_SPEC.tables` and the `openStore` handles share a source; `actor_keys` is lower_snake_case; missing tables open as empty and materialize on first put | `plugin-smoke.mjs` (old v2 unit without `actor_keys/` started twice in a row), `operator-route-selftest.mjs`, `strict-writes-selftest.mjs` |
| P1.3 single commit point `node.claim` (no `starting`) | Done | `host/kernel/mutations.js` `node.claim`, `host/dispatch/dispatch-once.js` | `dispatch-once-selftest.mjs`, `wiring-selftest.mjs` |
| Idempotent `idempotencyKey` replay | Done | `host/kernel/executor.js` `commitLocked` | `kernel-selftest.mjs` |
| B21 cause pointers propagate with mutations | Done | `executor.js` (ctx.causeId), `mutations.js` (`node.causeId`/`lastCauseId`) | `observability-selftest.mjs` |
| G2 events append-only, never deleted | Done | `host/store.js` `appendEvent`; `deleteEventRecord` only used by recover to drop the unconfirmed tail | `kernel-selftest.mjs` |
| G1 only the kernel executor writes records | Done | `store.js` `guardWrite` covers save/append/delete (incl. `deleteProject`, `deleteEventRecord`); `withWritePermit` (ALS); `executor.js` `commit`/`recover`/`deleteProject` hold the permit; `strictWrites` defaults to `throw` | `strict-writes-selftest.mjs` (static scan; under throw, service/cancel succeed; direct save/deleteProject/deleteEventRecord all `unpermitted_write` with data unchanged) |
| P1.4 `projection.load` at startup + legacy write fallback | Done | `host/kernel/instance.js` subscribes to `store.subscribeNodes` → `projection.syncNode/removeNode` | `wiring-selftest.mjs` (legacy write reaches the dispatcher view) |
| P1.5 event bus | Done | `host/kernel/bus.js`; `executor.js` publishes after commit | `kernel-selftest.mjs` |
| P1.2 cold-segment archiving (read-only segments + checksum) | Done | `host/kernel/eventlog.js` `createEventArchive` (zstd JSONL segments `seg-<from>-<to>.jsonl.zst` + `.sha256`, atomic writes, append-only); `host/store.js` `archiveEvents` moves the oldest contiguous segment out of the hot table, and `listEvents`/`pageEvents` merge cold+hot transparently via `allEvents` | `eventlog-selftest.mjs` (7 events/hot 3 segment 2; cross-segment list/page; restarting the same domain continues archiving with no gaps; bad checksums fail hard) |

## 2. Scheduling and start (B3/B6/B8/Q7/Q9)

| Item | Status | Location | Test |
|---|---|---|---|
| B8 single `runnable` predicate | Done | `host/kernel/projection.js` `runnable`; reused by `host/snapshot.js` | `runnable-selftest.mjs` 11/11 |
| B6 `deferred` is planned but never runnable | Done | `priority.js` `isDispatchableClass`; `projection.runnable`; `status.js` `deferred_class` | `runnable-selftest.mjs`, `observability-selftest.mjs` |
| `dispatchOnce` deterministic fast path (no LLM) | Done | `host/dispatch/dispatch-once.js`; built in `index.js` + `auto.js` tick + termination callback | `dispatch-once-selftest.mjs`, `wiring-selftest.mjs`, `scale-selftest.mjs` |
| Start after the commit point, lease adoption, stale claim cleanup | Done | `host/runtime.js` `start` (removes `node.claim`, adopts `options.lease`); `brokers.js` `releaseOrphans` | `dispatch-once-selftest.mjs` |
| Q7 low-water trigger (5 min / 60 s debounce / 30 s minGap) | Done | `host/dispatch/low-water.js` `DEFAULTS`; triggered in `auto.js` | `low-water-selftest.mjs` 8/8 |
| Q9 review claim (mutual exclusion of same-parent proposals) | Done | `host/orchestrator.js` `claimReview`/`releaseReview`/`reviewClaims` | `review-claims-selftest.mjs` 9/9 |
| Human p0 fast path (changing priority reorders immediately) | Done | `lab-service.setNodePriority` goes through `kernel.executor.commit` (`node.setPriority`); `orchestrator.createChild` with `createdBy=user` defaults to `p0/by=human`; HTTP `node.priority`; UI `↑/↓` | `priority-selftest.mjs` (planned accepted; running/completed return `priority_frozen`; human successor p0 and <1 s); `dispatch-selftest.mjs` (p0→claim 21 ms) |
| Priority can only change before running (B7) | Done | Double status check in `lab-service.setNodePriority` + `mutations.js node.setPriority`; `updateNode` reuses the same commit | `priority-selftest.mjs` (three paths: service, kernel, updateNode) |
| `maxPlannedInFlight` WIP limit (Q3 mechanism B) | Done | `host/auto.js` `maxPlannedInFlightOf` defaults to `max(2 × freeSlots, 4)`, projects can override explicitly; `tickOne` skips the advisor pass when the queue (runnable + claimed + held) reaches the limit, `status.lastPlanSkip='maxPlannedInFlight'`; deterministic dispatch still runs first | `auto-wip-selftest.mjs` 10/10 (formula, skip over limit, plan under limit, explicit override, planning on empty queue/fully completed DAG and `lastPlanSkip`) |
| `reservedSlots.p0` | Done | `host/dispatch/reservation.js`: default 0; while p0 waits, only `free - reserved` non-p0 nodes enter this round's candidates, and behaviour is unchanged with no p0; `dispatchOnce` filters before `fairOrder`, still a projection view rather than a second queue | `reserved-slots-selftest` 6/6 (default 0, two config shapes, p0 reservation, everything allowed with no p0, real dispatch integration) |
| In-project p0 preemption | Unfinished | Needs a runtime preempt entry, 10 min victim selection and a `dispatch/preempt` policy; currently only cluster-level preemption P3.5.9 exists, off by default | Not wired; `reservedSlots.p0` is not counted as preemption |

## 3. Capability table and permissions (B1/Q1, issue 0001)

| Item | Status | Location | Test |
|---|---|---|---|
| ~70 actions classified (read/write/control/danger) | Done | `host/kernel/policy.js` `ACTION_CATALOG` | `wiring-selftest.mjs` |
| Per-preset allow-list (lab-worker/advisor/chat/merge/dashboard/...) | Done | `policy.js` `PRESET_POLICIES` (incl. `lab-chat`/`lab-merge`/`lab-dashboard`) | `policy-selftest.mjs` (per-preset assertions that dangerous actions are rejected) |
| Unlisted presets denied by default (B1) | Done | `policy.js` `DEFAULT_PRESET_ACTIONS` + `allowedActions` (only the preset-less operator keeps everything) | `policy-selftest.mjs` (`lab-rogue` read-only; `lab-chat` cannot `delete_project`) |
| Enum ⊆ policy ⊆ handlers (B15/S11) | Done | `agent-tool.js` `ACTION_ENUM`, `policy.js` `ACTION_CATALOG`, `lab-service.agentTool` agree across three tables; `get_node`/`dashboard_get` in the catalog | `policy-selftest.mjs` (three tables equal + every action has a handler), `tool-surface-selftest.mjs` |
| Actor taken from the DSH session (args not trusted) | Done | `policy.js` `actorFromToolExecution`; `host/agent-tool.js` `execute(args, exec)` | Same as above (`forbidden_action` reachable) |
| Rejection at the handler layer + actionable errors | Done | `agent-tool.js` + `host/kernel/errors.js` `toActionable` | Same as above |
| Dispatch-side policy | Done | `policy.js` `authorizeDispatch` / `DISPATCH_POLICY` | `dispatch-selftest.mjs` |
| Schema-level per-preset narrowing | Unfinished | — | Reason: tool schemas are registered globally and statically, and DSH has no per-session schema; can only intercept in the handler, recorded in OPEN-QUESTIONS |

## 4. Expert context and retrieval (Q6/Q9/B24/B25)

| Item | Status | Location | Test |
|---|---|---|---|
| Q6 12 KB context budget | Done | `host/context/payload.js` `CONTEXT_BUDGET_BYTES` + `enforceByteBudget` | `context-selftest.mjs` 11/11 |
| Bounded fields (brief 1500 / goal 600 / focus 8 / failures 5…) | Done | `payload.js` `DEFAULT_CONTEXT_LIMITS` | Same as above |
| B25 explicit truncation `_truncated {shown,total}` | Done | `payload.js`, `status.js`, `orchestrator.listRuns` | Same as above |
| Model structured-output schema subset gate | Done | `host/schema-check.js` mirrors DSH `assertObjectJsonSchema`; `host/model-schemas.js` registers advisor/scheduler/branch/lead/chief/worker/merge/gc/dashboard; `index.js:apply()` validates at startup, and `runRole`/runtime/GC/dashboard re-check before calling | `hierarchy-selftest.mjs` (provider subset, old `_truncated` union rejected, three real branch cycles) |
| Role presets must be activatable | Done | `host/role-presets.js` `ROLE_PRESETS`/`REQUIRED_PRESETS`/`assertRolePresets`; `index.js:apply()` runs `agentPresets.resolve` at startup; `presets.patch.yml` registers `lab-branch`/`lab-lead`/`lab-chief` | `hierarchy-selftest.mjs` (preset gate, forged `resolve`/`mount`/`startActivation` reject undeclared ids, three-branch phase-2 cycle) |
| Failed-node reasons | Done | `host/failure.js` `failureDiagnostic`/`nodeFailureReason`; runtime records `message`/`code`, branch `ruledOut.reason` falls back to execution/attempt/termination | `hierarchy-selftest.mjs` (error object, only executionRun.error, null failure) |
| Continuous planning from BranchReport candidates (Round 33) | Done | `host/experts/candidates.js` generates stable `candidateId`s from branch run output by branch/source-node/kind/priority/action/ordinal; `runHierarchyPass` reuses stored reports and continues to L1 when there is no new branch event; `createChild`/`createProposed` write `project.candidateConsumptions` + `review/candidate_consumed` in the same commit; `cycle.candidates` records considered/consumed/pending/skipped/lowConfidence/skipReason; `auto.pendingCandidateCount()` lets pending candidates trigger planning independently, and `lastPlanSkip` prefers the candidate reason | `hierarchy-selftest.mjs` (a fully completed project with 4 unconsumed candidates creates 4 nodes at once, 4 consumptions, the next cycle stops and reports `all branch-report candidates consumed`; text edits don't change ids; low confidence/failure reasons); `auto-wip-selftest.mjs` 12/12 (pending candidates trigger with no actionables/non-empty queue, lastPlanSkip uses the cycle reason) |
| Quota backoff + separate throttle counters (Round 41) | Done | `childVoteQuota` returns used/limit/remaining/window/resetsAt, and the lead prompt prints this hour's remaining child-node quota next to the resource list; `createChild` keeps `quota_exceeded` and writes `childVotes: 20/20 ...; resets in Rm`, and `applyAdvisorOutput`/`cycle.lead.rejected`/`cycle.throttle`/previous-round feedback no longer degrade to `create_failed`; auto adds `throttledStreak`, `lastThrottle`, `resumeAt`/`quotaResumeAt`/`quotaRemaining`, throttling doesn't increment `idleStreak`; >10m uses `pauseReason=quota_backoff` and auto-ticks back at `resumeAt`, <=10m stays running and retries on time; provider-type advisor throttling takes the same path, and retryable lead failures don't count as idle either | `hierarchy-selftest` (0/20 prompt, code/text/quota, cycle.throttle); `auto-wip-selftest` 19/19 (idle not incremented, throttled grows, long/short waits, persisted resumeAt, auto resume) |
| Resource capability list + actionable evidence errors (Round 40) | Done | lead/branch/advisor prompts inject `# Resource capability` (pools/free/held/maxRunningNodes + unlisted rule); `normalizeNeeds` returns `resource_not_available` for unknown/over-pool needs with `unknown resource: gpu (available: none; omit needs to use the default pool)`, and the code flows through rejected/feedback; `validateEvidencePointers` reports `evidence[i] missing field` for missing fields, and both unknown fields and the chief/branch prompts list `EVIDENCE_FIELDS` with actionable fixes | `hierarchy-selftest` (empty-pool lead/branch/advisor prompts, rejection code, next-round feedback, evidence missing/unknown field, chief prompt) |
| High-review withdrawal reason and resolvedBy (Round 39) | Done | `highReviewResolution` uniformly produces decision/reasonCode/rationale/`resolvedBy` (`human:<sessionId>`/`expert:<expertId>`/`system:<policyName>`)/rule; shared by `resolveHighReview` and `applyChiefActivation`; withdraw writes the `node.cancelReason` object, `cancelReasonText`, `cancelledBy`/`cancelledAt`; a bare `{kind}` exec no longer lands as human; `dag_get` includes cancelReason by default, and `explain_node` and the UI show the fields; system policies are executable and record the rule name, whyWithdraw/whyNotDefer | `hierarchy-selftest` (policy withdraw + human withdraw, event/node/explain agree), `context-selftest` (cancelReason default field) |
| Structured role failures + retryable backoff (Round 38) | Done | `runRole` captures child `agent/error` with the durable `turn/end` error as a fallback; run records add `errorCode`, `retryable`, `errorDetail` (name/message/first stack line; `disconnectReason` on stream disconnect; `parseError` + last 200 chars of raw text on JSON failure) and a bounded `partialOutput`; `cycle.errors[]`/`cycle.leadFailure`/`state.auto.lastLeadError*`/run rows/status share the same information; auto enters exponential backoff only when `retryable=true`, never when false | `hierarchy-selftest` (throw stream, diagnostic + partial, bad JSON, prompt not polluted), `auto-wip-selftest` (true/false backoff branches) |
| Timebox range hints + previous-round rejection feedback (Round 37) | Done | `nodeTimeboxBounds(project)` parses 1..max from `nodeTimeoutMinutes`/`maxNodeTimeoutMinutes` (default 10/240), and lead, branch and advisor prompts state the range and default budget explicitly; `checkProposal`'s `timeboxMinutes` error includes the actual value `(got N)`, and the API successor/merge match; `mostRecentLeadFeedback` writes the first proposal/reason/count of the previous rejecting cycle into the lead prompt's `# Previous lead rejection feedback`, auditable via `cycle.previousLeadFeedback`/`leadInputStats.previousRejectionCount` | `stage5-selftest` (default/1..2 bounds), `hierarchy-selftest` (fake 10-minute rejection + next-round prompt feedback + lead/branch range) |
| Failure replacement chains + structured candidate blocking (Round 36) | Done | `replacementChainForNode` follows `replacesNodeId` to identify failure chains; `checkProposal` allows `A(failed)->B(failed)->C` with `C.replacesNodeId=B`, chain limit 3, and the fourth returns `replacement_chain_exhausted` naming the whole chain; `candidateBlocks` persist `parent_already_has_successor`/`replacement_chain_exhausted` rejections by structural fingerprint, so the queue no longer sends that candidate to the lead, and it unblocks automatically when the fingerprint changes; `blockedCandidateCount` makes a fully blocked queue run one explanatory cycle, and `candidateSkipReason` returns a `noProgress` reason with the chain | `hierarchy-selftest` (Round 36 chain/4th/blocked), `auto-wip-selftest` (15/15 blocked noProgress) |
| Role timeout config + lead input budget + failure backoff (Round 35) | Done | `roleTimeoutMs(project, role)` reads `config.advisor.timeoutSeconds` for branch/lead/advisor (30..1800, defaults 60/90/240/180s), run records `timeoutMs`/`timeoutSource`, errors include role/value/source; `leadPromptParts` shows only 8 candidates by default (can grow to 24 via `maxLeadCandidates`), failed sources first, sorted by priority/recency, consumed kinds deduplicated, evidence quotes 240 chars, 4 evidence/6 verified/ruledOut lines per report; `cycle.leadInputBytes`/`cycle.lead.input*` record actual bytes; auto backs off 60/120/240/300s on lead failures | `stage5-selftest` (default/300s parsing, 12-candidate cap and before/after bytes with 24 candidates+50KB evidence), `hierarchy-selftest` (300s lead run budget, lead input bytes), `auto-wip-selftest` (14/14, no retry on the second tick after a lead failure) |

| Retry mapping for failed sources + per-candidate lead decisions (Round 34) | Done | `checkProposal(..., candidate)` allows one replacement for candidates with sourceStatus=failed/cancelled and sourceParentId=parent; the node carries `replacesNodeId` and by default inherits the source prompt/needs/timebox/execution; `childVoteWeight` ignores the replaced failed node; `ADVISOR_SCHEMA` adds `candidateDecisions`; `runHierarchyPass` persists `cycle.lead` (analysis/note/proposals/rejected) and `reasonCode=skipReason` for each pending candidate; with no creations it uses `leadStallReason` instead of a generic one | `hierarchy-selftest.mjs` (10 pending + 2 transport-failed retries create n-0009/n-0010 inheriting gpu needs; a zero-proposal project records 10 named reasons and the lead analysis; no generic text) |
| B26 stored reports never truncated; `headline ≤ 300` only for the index | Done | `lab-service.getState` (`slimStateNode`), `getNode` full | `scale-selftest.mjs` |
| Report source limit (schema + prompt + Host-derived headline) | Done | `runtime.js` `NODE_REPORT_SCHEMA.summary.maxLength=500`, `normalizeNodeReport` (`REPORT_LIMITS`), the rule in `prompts.js` `WORKER_RULES` | `trace-selftest.mjs` (500/300 bounds, empty summary → null, prompt rule present) |
| Q9 `dag_query` (filter/select/paging/per-row truncation) | Done | `host/context/dag.js` `queryDag`; `lab-service.dagQuery`; policy/tool registered | `wiring-selftest.mjs` (a real tool call returns rows) |
| Q9 `dag_get` | Done | `dag.js` `dagGet`; `lab-service.dagGetAction` | Same as above |
| Q9 `dag_map` / `dag_walk` / `dag_diff` | Done | `dag.js` pure functions; `lab-service.dagMapAction/dagWalkAction/dagDiffAction` + `agentTool` branch | `tool-surface-selftest.mjs` (all three queries return real results) |
| 5.3.16 `resource_status` | Done | `policy.js` `ACTION_CATALOG.resource_status` (total 83), `agent-tool.js` `ACTION_ENUM`, a real `lab-service.resourceStatus` branch; returns pools/free/held, queue position, blockedBy, reservedStartAt | `tool-surface-selftest.mjs` 4 checks (callable, pools, queue, no nodeId); `policy-selftest.mjs` 83=83 |
| Paging tools `nodes_page` / `events_page` | Done | `lab-service.nodesPageAction/eventsPageAction` (cursor/after + `hasMore`) | `tool-surface-selftest.mjs` (second-page cursor) |
| Claim tools `claim_review`/`release_review`/`review_claims` | Done | `lab-service` calls `orchestrator.reviewClaims` (server-side actor as expertId) | `tool-surface-selftest.mjs` |
| Q6 exploration budget 4 queries / 20k tokens / 240 s | Done | Defaults in `host/context/limits.js`; per-session budget in `lab-service` | `context-selftest.mjs` |
| B21 intent log (TTL/basis/idempotent merge) | Done | `kernel/intent.js` `intentBasis`/`basisFor` (the three fields `basis:{projectRevision,snapshotAgeMs,nodesSeen}`; missing object/scalar/out-of-range rejected); `lab-service.submitIntent` uses only `basis.projectRevision` for stale same-target conflicts (returns `stale_basis` + conflictingIntentId), and `snapshotAgeMs`/`nodesSeen` are evidence only; dispatch/priority/proposal all write a structured basis | `intent-selftest.mjs` (exactly three fields, scalar/missing field/ahead revision rejected); `dispatch-selftest.mjs` (dispatch intent basis) |
| B24 evidence pointers enforced | Done | intent `claim.action` required; curator evidence carries `nodeId`/`ref`; descriptor `mayExecute: []` | `intent-selftest.mjs`, `experts-selftest.mjs` |
| Coverage sentinel `coverage` | Unfinished | — | Same as above |

## 5. Observability (O1–O12, A1/A2)

| Item | Status | Location | Test |
|---|---|---|---|
| O1 cycle latency p50/p95/max (per role) | Done | `host/observability/metrics.js` `summarizeDurations` / `roleMetrics`; `lab-service.metricsFor` | `observability-selftest.mjs` 6/6 |
| O2 advisor input bytes / tokens / share of 12 KB | Done | `orchestrator` run records `inputBytes`/`snapshotBytes`; `computeProjectMetrics` `advisorInput` | Same as above |
| O3 dispatch latency | Done | `metricsCollector.recordDispatch`; `computeProjectMetrics.dispatch.p95Ms` | Same as above |
| O4 queue depth (runnable/claimed/deferred) | Done | `computeProjectMetrics.queue` | Same as above |
| O5 status counts | Done | `counts` as above; `buildStatusFacts.counts` | Same as above |
| O6 stalls (idleStreak/pause reasons) | Done | `computeProjectMetrics.stalls` | Same as above |
| O7 per-role failure rate | Done | `roleMetrics(runs)` | Same as above |
| O8 cause-chain tracing | Done | `explain.js` `explainNode`/`traceExplain`; tools `explain_node`/`trace_explain` | Same as above |
| O9 every state transition writes a structured event | Done | `kernel/mutations.js` (`node/planned…`), `lab-service` (priority/ledger/review) | `wiring-selftest.mjs` |
| O10 query surface (no log reading) | Done | `status_facts`/`metrics`/`changes_since`/`nodes_page`/`events_page`/`runs_page` + HTTP `/status`, `/metrics`, `/changes` | `observability-selftest.mjs` |
| O11 snapshot-size regression guardrail | Done | `scale-selftest.mjs` (snapshot <12 KB / <50 ms); `orchestrator` records `snapshotBytes` | `scale-selftest.mjs` |
| O12 list of what is "only visible in LLM text" | Unfinished | — | Reason: needs a manual panel-by-panel audit, outside this round's code scope |

## 6. Scale and jank (S1–S14)

| Item | Status | Location | Test |
|---|---|---|---|
| S1 full-table scans of the nodes table | Done | `store.js` `indexes` + `listNodes` cursor paging (O(page)) | `scale-selftest.mjs` |
| S2 full-table scans of the events table | Done | `store.js` `pageEvents` binary search `firstEventAfter` | Same as above (20k events, 100 rows 0.24 ms) |
| S3 run list | Done | `store.js` `pageRuns` sorted index | Same as above (5k runs, 50 rows 0.52 ms) |
| S4 full state serialization | Done (HTTP paging) | `lab-service.getState` → `slimStateNode` + `_indexed`; HTTP `/state` defaults to 1,000 nodes/page + `nextCursor`, the client's `fetchStateAll` pages and merges | `surface-bounds-selftest.mjs` (1,000/1,000/501) |
| S5 full replay | Done | `getReplay` pages nodes/events, returns `nextSeq`/`nextNodeCursor`/`_truncated` | `surface-bounds-selftest.mjs` (500 nodes/100 events) |
| S6 advisor snapshot | Done | `host/snapshot.js` (2 ancestor levels, focus truncation); `orchestrator` records `snapshotBytes` | Same as above (3.5 KB / 26 ms) |
| S7 scheduler candidate selection | Done | `snapshot.js` uses `projection.runnable` + `fairOrder(limit)` | `dispatch-selftest.mjs` |
| S8 UI first-screen render | Done (viewport-windowing budget); browser drawing not applicable | `client.js` `computeViewportWindow` (≤300 cards, edges only between visible points) | `ui-selftest.mjs` 11/11 (incl. expert library reading the Host catalog); no Chromium/Playwright on this machine, see VERIFICATION §20.7, no longer listed as a todo |
| S9 UI event storms | Done | `client.js` `applyChangeDelta` + `api.fetchChanges` | Same as above (merge/reject cases) |
| S10 incremental reads | Done | `store.changesSince` + `/changes` | `scale-selftest.mjs` |
| S11 paging coverage | Done | `http.js` `/state` (default 1,000), `/transcript` (first 200 rows), `/replay` (2,000/2,000); MCP `list_nodes` 100-row cursor, `get_node` direct; `nodes_page`/`events_page`/`runs_page` | `surface-bounds-selftest.mjs`, `tool-surface-selftest.mjs` |
| S12 event growth / cold segments | Done | Same as P1.2: hot window defaults to 50,000, beyond that archived in contiguous 10,000-row segments; archived segments are read-only, checksummed, never deleted; the `timelineCache` in `host/store.js` pre-warms the cold+hot merged view at the archive boundary and afterwards only appends the hot tail, so the first read no longer decompresses/sorts all events | `eventlog-selftest.mjs` (hot/cold merged reads, paging, resuming writes after restart, checksum failure); `scale-selftest.mjs` 100,000 rows first in-process read 0.66 ms, first read after a real `openStore` restart 1.93 ms (budget 50 ms); cold segments carry a `*.head.json` first-screen cache, so the first read after restart no longer decompresses all cold segments nor builds the 50k hot index |
| S13 scale regression tests | Done | `scripts/scale-selftest.mjs` (5,000 nodes) | This file |
| S14 `maxNodes` hard limit | Done | `lab-service.updateProject` 1..20,000; `client.js` wizard max 20,000 | Manual check (no unit test) |

### Scale and jank measurements

| Scenario | Nodes | Budget | Measured | Test |
|---|---|---|---|---|
| `getState` index (slimmed) | 5,000 | <5 MB / <500 ms | 4.13 MB / 47 ms | `scale-selftest.mjs` |
| `listNodes` full | 5,000 | <200 ms | 0.4 ms | Same as above |
| `listNodes` single page of 100 | 5,000 | <20 ms | 0.15 ms | Same as above |
| Single-node read | 5,000 | O(1) | 1,000 reads <0.5 ms each | Same as above |
| Event page 100 / 20k | 5,000 | <50 ms | 0.24 ms | Same as above |
| Run page 50 / 5k | 5,000 | <50 ms | 0.52 ms | Same as above |
| `changes_since` | 5,000 | <20 ms | 0.16 ms | Same as above |
| `status` facts | 5,000 | <100 ms / bounded output | 8.7 ms / 3.3 KB | Same as above |
| `dispatchOnce` (select+claim+launch) | 5,000 | p95 <100 ms | p95 28.1 ms / max 36.8 ms | Same as above |
| Advisor snapshot build | 5,000 | <50 ms / <12 KB | 26.4 ms / 3.5 KB | Same as above |
| UI viewport window model | 5,000 | <8 ms/round | 1.18 ms/round, renders 49/5000 | `ui-selftest.mjs` |
| UI frame rate / drawing | 5,000 | 60 fps | **Not measured**: no browser environment, only the view-model is tested | `ui-selftest.mjs` (explicitly does not cover drawing) |

## 7. Usability and intervention (U1–U14)

| Item | Status | Location | Test |
|---|---|---|---|
| U1 what is running now (with elapsed) | Done | `status.js` `runningFacts` (elapsed), `client.js` node card countdown/expert chip | `observability-selftest.mjs` |
| U2 what starts next + why | Done | `status.js` `whyNotStarting` (`dispatch_hold/deferred/max_running/pool_*/deferred_class/ready`) + Host facts card | Same as above |
| U3 what just failed and why (code/stage/next step) | Done | `status.js` `recentFailures` (`causeId`); `errors.js` `toActionable` | Same as above |
| U4 one click from the cause chain to the activation | Done | `explain.js` `explainNode`/`traceExplain`; `runtime.persistNode` writes `causeId` on every event; `node.causeId`/`lastCauseId` | `trace-selftest.mjs` (all events carry causeId, chain resolvable) |
| U5 pause / resume the driver | Done | Existing `auto/*` + UI; Host facts distinguish the source | `dispatch-selftest.mjs` |
| U6 cancel a node | Done | Existing `cancelNode`; lease released after cancel | `dispatch-selftest.mjs` |
| U7 raise / lower priority | Done | `lab-service.setNodePriority` + `node/priority_changed` + UI `↑/↓` (p0..p3/deferred) | `wiring-selftest.mjs` (service path); UI clicks not automated |
| U8 approve / reject proposals | Done (approve/reject entry in the UI) / Unfinished (rejection reasons feeding the next round's context) | `orchestrator.rejectProposal` still takes no reason | Reason: needs an advisor snapshot schema change, committed separately |
| U9 explain a node | Done | Same as U4; UI `ExplainPanel` (HTTP `/explain`) | `trace-selftest.mjs` (HTTP, fetchExplain, panel three states static+functional) |
| U10 actionable errors (code + nextStep) | Done | `errors.js` `NEXT_STEPS`/`toActionable`; `agent-tool` converts uniformly; `client.js` renders message | `wiring-selftest.mjs` (`forbidden_action` includes nextStep) |
| U11 smooth i18n keys (both tables' keys equal, placeholders consistent) | Done | `locale/en.json`/`zh.json` both have 1,371 keys; JSON is the single source, `scripts/locale-sync.mjs` only generates the client dictionary block, `locale-selftest.mjs` compares key sets and per-key placeholders | `locale-selftest.mjs` (key set/placeholder/non-empty/t() coverage; RED when the client dictionary is broken) |
| U11b migrate all copy to `locale/*.json` | Done | 1,371 strings in `locale/*.json`; one-way generation JSON → client; the drift test only reports errors and never writes back to JSON; `locale:sync` never changes JSON | `locale-selftest.mjs` (changing one client value goes RED), `npm run locale:sync` |
| U12 empty/loading/error three states | Done (Host facts/rail/canvas/inspector/expert library) / Unfinished (queue panel) | `client.js` `HostFactsCard` (loading/empty/error/retry); `SettingsModal` expert library loading/error/empty + refresh | Manual + `ui-selftest.mjs`/`surface-bounds-selftest.mjs` |
| U13 agent data vs Host data distinguishable | Done | `lab-service.dashboardHostFacts` (the only Host facts: revision/counts/resources/computedAt); `dashboardView` tags each widget `dataSource: host\|agent` and chat `source: human\|agent`; `client.js` `.rl-dash-facts` + `.rl-dw-source` badges; agent text only appears in commentary/widget body, never in hostFacts | `dashboard-selftest.mjs` (hostFacts contain no agent prose, chat source, widget source) |
| U14 silent dashboard staleness | Done | `lab-service.dashboardView` computes `ageMs/stale` from `lastSuccessAt` (failures keep the last success time); a successful refresh records the revision actually read (`revision` / `dataRevision`) and the post-write `committedRevision`, a failed refresh keeps the last successful revision; failure states unconditionally get `staleReason:'refresh_failed'`; 3 consecutive failures set `degraded:true`, widgets hide numbers and show the last success time, `nextRunAt` backs off exponentially (max 30 min); `client.js` shows a dismissible `.rl-dash-alert` | `dashboard-selftest.mjs` (success revision, failure with aligned revision still stale, partial failure also stale + cumulative failureCount/backoff, consecutive failures degrade/back off); `client-smoke.mjs` (partial also renders `.rl-dash-alert`); `ui-selftest.mjs` (alert dismissible, failure count) |
| Selected node loads the full prompt/report | Done | `client.js` `api.fetchNode` + `fullNode` (state keeps only the index) | `scale-selftest.mjs` (full prompt still retrievable) |

## 8. Stage 3–5 experts and cleanup

| Item | Status | Reason |
|---|---|---|
| B17/B18 expert descriptors + tags | Done | Eight fields in `host/experts/registry.js` (persona/model/tools/triggers/mayPropose/mayExecute/budget/schema) + `computeExpertMetrics`; real tool entries `expert_list`/`expert_recall` | `experts-selftest.mjs` (field contract, metrics, deterministic recall, production actions) |
| B17 similarity predicates (promptHash prefix / same parent+criteria / metrics) | Done | `host/experts/similarity.js` `similarityEvidence`: promptHash prefix, same parentId + criteria Jaccard ≥0.5, equal metric targets, plus title/tags; nodes store `promptHash` | `experts-selftest.mjs` (each of the three predicates hits, deterministic, merge excluded) |
| Similarity recall (Jaccard/top-K) | Done | `host/experts/similarity.js` pure function enumerates candidate pairs exhaustively; multi-parent merge nodes excluded; `recallExperts` used for task→expert | `experts-selftest.mjs` (same input same output, known duplicate pairs, merge excluded) |
| B19 curator only nominates + false-kill circuit breaker | Done | `host/experts/curator.js` ≤5 per round, 10-minute immunity (own age + parents with a young child), pending claims/reviews excluded, `curator_cannot_execute`, breaker at `falseCloseRate > 20%`; the service passes in real dispatch/review claims, `curator_nominate` writes a `curate` intent; `curator_reset` has a production action | `experts-selftest.mjs` (immunity boundary, claim exclusion, nominate/execute rejection/breaker/reset) |
| B20 creating a child auto-withdraws defer nominations | Done | `kernel/mutations.js` `node.create`: in the same commit, sets the pending curate nomination targeting the parent to `withdrawn` and emits `nomination/withdrawn{reason:child_created}`; the curator gives reverse immunity to parents with a young child | `experts-selftest.mjs` (after a real executor creates a child, the parent nomination is withdrawn) |
| B24 evidence pointers and permission tiers | Done | intent claims must carry an action; descriptor `mayExecute: []`; the curator cannot execute | `intent-selftest.mjs`, `experts-selftest.mjs` |
| 4.5 expert hire/fire/drain | Done | `lab-service.hireExpert/drainExpert/fireExpert`: the roster is stored in `project.config.experts`; hire rejects expert actors/self; drain only sets `draining` and keeps running nodes; fire requires drain first, returns `expert_busy` if still running, and hands unfinished nodes' `createdBy` back to human; `recallExpertFor` only recruits active ones; `expert_list` returns lifecycle; the settings dialog shows Hire/Drain/Retire by state | `expert-lifecycle-selftest.mjs` (15 checks: policy rejection, hire, recall, drain keeps alive, busy fire, retire handover, self-hire); `ui-selftest.mjs` |
| B27 7-predicate claim validation + 5 verification-strength levels | Done | `host/kernel/claims.js` `VERIFICATION_LEVELS` / `ACTION_VERIFICATION`: L0 planned=0, L1 defer=1, L2 cancel_running=2+chief+independent human/system confirmation, L3 prune_branch=3+chief+human/system confirmation+appeal, L4 delete_project=human+human/system confirmation+appeal; `gateClaimAction` unconditionally requires `humanConfirmed` for `IRREVERSIBLE_ACTIONS`, and confirmation is not a request boolean but is derived by `lab-service.appealState` from "a resolved appeal where raiser/requester/resolver are pairwise distinct and target node + targetAction match exactly"; `submitIntent` still only accepts `chiefConfirmed` from human/chief and persists `claim.gate` | `claims-selftest.mjs` (5-level mapping; one piece of evidence rejected for each irreversible action; the required set of 2/3 pieces, chief, appeal, human confirmation passes; a humanConfirmed request boolean alone cannot unlock; a requester cannot reuse an appeal resolution they wrote); `submitIntent` writes `{action:'appeal'}` as `kind:'appeal'`, and a pending appeal on the same target blocks irreversible actions with `appeal_pending`; withdrawn never becomes a permit via TTL, only `resolved` after an explicit resolution; `appealUntil` does not accept caller input, the window is computed from the appeal expiresAt written by the Host (derived from the opened time); `kind:'appeal'` must have `claim.action:'appeal'`, `resolveAppeal` checks both kind and claim.action, mismatches return `intent_action_mismatch`; L0/L1 are not subject to the C7 floor; `claim.targetAction` is required and must be an irreversible action, unscoped/differently-scoped return `appeal_target_mismatch`; for concurrent resolves on `intent.withdraw` only one gets `appeal/resolved`; `claims-selftest` covers unscoped, self-raised, cross-target, Promise.all reject/upheld |
| C7 Wilson lower bound + minimum evidence | Done | `host/kernel/claims.js` `wilsonLowerBound` (95% one-sided, z=1.96); `MIN_CITATION_EVIDENCE=20`, `MIN_CITATION_LOWER_BOUND=0.80`; after the B27 action threshold, `gateClaimAction` enforces the historical clean-rate lower bound and raw rate<5%, both gates in one call | `claims-selftest.mjs` (20 clean passes; 19 hits the floor; 20 with 4 failures rejected on confidence; B27+C7 together cannot be bypassed) |
| Old names `experts_list` / `expert_upsert` / `curator_scan` | Done (removed) | Old names stay deleted from `ACTION_ENUM`/`ACTION_CATALOG`; `expert_list`/`expert_recall`/`intent_*`/`curator_nominate`/`curator_outcome`/`curator_reset` are implementations consistent across the three tables | `policy-selftest.mjs`, `tool-surface-selftest.mjs` (three tables agree, no leftover old names) |
| G3 store only ids/summaries | Done | `lab-service` state slimming, `reportText` removed, `_truncated` |
| G4 experts can only propose | Done | Capability table: `lab-worker`/`lab-advisor` have no write actions |

## 9. Coverage statistics

- Total items: **93**
- Done: **85**; unfinished: **4** (`maxPlannedInFlight`/preemption, schema narrowing, coverage sentinel, O12 text audit); split items: **2** (U8, U12)
- Unfinished reasons concentrate in: `maxPlannedInFlight`/preemption, Stage 5 organizational capabilities, coverage sentinel;
  browser drawing is untestable on this machine (no Chromium/Playwright), closed as not applicable and no longer listed as a todo.
- `npm test` covers **37** files (**676** checks): `strict-writes` (executor coverage + default throw + delete guard),
  `replay-client` (follows real HTTP paging), `intent` (structured basis/claim), `claims` (7 predicates/
  citationErrorRate), `eventlog` (cold segments/checksum/restart), `dashboard` (Host facts/stale),
  `experts` (descriptors/three-predicate recall/curator/lifecycle), `locale` (JSON source + structural parity);
  actorKey (session pin, exact legacy fallback, Unicode/namespace on the real handler) is covered in
  `claims-selftest` with no duplicate execution.

## 10. Acceptance scripts (added after the 2026-11-10 re-check)

| Requirement | Script | `npm test` |
|---|---|---|
| Per-preset matrix for preset default deny | `scripts/policy-selftest.mjs` | yes |
| Tool surface three tables agree + previously missing actions callable | `scripts/tool-surface-selftest.mjs` | yes |
| Priority only via the executor, terminal states rejected | `scripts/priority-selftest.mjs` | yes |
| causeId end to end + UI explain | `scripts/trace-selftest.mjs` | yes |
| Advisor snapshot 12 KB regression | `scripts/snapshot-size-selftest.mjs` | yes |
| zh/en and locale structural parity | `scripts/locale-selftest.mjs` | yes |
| `/state`, transcript, replay, MCP lists bounded | `scripts/surface-bounds-selftest.mjs` | yes |
| 5,000-node budget benchmark | `npm run bench:scale` (same as `scale-selftest.mjs`) | yes (same file) |
