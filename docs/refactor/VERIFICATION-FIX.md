# Fix record for issues from the independent re-check

> Input: [`VERIFICATION.md`](VERIFICATION.md) (50 PASS / 114 FAIL / 10 not measured, conclusion "cannot go to production today").
> This round only fixes the 5 defects named by the re-check and adds acceptance scripts; **no new features**.
> Branch `refactor/v2`, commits `218fe32`, `5f2ec13`, `317543c` (this file is the doc commit).

| # | Re-check defect | Fix | Commit | Regression test |
|---|---|---|---|---|
| 1 | **Security B1**: `PRESET_POLICIES` lacks `lab-chat`/`lab-merge`/`lab-dashboard`; unlisted presets fall back to 77 actions, so `lab-chat` can `delete_project` | Added three explicit policies; unlisted presets use `DEFAULT_PRESET_ACTIONS` (15 read-only), actor kind=`legacy`; only the preset-less operator keeps everything | `218fe32` | `policy-selftest.mjs`: per-preset assertions that dangerous actions are rejected; `lab-chat`'s `delete_project`/`start_node`/`cancel_node`/`auto_stop` all `forbidden_action`; `lab-rogue` read-only; operator full |
| 2 | **Half-wired B15/S11**: 15 enumerated actions have no handler (`unknown_command`); `get_node`/`dashboard_get` are implemented but not in the catalog | 11 filled in: `dag_map/walk/diff`, `nodes_page/events_page`, `claim_review/release_review/review_claims`, `health`; `get_node`/`dashboard_get` added to `ACTION_CATALOG`; unimplemented `intent_*`/`experts_*`/`curator_*` removed from enum and catalog | `218fe32` | `tool-surface-selftest.mjs` calls each one for real; `policy-selftest.mjs` asserts enum ≡ catalog and every action has a handler |
| 3 | **B7 priority bypasses the executor**: `setNodePriority` calls `store.saveNode` directly and returns ok even for running/completed | Both `setNodePriority` and `updateNode` go through `kernel.executor.commit` (`node.setPriority`); outside planned/proposed it returns `priority_frozen` (with nextStep), and the kernel mutation re-validates | `218fe32` | `priority-selftest.mjs`: planned accepted and produces one executor event; running/completed rejected with node/events unchanged; direct kernel calls rejected too |
| 4 | **B26 reports have no limit at the source**: `summary` has no `maxLength`, the prompt has no limit, the runtime produces no `headline` | schema `summary.maxLength=500`; `WORKER_RULES` states the 500/300 rule; `normalizeNodeReport` clamps before persisting and derives a Host-owned `headline ≤300`; list fields are bounded | `5f2ec13` | `trace-selftest.mjs`: 900-char summary→500, headline→300, empty summary→null, schema/prompt rules present |
| 5 | **U4/U9/O8 cause chain not on the main path**: `persistNode` events have no `causeId`, the UI has no explanation entry | `persistNode` writes a `causeId` on every event (start/resume generate an activation cause that is reused afterwards); HTTP `GET /explain`; Inspector adds `ExplainPanel` (loading/empty/error/retry) | `5f2ec13` | `trace-selftest.mjs`: all events carry causeId, chain resolvable, phase carries causeId, HTTP/UI call paths present; `observability-selftest.mjs` keeps covering the explain API |

## Acceptance scripts (the re-check requires "claims must be guarded by scripts")

| Script | Coverage | Wired into |
|---|---|---|
| `scripts/policy-selftest.mjs` | preset matrix, default deny, three tables consistent | `npm test` |
| `scripts/tool-surface-selftest.mjs` | the 11 actions that used to be `unknown_command`; removed items no longer advertised | `npm test` |
| `scripts/priority-selftest.mjs` | the three write paths service/kernel/updateNode | `npm test` |
| `scripts/trace-selftest.mjs` | causeId end to end, explain's three states, report limits | `npm test` |
| `scripts/snapshot-size-selftest.mjs` | 2,000 nodes, <12 KB, <50 ms | `npm test` |
| `scripts/i18n-parity.mjs` | inline zh/en keys equal, no duplicates, placeholders consistent, locale structure equal | `npm test` |
| `npm run bench:scale` | 5,000-node budget (same as `scale-selftest.mjs`) | `package.json` |

## Risks remaining after the fix (out of scope for this round)

- 64 legacy `store.saveNode`/`appendEvent` calls remain (visible with `kernel.strictWrites=warn`); only priority,
  node creation/transition, dispatch claims and other main paths are on the executor.
- `getState` still returns the full node index (5k=4.13 MB); the full single node comes from `/node`.
- The UI cause-chain panel only has static wiring and three-state checks, **no browser automation**; drawing/FPS still marked not measured.
- Stages 3–5 (intent log, expert registry/similarity, curator) are not implemented; the corresponding actions were removed from the enum.
- `locale/*.json` still only has meta; UI copy is in the inline table in `client.js` (parity is guarded, migration not done).

## Second re-check round (`docs/refactor/VERIFICATION.md` §14)

| Item | RED (real run before the fix) | Fix | GREEN |
|---|---|---|---|
| T1 trace fake path | real `runtime.cancel(planned)` → `causeId:null`, `explain_node` `causeChain:[]` | `persistNode` synthesizes an action cause for all events; `explain` falls back to `lastCauseId`; store adds causes for merge/GC/reconcile | `trace-selftest` cancel chain non-empty |
| T2 empty assertion on removed actions | the old assertion `thrown===null || unknown_command` would let silent acceptance through; the wrapper actually returns `unknown_action` | assert exactly `unknown_action`, plus mutation checks for `{ok:true,null}`/other codes | `tool-surface-selftest` passes |
| T3 i18n unquoted keys | zh/en each have 4 duplicate groups `panel/title/subtitle/badge`; the quoted new keys were overwritten by later writes | the parser recognizes both key forms and compares resolved maps; overwritten duplicates deleted | `i18n-parity` passes |
| T4 priority actor | `lab-chat`'s `set_priority` event actor = `{kind:human,id:operator}` | the actor is passed from the tool session into `setNodePriority`/`updateNode`; HTTP without an actor is still operator | `priority-selftest` asserts `sess-chat-1`/expert |
| B15 dag contract | `dag_map` with 5,000 owners = **372,846 B**; `dag_walk` has no byte limit; `dag_*` has no `revision`; `sinceRevision` not passed through | 6 KB/24 KB prefix bisection + explicit `_truncated`; all carry `revision`; 16 snapshot histories honour `sinceRevision` (unknown/ahead → `diff_unavailable`) | `tool-surface-selftest`: map <6 KB (measured ~6.1 KB incl. metadata), walk <24 KB, since contains only new nodes |
| O8 cause hole | `node/cancelled` for a planned cancel has causeId null | runtime action cause + store fallback (merge/GC/reconcile/dashboard) | `trace-selftest` merge/GC events have a cause |
| S11 unbounded | `/state` 4.13 MB; `/transcript`, `/replay`, MCP list_nodes return everything | `/state` 1,000/page + client paging; transcript 200, replay 2,000/2,000, MCP 100 + cursor | `surface-bounds-selftest` (state 1,000/1,000/501, replay <1 MB) |
| allowed duplicates | `dag_*` appears twice in `allowed` | `allowedActions` deduplicated | `policy-selftest` no duplicates |

## Re-check conclusions compared

| Re-check item | Before fix | After fix |
|---|---|---|
| `lab-chat` → `delete_project` | deletes the project successfully | `forbidden_action` |
| 15 actions | `unknown_command` | have a handler or are removed |
| priority change on running/completed | returns ok | `priority_frozen`, node unchanged |
| summary length | unlimited | schema 500 / clamp on persist / headline 300 |
| event causeId | empty on the run path | every run event carries causeId, queryable in the UI |
