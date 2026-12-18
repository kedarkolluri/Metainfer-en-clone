# 05 · M0 implementation and verification record

> Date: 2026-10-23 · DSH `0.2.1-rc.2` · profile `web` · GUI `http://127.0.0.1:3080`
> Workspace: `<workspace>` · the plugin is the repo root

## 1. M0 deliverables

| File | Contents |
|---|---|
| `package.json` | Bundle manifest: `dsh.bundle.patch` array (`cordis.patch.yml` + `presets.patch.yml`), `dsh.client` (platform=web, immediately, inject layout/sidebar), `exports`, `files`, `dependencies.zod` |
| `cordis.patch.yml` | Host plugin row `id: metainfer-research-lab` |
| `presets.patch.yml` | 5 preset rows: `lab-worker` / `lab-advisor` / `lab-scheduler` / `lab-controller` / `lab-gc` |
| `index.js` | Host apply: open the storage domain → `ctx.provide('metainferLab')` → register HTTP routes |
| `host/store.js` | `metainfer_research_lab` domain (per-record) + M0 project record read/write (`createProject` is a stub reserved for M1) |
| `host/http.js` | `/api/metainfer-research-lab/{health,projects}` (GET/POST, behind the Connection auth fence) |
| `client.js` | ModuleLoader bundle: locale `metainferLab`, `main` panel, `sidebar.panellist` icon, health/projects fetch with loading/error/empty/list states, ErrorBoundary, theme tokens only |
| `locale/en.json`, `locale/zh.json` | Plugin display metadata (title/description) |
| `icon.svg` | Original DAG graphic icon (64×64, 953 B) |

Dependencies and static checks:

```text
pnpm install --ignore-scripts --store-dir <workspace>/.pnpm-store   → zod 4.6.7 installed
node --check index.js / host/store.js / host/http.js / client.js     → all PASS
JSON.parse(locale/en.json, locale/zh.json)                          → PASS
python3 xml.dom.minidom.parse(icon.svg)                               → PASS
```

> Note: the local pnpm default store is on a read-only path, so installation uses `--store-dir` pointing into the workspace; later `pnpm install` runs reuse that store.
> `node_modules/zod` lives inside the plugin checkout, and after DSH installs the plugin with `link:` it resolves it via the real path.

## 2. Installation result

```text
plugin_manager install_bundle target=<workspace>/dsh-metainfer-research-lab
→ application: applied
→ bundle: dsh-metainfer-research-lab · version 0.1.0
→ warnings: []
```

The first install failed: `ERR_PNPM_ADDING_TO_ROOT` (the profile is a pnpm workspace root, and `pnpm add` refuses to write root dependencies by default).
Handling: after writing `.npmrc` (`ignore-workspace-root-check=true`) in the profile, the retry succeeded; this is an official pnpm switch and only affects installs in that profile.

Environment changes:

- `~/.dsh/profiles/web/package.json`: added `"dsh-metainfer-research-lab": "link:<workspace>/dsh-metainfer-research-lab"`, and added it to `dsh.profile.bundles`
- `~/.dsh/profiles/web/.npmrc`: `ignore-workspace-root-check=true`
- `<workspace>/.pnpm-store/`: pnpm store (inside the workspace, avoiding the read-only path)
- `node_modules/zod` inside the plugin (zod 4.6.7)

## 3. Runtime verification

### 3.1 Host

| Check | Result |
|---|---|
| `plugin_manager list_plugins` | `include:metainfer-research-lab` · module `dsh-metainfer-research-lab` · enabled=true · **fiberPhase=active** |
| 5 preset rows | `include:preset-lab-{worker,advisor,scheduler,controller,gc}` all enabled=true · fiberPhase=active |
| `dsh --profile web --dump-config` | The plugin row and 5 preset rows all appear in the composed result; no parse errors |
| `Config.listConfigs name=dsh-metainfer-research-lab` | Entry exists, config status=`absent` (this plugin declares no Config schema, as expected) |
| `Service.listService service=metainferLab` | Not in the Inspect catalog: that catalog only lists Services known to DSH/catalogued by typert, and third-party `ctx.provide` Services aren't catalogued; fiberPhase=active shows `apply` completed (domain open → provide → routes registered) |

Inferred relation: in `apply`, `ctx.provide` and route registration only happen after `await openStore(ctx)` succeeds; fiberPhase=active proves neither step threw.

### 3.2 Client (live slots)

```text
Slots.listSubTree root=sidebar.panellist
→ occupants: plugins(0), schedules(10), metainfer-research-lab(20, active=true)

Slots.listSubTree root=main
→ occupants: plugins, conversation, schedules, metainfer-research-lab (active=true)
```

Note: the Client module loaded and registered successfully, and both the sidebar icon and the full-screen panel entry are active.

### 3.3 Unverified items and limitations

- **Browser visuals**: no browser control in this session, no screenshots; the user needs to refresh the GUI and click the sidebar "Research Lab" icon to confirm the M0 panel renders, light/dark themes and the Chinese copy.
- **HTTP round trip**: routes are behind the Connection auth fence, and no page token was searched for/used; path matching was checked statically (Host registers `/api/metainfer-research-lab/health`, Client uses relative `api/metainfer-research-lab/health`). When the panel opens it shows `Host ready · 0 projects`; this is the final confirmation the user can do.
- **Storage writes**: M0 only opens the domain and writes no records (`createProject` is a stub); the write path is first tested for real in the M1 project wizard.

## 4. Next steps (M1)

1. GitEngine: repo validation (`rev-parse --show-toplevel` / `--is-bare-repository` / branches / baseCommit).
2. Project creation wizard + real `project` persistence fields (brief, repo, config, counters).
3. DAG data model (nodes/edges/plan state) and the root node `planned`.
4. DAG canvas (layered layout, node cards, edges, selection, pan/zoom) and node inspector (read-only + prompt editing).
5. `/state`, `/events`, `/commands` routes and Client polling.

---

# M1 implementation and verification record (2026-10-23, same day, continued)

## M1 deliverables

| Part | Contents |
|---|---|
| `host/git-engine.js` | `git rev-parse --show-toplevel/--is-bare-repository/--absolute-git-dir`, branch list, default branch, baseCommit, dirty; all commands via `ctx.subprocess.spawn` (bounded, collected output, timeout abort) |
| `host/store.js` | Access layer for projects/nodes/runs/cycles/events of the `metainfer_research_lab` domain, `__` composite keys, per-project async lock, event sequence and 5000-entry retention |
| `host/lab-service.js` | Project creation (git validation + baseCommit + root node `planned`), state projection (revision short-circuit, resource view), events paging, `node.edit` / `project.update` (revision+event) |
| `host/http.js` | 6 routes: `/health`, `/projects` (GET+POST), `/repo`, `/state`, `/events`, `/commands`; unified `{ok,data}` / `{ok,error}` envelope |
| `index.js` | Open domain → GitEngine → LabService → `ctx.provide('metainferLab')` → route effect; `inject = ['connection','storageDomain','subprocess']` |
| `client.js` | Full M1 UI: project list/creation wizard (repo validation, branch selection, brief/initial prompt, resource pools, concurrency/node/timeout settings), workbench (top bar, node group column, layered DAG canvas + pan/zoom/fit/select, inspector editing prompt/completion criteria/time limit, activity log), 1500/2000ms polling + revision short-circuit + visibility pause + backoff retry |
| `scripts/selftest.mjs` | Offline self-test: real demo repo + in-memory storage + local subprocess adapter + direct HTTP handler calls |

## Self-test results (17/17 passing)

```text
PASS validateRepo(demo repo) / non-repo rejected / relative path rejected
PASS createProject (root node planned, baseCommit, worktree path, 2 events)
PASS getState + revision short-circuit
PASS updateNode prompt / updateProject brief (revision 2, 3)
PASS events ordered paging / listProjects / invalid config rejected / unknown project rejected / health
PASS routes: 6 endpoints registered (GET/POST methods match)
PASS HTTP health / repo validation envelope (ok + not_git error)
PASS HTTP project list + create + state + events + node.edit + unknown_command
PASS HTTP malformed JSON returns ok:false bad_request
```

How to run: `cd dsh-metainfer-research-lab && node scripts/selftest.mjs`

## Runtime load verification

- Disabling and re-enabling the bundle (`set_bundle false/true`) triggered an HMR recomposition, and the Host plugin reactivated with the **M1 code**:
  `~/.dsh/metainfer-research-lab/activation.json` → `version: 0.2.0-m1`, Host PID unchanged (no restart needed).
- `plugin_manager list_plugins`: `include:metainfer-research-lab` fiberPhase=active; 5 preset rows active.
- Client slots (live): `metainfer-research-lab` in `sidebar.panellist` (order 20, active), and the same key in `main` active.
- Client static checks: `node --check client.js` passes; 172 zh/en locale keys aligned; only `--dsw-alias-*` tokens; no literal colours; no JSX; only `require('react')`.

## Unverified items and limitations

- **Browser end to end**: no browser control in this session (and the routes are behind the Connection auth fence, so no page token was obtained);
  the following needs the user to refresh the page and test:
  1. Sidebar "Research Lab" → project list/creation wizard;
  2. Validate the repo with the `demo-research-repo` path → create a project → see the root node cards;
  3. Canvas pan/zoom/fit/select, activity log;
  4. Edit the root node's prompt/completion criteria/time limit in the inspector and save (revision increments, still there after refresh);
  5. After refreshing the page, the project and root node are still there (storageDomain persistence).
- After a Client update the browser needs a **page refresh** to load the new `client.js` (client plugins don't go through the dev watcher).

## Dev-time reload methods (recorded for later milestones)

- Host code changes: `plugin_manager set_bundle dsh-metainfer-research-lab enabled:false → true` (or trigger a profile patch recomposition) hot-swaps without restarting the Host.
- Client code changes: refresh the browser page.
- Data directories: `~/.dsh/storages/metainfer_research_lab/` (domain data), `~/.dsh/metainfer-research-lab/activation.json` (activation marker),
  `~/.dsh/metainfer-research-lab/worktrees/<projectId>/` (worktrees created from M2 on).

---

# M2 implementation and verification record (2026-10-23, same day, continued)

## M2 deliverables

| Part | Contents |
|---|---|
| `host/runtime.js` | node anchor agent (cwd=worktree) + worker subagent activation (`lab-worker` preset, `outputSchema` NodeReport); worktree creation/reuse, auto commit, complete/fail/cancel, follow-up messages and waiting for `turn/end`, per-second watchdog + deterministic termination (cancel → dispose → jobs kill → `/proc` cwd scan SIGTERM/SIGKILL → nvidia-smi GPU check → finally release resources → verifiedClean), resource ledger and hard checks of `maxRunningNodes`/resource pools |
| `host/transcript.js` | `ctx.sessionQuery.readSurface` → flat transcript rows (user/assistant/reasoning/tool/tool-result, exclusive seq cursor, multiple rows of the same step share a seq) |
| `host/agent-tool.js` | Global `metainfer_lab` tool: projects/status/create_project/state/start_node/cancel_node/message_node/transcript, using the same service methods as the UI |
| `host/http.js` | New `GET /transcript` and `node.start` / `node.cancel` / `node.message` commands |
| `client.js` | M2 execution UI (4,248 lines): start/cancel/continue conversation, running countdown, report card, timeout/termination panel, followUps, transcript drawer (1s polling, composite-row dedup, collapsed tool calls, Esc closes), composer (completed unsealed leaves only) |
| `presets.patch.yml` | Fixed the required `dsh-tool-todo` config (`allowParallelInProgress: true`), so the worker preset mounts properly |

## Offline self-test

`node scripts/selftest.mjs` → **17/17 passing** (7 routes, HTTP contract, GitEngine, ProjectStore; the runtime is not in the offline tests).

## Real E2E (driven by the `metainfer_lab` tool, demo repo)

1. **Node execution success** (project `prj-2bad3d4e`):
   - the worktree was created at `~/.dsh/.../worktrees/prj-2bad3d4e/n-0001`, branch `dshex/prj-2bad3d4e/n-0001`, based on the demo repo's baseCommit;
   - the worker ran two `train.py` commands in the worktree and wrote `notes/lr_baseline.md`;
   - the structured report was persisted (9 metrics, next/risks), the Host auto-committed `5ed4826`, and `resourcesHeld` was released;
   - transcript row order and tool call contents were correct.
2. **Continued conversation**: `node.message` → anchor cold resume + `sendMessage` → new turn completes → second commit `63ac93c`,
   `followUps=1`, `reportText` updated, resources released again.
3. **Deterministic timeout** (1-minute timebox): within ~1s after the deadline the node failed (stage=timeout),
   `termination.verifiedClean=true`, `gpuFreed=true`, no leftover, resources released; the last tool call in the transcript is `tool call aborted`.
4. **Orphan process test**: the worker used `nohup sleep 240 &` + a foreground `sleep 240`; after termination there were no host-side processes with that worktree cwd.
   Observation: the DSH bash sandbox uses `bwrap --unshare-pid --die-with-parent`, so the sandbox process tree terminates when the tool is cancelled;
   the plugin Reaper remains a fallback (non-sandbox/detach scenarios), and `killedPids=[]` this time means the sandbox had already cleaned up.
5. **Start failure path**: when a preset config error was triggered deliberately, the node failed(stage=start), resources were released, and the project could be recreated to retry (an automatic retry command left for M4/V1).

## Unverified items

- Browser visuals/interaction (start button, countdown, report card, transcript drawer, composer): need manual confirmation after refreshing the page (no browser control).
- Client updates need a page refresh; Host updates hot-swap via bundle disable/enable (PID unchanged this time).

## Known issues

- The first start failed because the preset config lacked `tool-todo.allowParallelInProgress`; fixed. A V1 "retry failed node" command will follow.
- Testing produced 4 demo projects and several hidden sessions; V1 will provide project deletion and worktree cleanup.

---

# M3 implementation and verification record (2026-10-23, same day, continued)

## M3 deliverables

| Part | Contents |
|---|---|
| `host/snapshot.js` | advisor snapshot (leaves + 2 ancestor levels, budget, resources, failed/timeout, recentProposals, pendingProposals) and scheduler snapshot |
| `host/orchestrator.js` | advisor / scheduler one-shot activations (presets `lab-advisor`/`lab-scheduler`, `outputSchema`, 180s timeout); proposal validation (parent, title/prompt, needs, timebox, dedup, maxNodes); create children + commit + tag + seal the parent; scheduler `runtime.start` item by item with rejections recorded; `project.step` cycle (cycle lock, advisor pass + scheduler pass, runs/cycles persistence, events) |
| `host/store.js` | runs/cycles table access (`projectId__runId` / `projectId__cycId`) |
| `host/lab-service.js` | step / createSuccessor / listRuns / getRun; state derives `sealed`/`isLeaf` (counting only approved children) |
| `host/http.js` | `GET /runs`, `project.step`, `node.successor` |
| `host/agent-tool.js` | `metainfer_lab` adds step/successor/runs/run actions |
| `client.js` | M3 (5,327 lines): Step button + summary, add-successor modal, run records panel (2s polling + details), sealing UI, new activity-log events |

## E2E verification

- **Manual Step (auto-accept mode)** (`prj-2bad3d4e`): after root completed, Step → advisor run `run-aaa3a7e0` proposed 3 successors,
  the Host created `n-0002` and sealed root (tag `dshex/prj-2bad3d4e/n-0001`), scheduler run `run-3654f294` started `n-0002`;
  `n-0002` ran normally within its 8-minute timebox and produced a report.
- **Confirm-mode proposals** (`prj-588d22f1`, `acceptMode=confirm`): after root completed, Step → the advisor generated two
  proposed nodes `n-0002`/`n-0003`; root **stayed unsealed** (`sealed:false`), and the scheduler had no planned to start (skipped).
- **Approve/reject**: `node.approve n-0002` → parent `sealedAt` written, child moved to planned (baseCommit recomputed as the parent HEAD);
  `node.reject n-0003` → record deleted, pendingProposals back to zero; Step again → advisor skipped (no reviewable leaves), scheduler started `n-0002`.
- **Run records**: `GET /runs` returns the advisor/scheduler model, duration, stopReason, analysis, inputSnapshot, output, rejected;
  `GET /runs?runId` returns full details.
- **Bugs fixed**: ① the 2nd/3rd proposals in one advisor pass used to be wrongly rejected (candidate set recomputed after sealing) → the candidate set is now frozen within the pass;
  ② proposed children used to make the parent show `sealed:true` → now only **approved** children count toward sealing/leaf decisions (follow-up/auto corrected accordingly).

# M4 implementation and verification record (2026-10-23, same day, continued)

## M4 deliverables

| Part | Contents |
|---|---|
| `host/auto.js` | Auto-mode controller: auto.start/stop/resume, 2s scan, budget (maxCycles/maxWallClock/maxNodes/idleCycle/errors), `waiting` (pending confirmation), pause reasons and events, wake after approve/reject |
| Confirm flow | advisor generates `proposed` (no parent sealing, no worktree); `node.approve` (commit parent + tag/seal + move to planned)/`node.reject` (delete record, parent reviewable again); `maxPendingProposals` limit |
| `host/gc.js` | After timeout/cancel termination, spawns `lab-gc` asynchronously, producing a structured postmortem (cause/leftovers/cleanupRequested/recommendation/summary), writing the run and `termination.gcRunId/gcPostmortem`; does not block resource release |
| `host/reconcile.js` | At plugin load, marks stale `running` nodes failed (termination.kind=restart), releases resources and writes events |
| Config | Merge-style validation and update of `config.advisor.{acceptMode,maxProposalsPerPass,ancestorDepth,maxPendingProposals}`, `config.auto.*`, `config.models/prompts/git` |
| `host/http.js` / `agent-tool.js` / `lab-service.js` | `auto.start/stop/resume`, `node.approve/reject`, auto_status; state adds `auto`, `pendingProposals`; `node.edit` allows proposed |
| `client.js` | M4 (6,542 lines): auto-mode switch/status chip/confirmation modal, proposed cards with approve/reject, settings panel, GC postmortem and `gc` run details |

## E2E verification

- **Auto mode + confirm** (`prj-588d22f1`): `auto.start` → cycle 1 generated proposed and then entered `waiting/awaitingConfirmation`
  (not blocking other work); after approving `n-0004` it woke automatically → cycle 2 started `n-0004` → after reaching `maxCycles=2`
  `paused/maxCycles`; after `n-0004` completed it stayed paused (the budget isn't relaxed automatically).
- **Restart recovery**: on plugin hot reload, `n-0002` (running at the time) was reconciled to failed(stage=run, termination.kind=restart),
  resources released, no longer stuck in running forever.
- **GC cleanup**: after a 1-minute timeout node was deterministically terminated, `lab-gc` ran asynchronously and succeeded (role=gc), and the postmortem pointed out
  "the prompt deliberately required sleep 300, exceeding the 1-minute timebox" with `recommendation=none`; GC failure doesn't block resource release.
  Along the way, the `lab-gc` preset missing the `tool-fs-search.sampleOverCapGlobResults` config was fixed.
- **Config**: the full `advisor/auto` default config is written at project creation; `project.update {config}` supports nested merges (used by the client settings panel).

## Browser end-to-end confirmation still not done

Client M3/M4 are both verified statically + with stub-React; manual confirmation of Step, run records, auto mode, approve/reject, settings and the GC panel is needed after refreshing the GUI.

---

# V1 implementation and verification record (2026-10-23, same day, continued)

## V1 deliverables

| Part | Contents |
|---|---|
| `node.retry` | `runtime.retry`: start-stage failure → back to planned and restart; run-stage failure → follow-up with error context (cold-resume the anchor + `sendMessage`, reusing the follow-up complete/fail path) |
| `project.delete` | Rejects projects with running work (`project_busy`); stops auto mode; optional `removeWorktrees` runs `git worktree remove --force` one by one + deletes the worktree root; deletes projects/nodes/runs/cycles/events; branches and tags kept by default |
| Self-tests | `scripts/selftest.mjs` 19/19 (two new cases: retry delegation, deleteProject record cleanup) |
| `client.js` | V1 (6,868 lines): `↻ Retry` on failed nodes, delete from the project list (worktree checkbox off by default), delete from the top-bar project menu and return to the list |

## E2E verification

- **project.delete**: really deleted 5 test projects (`prj-89c138fb/prj-838e4ea3/prj-c35f8c94/prj-34c22b08/prj-94c0a614`), `worktreesRemoved=1` each;
  list/state/event records disappeared, hidden worktree directories were removed, Git branches and tags kept.
- **node.retry**: after a merge node was reconciled to failed(restart) by a hot reload, `retry_node` cold-resumed the merge session and continued with the failure context;
  then `finish_merge` committed successfully (see the V2 section), showing the run-stage retry path works.
- The start-stage failure back-to-planned path is covered by the selftest's runtime stub; the real scenario is corroborated by the M2 preset config error (back then the only option was recreating the project; now it can be retried).

# V2 implementation and verification record (2026-10-23, same day, continued)

## V2 deliverables

| Capability | Implementation |
|---|---|
| **Multi-parent merge nodes** | NodeRecord adds `kind:'merge'`, `parentIds[]`, `merge{state,conflictFiles,prepared,committedAt,headCommit}`; `node.merge` creates them (2–4 completed parents, which are frozen and sealed; tags renamed to `dshex-sealed/<project>/<node>` to avoid ambiguity with branch refs); for merge nodes `runtime.start` first prepares with a Host-side `git merge --no-ff --no-commit`, and on conflict starts the interactive `lab-merge` agent (no structured_output, doesn't complete on its own); `node.finish_merge` has the Host check `git diff --diff-filter=U`, auto-stage files whose conflicts the agent resolved (checking no `<<<<<<<` markers remain), then commit the merge commit and complete the node; running merge nodes allow `node.message` to continue the conversation; timeout/cancel use the same deterministic termination path |
| **Adversarial review with heterogeneous models** | `advisor.reviewers[] = {lens,provider,model,reasoningEffort?}` (≤4); the Host runs multiple advisor activations in parallel (preset `lab-advisor`, different lenses/models), records `lens/panelSize`, aggregates and dedups (parentId+promptHash), caps and persists; a single advisor is still the default path |
| **Token budget** | Aggregate `node.usage` and run.usage from `usage` in `assistant/message` of node/role sessions; with `auto.maxTokens>0`, `tokensUsed` over the limit auto-pauses with `paused/maxTokens`; shown in state/runs/client |
| **Remote push** | `project.push`: pushes the `refs/heads/dshex/<project>/...` and `refs/tags/dshex-sealed/...` that actually exist; `config.git.remote` configurable |
| **Agent tool** | `metainfer_lab` adds create_merge/finish_merge/push_project/update_project/retry_node/delete_project/auto_* and other actions |
| `client.js` | V2 (7,775 lines): merge creation/cards/conflict panel/finish merge/running merge conversation, reviewers settings, lens/panelSize/usage in runs, token display and maxTokens, push menu |

## E2E verification

1. **Multi-parent merge (conflict → interaction → commit)** (`prj-852ce8b5`): after root completed, two siblings were created manually (rewriting the same `notes/shared.md`),
   committing `4bb9faf`/`6711524` respectively; `node.merge parentIds=[n-0002,n-0003]` → merge node n-0004, and both parents were sealed;
   after start the merge preparation state was `conflict` (conflicted file `notes/shared.md`), and `lab-merge` kept both sides' conclusions in its first round;
   `finish_merge` committed merge commit `ff1a823`, `git rev-list --parents` shows two parent commits, A/B are both ancestors of HEAD, and the working tree is clean.
2. **Auto-stage fix verification** (`prj-80401352`): same conflict scenario; the merge agent only edited files without `git add` (the worktree's .git is read-only in the sandbox),
   and `finish_merge` had the Host detect no conflict markers → auto `git add` → commit `a310551` (two parents, A/B ancestors, content with both sides' conclusions);
   the "hot reload reconcile failed(restart) → retry_node → finish_merge" path was also verified along the way.
3. **Heterogeneous review panel** (`prj-d53b72c0`): `advisor.reviewers` with two lenses (methodology / compute) + two parallel advisor runs
   (`run-1286e59c`/`run-5f738114`, both with lens, usage, panelSize fields); the Host aggregated into 2 nodes, and the scheduler started only 1 under `maxRunningNodes=1`,
   with the other node waiting (`n-0003` planned).
4. **Token budget**: after the panel `auto.tokensUsed=247,875`; after `update_project auto.maxTokens=200000`, `auto_start`
   went straight to `paused/maxTokens` (no new cycle ran).
5. **Push**: `project.push` pushed 2 experiment branches + 1 sealing tag to a local bare remote (`<workspace>/metainfer-remote.git`),
   and `git --git-dir ... show-ref` confirmed the refs and commit hashes match.
6. **Issues fixed**:
   - multiple reviewers concurrently creating the same controller session conflicted → `ensureController` got a promise lock;
   - a seal tag with the same name as the node branch caused `git merge` ref ambiguity → tags renamed `dshex-sealed/...` + merge uses `refs/heads/...`;
   - the merge staging function lacked a `readFile` import (the exception was caught and misjudged as unresolved) → fixed and retested;
   - push included branches of planned nodes not yet created → now only pushes refs that actually exist.

## Final offline checks

`node scripts/selftest.mjs` → **19/19 passing**; `node --check` passes on all Host modules; `client.js` `node --check` passes;
Host plugin version `0.6.0-v2` hot-loaded (PID unchanged), and the client needs a page refresh to load the new 7,775-line version.

## Still needs manual confirmation (no browser control)

- Visuals/interaction after refreshing the GUI: all M1–M4 + V1/V2 UI paths (create/execute/converse/Step/run records/auto mode/approval/settings/GC/retry/delete/merge/review panel/tokens/push).
- Style details under light and dark themes; resource isolation and `nvidia-smi` checks in a real GPU environment (a no-op on this GPU-less machine, handled best-effort).


---

# V3 implementation and verification record (2026-10-23, same day, continued)

## Deliverables

| Part | Contents |
|---|---|
| `host/models.js` | Node/role model resolution, provider/model/effort/allowlist validation, `GET /models` catalog and prices, cost computation, next-tier model |
| Node models and attempts | `node.model/modelResolved/attempts/usage/costUsd`; models settable via `node.edit`/successor/merge/advisor; manual `node.escalate`/`node.retry {model|upgrade}`; auto upgrade (`routing.autoUpgrade`, bound by maxAttempts and `auto.maxCostUsd`) |
| Cost budget | `auto.maxCostUsd` + `auto.costUsed` + `paused/maxCost`; computed from `modelOptions` unit prices |
| `host/cluster.js` | Lightweight coordinator (HTTP+JSON, Bearer token, machine/instance registration, whole-GPU leases, FIFO queue, heartbeats, TTL reaper, GPU-second usage) + client manager (register/acquire/renew/release/releaseAllMine/status) |
| Runtime wiring | GPU nodes lease before running; queue with `resourceWait`; 2s pump; heartbeat renewal; `resource_lost` termination; idempotent release in `releaseNode`; restart cleanup with `releaseAllMine` + reconcile; auto `waiting/awaitingGpu` |
| API/UI contract | `GET /models`, `GET /cluster`; state adds model/attempts/cost/lease/resourceWait/auto.costUsed/cluster; agent tool adds models/cluster/escalate and other actions |
| client | V3 (in progress, task-8): model picker, attempts/cost, manual upgrade, cluster panel and waiting badge |

## Offline checks

`node scripts/selftest.mjs` → **19/19 passing** (10 routes, incl. `/cluster`); Host version `0.8.0-v3` hot-loaded.

## E2E evidence

- Node models: after starting with an explicit profile, the attempt records model/effort, and after cancel usage 47386 tokens / cost 0.005632;
  invalid provider → `model_unavailable`; timeout auto-upgrade attempt 2 uses the premium profile, cumulative cost 0.000716;
  manual `node.escalate` likewise opens a new attempt.
- Cluster: with 1 fake GPU, project A got the lease and project B queued; after cancelling A, the lease went to B within ~2s and B started automatically;
  after hot reload B failed(restart), lease released, usage recorded; a second machine registered over HTTP and could get a remote whole-GPU lease,
  which the reaper reclaimed after a short TTL; wrong token 401.
- Fixes: coordinator HTTP server closed on exit, reconcile cleans up lease/resourceWait, `newSessionId` import.

## Known limitations

- Machine affinity: leases only come from the local machine; cross-machine execution needs DSH running on the target machine too, or a later remote provider.
- No preemption/quotas/container isolation; whole-GPU exclusivity relies on Host convention and runtime env var hints.
- Simulated devices were used for local verification; a real cluster needs `devices:null` (nvidia-smi) or an explicit device list in `cluster.json`.

---

# V3 ops addendum verification (2026-10-24)

## Coordinator identity/board/multi-coordinator safeguards

- **Built-in dashboard**: on coordinator `port 8898`, `GET /` returns HTML (with clusterId/coordinatorId);
  after entering the token in the browser it polls `/v1/status` every 3s; `GET /v1/status` returns clusterId/coordinatorId/url/machines/pools/leases/queue/usage.
- **clusterId check**: a register request with the wrong clusterId returns **409 `cluster-mismatch`** (with expected/got fields).
- **State file lock**: when the same stateFile already has a live pid, a second coordinator start returns
  `coordinator-already-running (pid …, url …)`; a normal exit writes/deletes `*.lock`.
- **Machine claim**: after simulating a claim file with "another live process + a different coordinatorUrl", the new instance starts with `blocked=true`,
  `error=machine-claimed-by-other-coordinator`, and acquire is refused; `allowMultipleCoordinators:true` overrides.
- **CLI**: `node scripts/cluster-status.mjs --url … --token …` correctly prints cluster/machine/lease/queue/usage tables,
  `--json` prints the raw JSON; a wrong token/unreachable endpoint gives a diagnostic hint and a non-zero exit.
- **Dashboard/lock/claim are all read-only or protective logic** and don't affect the existing lease lifecycle or runtime behaviour.

## Status

Host version `0.8.1-v3` (`paused/cluster` off by default); offline self-tests 19/19; the cluster default config is disabled,
the sample is the repo's `cluster.example.json`, and the detailed operations manual is section 9 of `docs/06`.


## V4 addendum: pure-GUI cluster configuration (2026-10-24)

- New Host APIs: `GET /cluster/config` (returns config/status/activeLeases/warnings; the token is only returned as tokenSet/tokenMasked)
  and `commands {type:'cluster.config'}` (merge patch → validate → atomically write `cluster.json` → stop the old manager in process,
  create and start the new manager; no plugin reload needed).
- Measured (via the `metainfer_lab` tool, no command line):
  1. GET initially `enabled:false`;
  2. Submit `{enabled:true, role:'both', clusterId:'gui-cluster', machineId:'local-machine', token:'gui-token', devices:[fake]}` →
     returns `connected:true` immediately, coordinator listening on 8794; `curl /health`, the `GET /` board and `/v1/status` all OK;
     `cluster.json` written automatically (permissions 0600), machine-claim file created.
  3. Submit only `{heartbeatMs:5000}` (no token) → token kept, coordinator hot-restarted successfully (coordinatorId changed).
  4. Submit `{enabled:false}` → listener closed (/health down), claim file deleted, status back to local;
     after resetting to the default disabled config, the old cluster-state.json was deleted.
- Conclusion: coordinator/client configuration can be done entirely through the GUI; CLI/JSON are only an ops-automation fallback.

## V4 client: pure-GUI cluster configuration (2026-10-24)

- `client.js` 8,948 → **9,953 lines**: new shared `ClusterConfigModal`, entered from `⚙ Cluster settings` on the project list page
  (visible even when the cluster is off), the workspace `⋯` menu, and "Configure cluster" in the cluster dialog; the settings page keeps a read-only cluster status.
- The form covers `enabled/role/clusterId/machineId/userId/instanceId/coordinatorId/url/listen/token/heartbeatMs/
  leaseTtlMs/devices(auto|manual)/priority/dashboard/allowMultipleCoordinators/claimDir/stateFile`;
  the token is a password field, empty keeps the set value, explicit clearing supported; the status card shows connected/blocked/claimConflict/error/
  pools/machines/activeLeases/warnings; buttons: Save and apply, Disable cluster, Reload, Open board, Copy coordinator address.
- Saving calls `POST commands {type:'cluster.config'}`: Host validates → atomically writes `cluster.json` → **hot-restarts coordinator/client**,
  returning the new config/status; after applying, the project state refreshes, and the cluster chip/dialog take effect immediately; `cluster_busy` shows a localized hint and keeps the dialog open.
- Static audit: 746/746 zh/en keys, 606 literal `t()` keys, all 15 `--dsw-alias-*` variables, no JSX, only `require('react')`;
  the stub-React + fake-Host V4 harness all passes; `node --check client.js` passes.
- Conclusion: enabling/role/address/token/devices and other coordinator and client config can be done entirely through the GUI, with no command line, JSON editing or plugin reload;
  refresh the page to use the new UI.

## V5 addendum: scheduler and coordinator semantic corrections (2026-10-24)

- Host fixes: scheduler/advisor snapshots add the cluster section; default and custom scheduler prompts append two-layer authority;
  `resourcePools.gpu` acts as the project GPU quota in cluster mode (`project_gpu_quota`); `config.clusterPriority` (0–100)
  takes part in coordinator queueing; auto `capacityFor` uses coordinator free/quota in cluster mode.
- Recovery fix: planned nodes with a leftover lease have the lease pump renew first, then start with the lease; on failure release and clean up.
- Semantic boundary: in cluster mode follow-ups on GPU nodes are rejected (avoiding running without a lease), and retry/escalate become new attempts
  (new session + re-acquire the lease).
- E2E (fake GPU / cluster enabled / gpuQuota=1):
  - retry on a failed GPU node → attempt 2 + lease → running;
  - with the GPU taken, retry on another node → `project_gpu_quota` (held 1/1);
  - Step scheduler run `run-7e0ad40b`'s `inputSnapshot.cluster` contains pools/free/quota/leases/authority;
    the LLM analysis states explicitly "No GPU is claimed here; n-0004 will still have to acquire a whole-GPU lease...",
    starting only 1 node (respecting the quota), after which the coordinator grants the lease;
  - snapshot unit tests (node import) verify the cluster section fields and prompt copy.
- UI (V5 client): the scheduler prompt label/description changed to "In-project experiment scheduling prompt (does not allocate GPUs)"; new
  "Cluster scheduling priority (0–100)" setting (project.update config.clusterPriority, Host validates 0–100); cluster status/config
  dialogs add the coordinator authority hint; waiting nodes add "Waiting for the cluster coordinator to grant whole GPUs; the project scheduler cannot reserve GPUs".
- `node --check client.js` passes; client 9,989 lines; locale 752/752; Host self-tests 19/19.

## Capability boundary clarification (2026-10-24)

- Clarified the boundary of "multi-machine multi-node" support and wrote it into docs/06 section 11 and the README: leases are currently machine-affine,
  the coordinator only does GPU admission/queueing/usage and no cross-machine placement; one experiment node cannot execute across machines;
  a single DAG also cannot be shared across DSH instances.
- Supported: concurrent nodes on one machine, multiple local GPUs per node (needs.gpu:N), independent projects on multiple machines sharing a coordinator,
  merge aggregation within a project; not supported: MPI/torch.distributed multi-node jobs, remote executors, shared project storage,
  K8s/Slurm providers.
- Alternatives and future implementation paths (Remote Runner / shared FS + out-of-process subagent / Slurm-K8s / shared DB)
  are recorded in the design doc, to avoid misreading "multiple machines sharing GPU usage rights" as "multiple machines cooperatively executing one task".


## V6 addendum: remote GPU fleet (SSH + containers + NFS) and multi-machine whole-GPU leases (2026-10-24)

### Deliverables

- The cluster config adds `fleet` (machine list: SSH/container/devices/pathMap; placementMode local|fleet|auto; masterPort;
  global pathMap); the control machine's DSH discovers remote GPUs via SSH (or explicit devices) and registers them with the coordinator, with no DSH needed on GPU machines.
- Coordinator acquire supports fleet requests: `{amount, machines, placement:'fleet'}`, doing a balanced **whole-GPU, cross-machine,
  all-or-nothing** allocation (base/rem) over online machines, with the whole request queueing if insufficient; leases add `machines:[{machineId,deviceIds}]`;
  release/renew/usage cover the whole group.
- runtime: `needs.machines>1` or placementMode=fleet → first acquire a multi-machine lease (project GPU quota check),
  write worktree `.dshex-run/{manifest.json, runner.mjs, remote.sh, launch.sh, README.md}`;
  the manifest has each machine's rank, CUDA_VISIBLE_DEVICES, remote worktree, master address, container info;
  `.dshex-run/` is written to git info/exclude and never enters a commit; the worker prompt appends remote execution notes and examples.
- Node/state: `node.lease.machines`, `lease.placement`, `node.remote`; needs support machines;
  cluster status adds fleet machines/devices/errors.
- GUI (V6 client done, client.js 10,855 lines): Fleet machine editor (SSH/container/devices/pathMap/placementMode),
  cluster status fleet table, node machines needs editing, remote fleet badge and lease/wrapper panel; locale 819/819.

### Verification

- New `scripts/cluster-fleet-selftest.mjs` (offline, no DSH): **6/6 passing**
  - 4-GPU/2-machine fleet lease `amount=4,machines=2` → 2+2 GPUs across two machines;
  - `amount=2,machines=2` with insufficient capacity queues as a whole;
  - after release, the queued request automatically gets a 2-machine ×1-GPU lease;
  - GPU-second usage, renew, free=4 after releasing everything.
- Real DSH E2E (fake remote machines, control machine without GPUs; clusterId=fleet-test):
  - the control machine registered 2 fleet machines (each 2×fake A100, explicit devices, no real SSH needed);
  - project node `needs:{gpu:2,machines:2}`, quota gpu=2 → start got `lease-b70bcbbd`,
    `lease.machines=[gpu-node-1:1 GPU, gpu-node-2:1 GPU]`, `node.remote.mode=fleet`;
  - the worktree generated `.dshex-run/manifest.json` (rank0/rank1, CUDA_VISIBLE_DEVICES=0, master, NFS paths) and
    `remote.sh`/`launch.sh`; the worker read the manifest, wrote notes/fleet_check.md and completed;
  - after the node completed the lease was released (coordinator leases=[], free=4), with usage recording ~49 GPU-seconds;
  - `.dshex-run` didn't enter the commit (`git ls-tree` has no such directory), and `.git/info/exclude` was written automatically.
- Wrapper static/stub tests: `remote.sh` generates an ssh + `docker exec -e CUDA_VISIBLE_DEVICES... -w <path> <container>`
  command (verified locally with `/bin/echo` standing in for ssh to check arguments); runner.mjs passes `node --check`.
- Real SSH/container execution not verified locally (no SSH server/docker fleet here); prerequisites listed in the deployment doc.

### Known limitations

- The worker agent still runs on the control machine; only GPU commands execute remotely via SSH/containers.
- Depends on preconfigured SSH keys, containers and NFS; pathMap must be correct.
- Lease expiry/release doesn't automatically kill processes started remotely via SSH; experiment scripts must clean up themselves (a supervisor can be added later).
- The project DAG is still single-DSH local storage; no cross-DSH project federation, K8s/Slurm orchestration, or remote execution without SSH.

## V7 addendum: natural-language GPU node placement requests (2026-10-24)

### Deliverables

- `fleet.machines[].labels` (GUI key-value pairs, lowercased by the Host); coordinator registration/status/lease.machines all carry labels.
- Project `placementPolicy`: `{text, spec, compiledAt, explanation, warnings, compiler, summary}`;
  the `project.compile_placement` command (rule-based compiler `host/placement.js`).
- Compiler semantics: must/only/sole→require; prefer/if possible→prefer; don't/exclude→exclude; same rack (hard/soft)→colocate/preferColocate;
  matches machine labels, GPU models and machineIds that actually exist in the fleet; unknown phrases→warnings.
- Coordinator acquire supports `constraints`; fleet allocation filters by require, sorts by prefer, groups by colocate/preferColocate;
  when unsatisfiable the whole request queues and returns a specific reason.
- scheduler/advisor snapshots include `fleetMachines` (labels/models/free GPUs) and `placementPolicy`; the prompt explains that machine choice is done by the coordinator.
- GUI (V7 client done, client.js 11,394 lines): natural-language policy edit/parse preview/save/clear in project settings; Fleet labels key-value editor;
  labels shown in the fleet table and lease panel; locale 869/869.

### Verification

- New `scripts/placement-selftest.mjs` (offline): **9/9 passing**
  - Compiler: hard A100 + hard same rack, soft H100/NVLink/soft same rack, exclude H100, warnings for unavailable hard constraints;
  - Coordinator: a hard GPU model picks only A100 machines; soft preference prefers H100; label rack-a filters; unsatisfiable requirement → queued
    `no-matching-machines`; free=8 after releasing everything; spec summary available.
- Real DSH E2E (fleet: a100-1/a100-2 each 2×A100 rack-a nvlink; h100-1/h100-2 each 2×H100 rack-b):
  - project settings natural language "must use A100; same rack if possible" → compile returns require gpu=a100/gpuModels a100 +
    preferColocate rack, with empty warnings;
  - after saving, a node with `needs:{gpu:4,machines:2}` started and the coordinator granted
    `lease.machines=[a100-1 (2 GPUs), a100-2 (2 GPUs)]`, all labelled rack-a/a100/nvlink; no H100 was chosen;
  - `.dshex-run/manifest.json` contains machine labels; the worker read it and wrote a report confirming "A100 + same rack + 4 GPUs on 2 machines";
  - the node released the lease on completion (usage recorded), and `.dshex-run` didn't enter the commit.
- No real SSH/container fleet locally; the fleet execution path was verified with explicit devices + manifest/wrapper, and real remote commands need verification in the deployment environment.

### Boundaries

- The rule vocabulary is limited to the fleet's actual labels/models; project-level policy (no per-node override); unsatisfied hard constraints only queue, never degrade;
  local placement doesn't go through the coordinator; complex semantics could later add LLM compilation + manual editing of structured rules.

## V8 addendum: session history reuses DSH's native Conversation / Trajectory (2026-10-24)

### Deliverables

- The Client injects `sessions` + `uiWorkspace`; new `openNativeSession`:
  - resolves `node.sessionId` (falling back to `attempts[].sessionId`);
  - writes `view` in `localStorage['dsh.conversation.<sessionId>']` (`trajectory`/`chat`, keeping other keys);
  - calls `ctx.sessions.subagentAddress?.(id) ?? id` + `ctx.uiWorkspace.openSession(target)`;
- double-click on a node card / "View conversation" on a sealed leaf opens the native trajectory directly; the inspector adds a "Sessions and trajectories (DSH native)" section
  (trajectory/conversation buttons, Session id, separate opening of each attempt, developer-tools hint);
- removed the client's own transcript rendering: `useTranscript`, `TranscriptRow`, `TranscriptDrawer`, `fetchTranscript`,
  `ROUTES.transcript`, drawer state/polling/styles all removed; the Host `/transcript` endpoint is kept for the agent tool;
- new "Continue conversation" dialog: reuses the needs/free hints, sends via `node.message`, keeps the completed leaf & unsealed /
  running merge conditions, and renders no transcript in the dialog;
- locale zh/en key sets consistent (896/896), new `ws.native.*`; no home-drawn trajectory.
- Versions: host `0.8.5-v3`, package `0.7.0`, client 11,293 lines.

### Verification

- stub-React + fake Client ctx harness (run by a teammate): all pass
  - opening the trajectory writes `view:'trajectory'` and calls `openSession('sub:session-1')`, keeping other localStorage keys;
  - the conversation button writes `view:'chat'`; the attempt 2 button opens `sub:session-att-2`; card double-click goes through the same opener;
  - nodes without a Session show the localized error "This node has no session to open yet";
  - the continue-conversation dialog sends `node.message {text}` and shows "Message sent"; running merges send too;
  - asserts `rl-transcript-row` no longer exists; no console.error.
- Static audit: `node --check client.js` passes; no `useTranscript`/`TranscriptDrawer`/`TranscriptRow`/
  `fetchTranscript`/`ROUTES.transcript`; injection list/registration/ErrorBoundary kept; theme tokens only, no JSX/ESM.
- Browser visual verification not done (no browser automation); the user needs to refresh the page and confirm the native trajectory tab via node double-click/inspector buttons.

### Not done

- Read-only restriction on the native session input box not implemented; the Lab dialog is still recommended for continuing conversations.
- Opening the native view leaves the Lab main panel; returning relies on the Lab icon on the left (DSH native navigation behaviour).
- The Trajectory tab depends on DSH's developer-tools setting; the Lab only hints and doesn't change global settings.

## V9 addendum: Windows compatibility check and fixes (2026-10-25)

The dev/verification machine is Linux and can't run real Windows GPU/SSH/container E2E; the following are code-level fixes + platform simulation verification.

### Fixes

- **`host/runtime.js` process reaping**: restricted the `/proc` scan to Linux; added platform facts
  `reaper/reaperSupported/reaperNote` written into `termination` and events (unsupported on Windows, relying on DSH session jobs
  / job objects; best-effort on macOS). Windows uses a `process.kill(pid)` branch; the GPU verification command on Windows uses
  `nvidia-smi.exe`.
- **`host/cluster.js`**: local GPU detection uses `nvidia-smi.exe` on Windows.
- **`host/git-engine.js`**: worktree paths from Git output (forward slashes) and Node paths (backslashes) are normalized to one separator before comparing;
  case-insensitive on Windows; fixes `removeWorktree` failing to match.
- **`host/remote-run.js`**: generates a cross-platform bundle: besides `.sh`, adds `remote.ps1`/`launch.ps1`/`remote.cmd`/`launch.cmd`
  and a cross-platform `runner.mjs`; the manifest adds `hostPlatform`/`nodePath`; the prompt outputs commands per platform (PowerShell single quotes keep
  `$DSHEX_*` for the remote bash to expand); pathMap normalizes separators/case; unmapped Windows `C:\\...` remote paths explicitly report
  `fleet_path_map_required`.
- **self-tests**: `scripts/selftest.mjs` switched to `MIRL_DEMO_REPO`/a sibling demo repo, and `os.tmpdir()` instead of `/tmp`;
  the stateFile of the fleet/placement selftests also uses `os.tmpdir()`.
- **GUI**: the Fleet path mapping hint adds a Windows path example; presets already have the `tool-pwsh`/`tool-bash` platform switch, no change needed.

### Verification

- Full Linux run: `node --check` passes on all Host/Client/scripts; `node scripts/selftest.mjs` **19/19**;
  `scripts/cluster-fleet-selftest.mjs` 6/6; `scripts/placement-selftest.mjs` 9/9.
- Platform simulation (a child node process sets `process.platform='win32'` and then calls `prepareRemoteRun`):
  - the prompt outputs `node .dshex-run/runner.mjs remote/launch` and the PowerShell wrapper;
  - generates `remote.ps1` (`$PSScriptRoot` + absolute node path), `remote.cmd`;
  - `C:/work/wt` without a configured pathMap is rejected with `fleet_path_map_required`; the mapping `C:\\work → /nfs` gives `/nfs/wt`;
  - `runner.mjs` in the bundle passes `node --check`.
- **Unverified**: DSH Host, the PowerShell tool, task reaping, SSH/container execution on real Windows. Recommended to run on the target Windows machine
  `node --check host/*.js client.js`, `node scripts/selftest.mjs` and a local demo project before going live.

### Versions

Host `0.8.6-v3`, package `0.8.0`, client 11,293 lines.

## V10 addendum: UI return to project / visible default prompts / dropdown config (2026-10-26)

### Requirements

1. Returning from a node agent's native conversation/trajectory must go back to the same project, not the task list.
2. Every text box with a default in project settings shows the default, not an empty "override" box.
3. All enumerable config items use dropdowns, with no manual entry of provider/model etc.

### Deliverables

- Client module-level `labNavigation` remembers projectId/nodeId + the native return target; registers a `shell.overlay`
  floating "← Back to Lab project" button; clicking calls `ctx.layout.selectPanel(PANEL_ID)`; after the Lab main panel remounts it restores the same
  project/node (also restored when clicking the sidebar icon manually). Adds the `layout` injection.
- Host `host/prompts.js` becomes the single source of default prompts; `/models` returns
  `promptDefaults {workerPrefix,advisor,scheduler}` and `promptPlaceholders`;
  `runtime.workerPrompt` now really uses `project.config.prompts.workerPrefix` (prepending
  `# Project-specific worker instructions`).
- The prompt override textareas in project settings show the effective default; Using default/Overridden chips; per-item "Restore default";
  on save, text equal to the default is treated as not overridden and not written to config; workerPrefix shows an explanation when the default is empty; placeholders are shown.
- provider+model in ModelPicker/Settings role models/reviewers/modelOptions all switched to catalog dropdowns;
  node needs keys switched to project resourcePools keys + a machines dropdown (values kept); free text kept for lens/id/tags/
  prices/repo/path/prompt.

### Verification

- `node --check client.js` passes; Host files pass; selftest 19/19.
- Client stub-React/fake ctx harness (run by a teammate): native return target → overlay appears → click
  selectPanel('metainfer-research-lab') → remount restores V10 Demo + n-0001; settings show default advisor/scheduler
  text and placeholders, edit → Overridden, Restore default, save sends only actual overrides; ModelPicker/roles/reviewer/modelOptions
  provider/model are selects; needs offer gpu/machines dropdowns; no console.error.
- Static audit: no free-text provider/model inputs; cancelled-node retry and V6–V8 features kept.
- Browser visual verification still pending the user refreshing the page.

### Versions

Host `0.8.7-v3`, package `0.9.0`, client 11,603 lines; locale 914/914.

### Notes

- To safely hot-load the Host's default-prompt interface, auto mode of the split test project was paused first (all nodes were completed, no
  running nodes); after reload, auto mode can be `Continue`d as needed.

## V11 addendum: live visibility of the background expert panel + project Copilot sidebar (2026-10-26)

### Deliverables

- **Live expert visibility**: runs polling moved up to the Workspace (2s, paused/backed off when the page is hidden); the top-bar "Expert panel" chip shows
  the running count and advisor/reviewer/scheduler/GC mix, and "Expert panel · idle" when idle; click to open Runs.
  RunsPanel no longer polls separately; rows/details show live status, role/lens, duration, model, and support
  "Open trajectory/conversation in DSH" (run.sessionId → native Conversation). Details of a running run refresh silently every 2s.
- **Expert run lifecycle fixes**:
  - `auto.stop` now calls `orchestrator.cancelProjectRuns(projectId)`, cancelling advisor/scheduler activations
    and marking runs still running as failed/cancelled, so the UI no longer shows "running" forever after stopping auto mode.
  - Startup reconcile adds `reconcileRunningRuns`: after a plugin reload/Host restart, leftover running expert runs are marked
    failed/restart and no longer shown as active.
- **Project Copilot sidebar**:
  - Host adds `GET /chat`, command `project.chat`, agent tool `chat` / `clear_chat`;
  - new `lab-chat` preset (project Copilot, read-only leaning, can use `metainfer_lab` + read-only fs);
  - Copilot receives a full project snapshot each turn (DAG/node reports/runs/cycles/events/resources/auto/cluster),
    and can read live state through the `metainfer_lab` tool; history is persisted in `project.chatLog`; serialized per project (409 chat_busy),
    150s timeout per turn; the Host records user/error rows on preflight/failure.
  - Client: collapsible Copilot panel on the right of the Workspace (column on wide screens/overlay on narrow), top-bar toggle, close, Esc,
    localStorage remembers expansion; messages user/assistant/error, timestamps, "Thinking…" pending, auto-scroll to bottom (not forced when the user scrolls up),
    Cmd/Ctrl+Enter, inline errors; GET /chat on open, sending project.chat shows user+pending optimistically and replaces on return.
- **Storage domain recovery**: on reload `openStore` prefers reusing `storageDomain.get(DOMAIN_NAME)`, fixing a domain leak after a failed
  activation that prevented the plugin from reloading (no Host restart needed).
- Versions: Host `0.8.8-v3`, package `0.10.0`, client 12,037 lines.

### Verification

- Client stub-React/fake Host harness: expert chip role counts, no duplicate Runs polling, running rows natively open the
  run session, run detail polling, Copilot GET/send/optimistic messages/pending/replace/collapse and reopen history/chat_busy, Esc,
  no console.error.
- Host offline selftest 19/19 (route count updated to 12); live DSH verification:
  - Copilot really ran one turn, reading the whole project snapshot and producing a Chinese analysis covering nodes, runs, failure points and next-step suggestions;
  - an old stale advisor run was marked failed/restart by `reconcileRunningRuns` after reload;
  - `/chat` history persisted, guest messages visible.
- Browser visual verification pending the user refreshing the page; old Client pages need a refresh to load the 12,037-line version.

### Notes

- By default Copilot creates a new lab-chat child session per turn (not a persistent session), and conversation history is carried by the Host's project.chatLog;
  each turn carries the full project snapshot, so it can analyze global state even when tools are unavailable.
- To clean up debug messages, `clear_chat` was added (agent tool / `project.chat_clear` command); no clear button is exposed in the UI yet.

## V12 addendum: embedding the native Copilot Conversation (large drawer, experimental) (2026-10-26)

### Deliverables

- Host persistent Copilot session:
  - `project.copilotSessionId` persisted; `project.copilot` / GET `/copilot` creates or resumes a root `lab-chat` agent;
  - this agent has a scoped **read-only** `lab_project_context` tool (snapshot/state/runs/run/events/cluster/node);
  - the native composer interacts directly with the same persistent DSH session; active handles are disposed on plugin unload;
  - the earlier one-shot `/chat` interface is kept as a Host-side fallback, but the UI no longer uses it.
- Client:
  - the main slot registration declares a `metainfer-lab.copilot.scope` (single/session) child seat, getting
    `SessionProvider` / `renderFactorySlot` from the framework;
  - new `retainCopilotSession(sessionId)` (`ctx.sessions.retain(subagentAddress ?? id)`), released on close/retry;
  - the Copilot UI becomes a **fixed large drawer** (inset 16px, about 96vw/96vh): on open `project.copilot` → retain →
    `await reference.ready` → `SessionProvider session={reference}` →
    `renderFactorySlot('conversation.content', {})`, and the full native Chat/Trajectory/live thinking/composer appear;
  - close button/Esc/backdrop close; reopening reuses the same persistent session, keeping history;
  - `CopilotEmbedBoundary` + multiple fallbacks: when the seat is missing/retain fails/ready is rejected/rendering errors, it shows
    "Open in DSH native window / Open trajectory / Retry"; the drawer header also always keeps a native-open button, so there's a way out if embedding fails;
  - removed the old custom Copilot message list/composer; V10/V11 features kept.
- Versions: Host `0.8.9-v3`, package `0.11.0`, client 12,099 lines.

### Verification

- Host: the `copilot` action created `session-662663ff-...`; after a Host reload, calling again returned `reused:true`, and persistent
  session resume works; selftest 19/19 (routes 13/13); `node --check` all pass.
- Client: `node --check` passes; the stub harness verifies the main slot session child, retain, SessionProvider/renderFactorySlot,
  project.copilot, waiting for ready, release on close, reuse on reopen, fallback native open, no console.error.
- **No real-browser verification done**: the current GUI requires authentication, so logging in and clicking the drawer couldn't be done headless locally; whether embedding 100%
  renders the native Conversation depends on whether the framework's SessionProvider/Factory seat accepts external factory calls.
  A local ErrorBoundary and header/fallback double safeguard are in place; if the embed is blank, clicking "Open in DSH" in the header takes the verified
  original path. The user needs to refresh the page and test, and decide based on the result whether to keep it or fall back to "native main window + lightweight entry".

### Risks

- Relies on internal Slot composition (SessionProvider + renderFactorySlot), which may change with DSH upgrades; a fallback exists.
- The native composer writes directly to the Copilot session, bypassing Host chat validation; Copilot's read-only guarantee relies on preset/tool boundaries and the prompt,
  and still needs real-machine confirmation that no mutation tools are exposed.
- The persistent Copilot session's context grows; it relies on compaction/budget policies.
  (**compaction part added**: see the next section "V12 patch: Copilot session lacked compaction".)

### V12 patch: Copilot session lacked compaction

**Symptom**: the Copilot session had no compaction at all: 0 `compaction/*` events, history only grew, and it eventually
hit the context limit on the provider side.

**Root cause**: `dsh-web-app/cordis.patch.yml` sets the host-plane `compaction-basic`, `command-compact` and
`tool-result-pruner` rows all to `disabled: true`, delegating compaction ownership to the agent preset plane;
and the `plugins` of `lab-chat` had no compaction group, so the session had neither `agent/pre-step` pressure compaction
nor `CONTEXT_WINDOW_EXCEEDED` overflow recovery.

**Fix**: give `lab-chat` a compaction group isomorphic to the official `dsh-web-app/presets/standard.patch.yml`
(`compaction-basic` + `command-compact` + `tool-result-pruner`, `isolate: { compaction: true,
toolResultPruner: true }`). `isolate` cannot be omitted: the preset registry's `leakedServices` audit rejects rows that register
services into the root realm.

**How it takes effect**: presets mount when DSH starts, so after changing `presets.patch.yml`, `dsh web` must be restarted.

### V12 fix: Copilot resume lacked provider/model

Symptom: `session-662663ff-... has no provider/model: set AgentOptions.provider and AgentOptions.model ...`.

Cause: a DSH root agent's `agentOptions` are **resume-time inputs** and are not restored automatically from the persistent session; after a Host reload
`ctx.agents.resume({resumeSessionId})` didn't pass the model again, so the native composer's first prompt failed.

Fix: `ensureCopilotSession` recomputes
`resolveModelSelection(ctx, project, null, 'controller')` before resume and passes
`agentOptions: model`; create and resume use the same model resolution. The plugin has been hot-reloaded again; reopening Copilot
(which calls `project.copilot`) restores the same session.

### V12 responsive sizing audit and fixes

Audit scope: component CSS, inline styles and DAG layout constants in `client.js`.

Fixed:
- Workspace three columns: `240px / 320px` → `clamp(180px,18vw,240px) / clamp(260px,26vw,340px)`; narrower below 1180px,
  the left NodeRail hidden below 980px keeping canvas+inspector, and a stacked layout below 760px (canvas on top, inspector below).
- Modal/overlay: padding uses `clamp(10px,3vw,24px)`; on small screens the modal is 100% wide, height capped by `dvh`, body scrolls.
- Drawer: minimum width `min(340px,100%)`, 100% wide below 640px.
- Large Copilot drawer: keeps `96vw/vh` but uses min/calc to prevent overflow, together with `dvh`; small-screen padding 8, header can wrap.
- Topbar title changed to `clamp(120px,30vw,300px)`; controls can wrap; activity log height `clamp(96px,18vh,200px)`.
- Fixed columns of settings role models, reviewers, modelOptions, cluster devices, etc. collapse to 2/1 columns at the 640/420px breakpoints;
  config grids are single-column on narrow screens.
- The back-to-Lab button moved to the top (frame-top-clearance + 48px); the Copilot drawer header always keeps the native-open button.
- DAG node coordinates `NODE_W/NODE_H/GAP/PAD` stay a **logical canvas coordinate system** (not screen pixels), and the canvas already has fit/zoom
  adapting to the viewport; the logical node layout doesn't change with window size, avoiding zoom/edge coordinate misalignment.

Unverified: since the current GUI requires authentication, no real multi-viewport screenshots were taken; the above is a CSS/code-level audit and needs the user to refresh and confirm at different window widths.

## V12 addendum: multi-page animated onboarding guide (for researchers)

### Deliverables

- The project list page header adds a "? Onboarding guide" button; clicking opens a near-full-screen overlay that takes no project list space.
- `GuideModal`: 10 swipeable cards, supporting:
  - left/right buttons / dot jumps / keyboard ← → / Esc to close;
  - touch swipe left/right and mouse drag (40px threshold);
  - animations use CSS keyframes + SVG SMIL moving particles; to keep the guide readable, this version doesn't disable all animation;
  - the final page's "Get started" closes the guide and opens the new-project popover.
- The 10 pages, in dependency order:
  1. Node = an executable experiment task;
  2. Git repo binding + independent worktree/commit per node;
  3. The DAG is the experiment lineage and how it grows;
  4. Async node execution, timeboxes, reports;
  5. Scheduler, resource pools, concurrency and queue;
  6. Whole-GPU leases and Fleet for multi-project/multi-machine clusters;
  7. Global architecture diagram for technical readers: UI/Host/Agents/Git/LLM/Coordinator/Fleet/NFS;
  8. Interactive simulated Lab workbench: initial node, manual start, interaction log, auto mode, DAG growth;
  9. advisor/reviewer review, auto/confirm, human decision rights;
  10. Mental model: goal → grow → execute → review → merge, plus Copilot.
- The architecture page embeds an 8-step walkthrough on the right (previous/next/replay/dot jumps): steps highlight the corresponding nodes and paths, and the step panel gives a professional description;
- Each page has text on the left (eyebrow/title/lead/3–4 bullets) and an SVG illustration on the right; the SVGs use theme tokens and
  CSS keyframes (rise/dash/pulse/progress/spin), with no external images or JS animation libraries.
- Copy avoids piling up computing jargon: node = experiment task, DAG = experiment lineage, Git worktree = independent lab bench,
  scheduler = decides order, queue = waiting for scarce resources, coordinator = whole-GPU lease.

### Verification

- `node --check client.js` passes; zh/en dictionary key counts match (new guide keys in both).
- The local GUI requires authentication, so no real-browser swiping/animation screenshots were done; can be verified manually after refreshing the page.

### Global architecture page (technical readers)

New page 7 `guide.arch.*`, a 760×440 SVG drawing:
- DSH Web UI → HTTP API → Host Plugin (Lab Service, ProjectStore, GitEngine, Runtime/Orchestrator, Auto/GC);
- below the Host, DSH Subagents (worker/advisor/scheduler) and LLM Providers;
- to the right of the Host, Coordinator → GPU Fleet (SSH/containers/NFS) and Shared NFS;
- resource representations: Git worktrees, whole-GPU lease.
Animations include flowing dashed lines, architecture package pulses, service breathing, Fleet/LLM floating; the copy explains "the Host is the sole authoritative state source, agent sessions are provided by DSH, the coordinator grants whole-GPU leases".

### Full architecture diagram + step-by-step flow demo

Page 7 is not a static illustration: on the right is a full 960×560 architecture diagram, with an 8-step flow panel embedded at the bottom:

1. The user creates a root prompt → HTTP → Lab Service → ProjectStore/DAG + root worktree;
2. Runtime creates the worker subagent;
3. Node completes: report + commit;
4. The Advisor/Reviewer expert panel reads the report and creates a child node + parent edge;
5. The Scheduler picks DAG-ready nodes from the ready queue;
6. The Coordinator requests whole GPUs via the lease queue/quota and allocates the GPU Fleet/NFS;
7. The worker executes in the child worktree, GitEngine records branch/commit, the DAG grows;
8. The auto loop continues, merge joins successful branches, and humans decide merge/push.

Each step highlights nodes/edges via `ArchitectureWalkthrough`'s local state and renders SMIL moving particles along the current path; the full diagram is always shown for global reference.

### Interactive simulated workbench (page 8)

`WorkspaceDemo` replicates a Lab workbench shell inside the guide card (topbar, node column, DAG canvas, inspector, interaction log, simulated native trajectory), without calling any LLM/API:

- 8 embedded steps: create root node → manual start → complete/report → expert panel proposes children → human approval → view interaction log → switch to auto mode → DAG growth result;
- nodes use percentage coordinates and transition animations; root/child nodes appear step by step, with status switching among planned/running/completed;
- the top "Start", "Auto/Manual", "View trajectory" and the bottom previous/next/replay are interactive;
- the trajectory panel shows simulated prompt, tool call, commit and report content;
- all data is simulated and real projects are not modified.

## V13 addendum: seven project workbench tabs, a top-level Experts tab, and settings/sessions/audit

### Deliverables

- Project tabs: `DAG / Observability / Experts / Dashboard / Settings / Session records / Audit·disputes`;
  deep link `?project=<id>&tab=<tab>&node=<id>`, refresh and browser back/forward keep the tab and node.
- Tabs are lazily mounted (`mountedTabs`), not `display:none`; switching tabs doesn't re-request `/state`;
  the DAG first screen still uses `MAX_RENDERED_NODES` windowing and the 5 MiB budget.
- `role="tablist" / "tab" / "tabpanel"`, ←/→/Home/End switch tabs, focus visible.
- Experts promoted to a top-level tab: roster (`catalog/active/draining/retired`), provider/model/lens,
  proposals/completed, budget usage, recent decisions, hire/drain/fire/temporary invite TTL, project-level override editing
  (diff + validation + save), read-only `mayExecute`, `expert/updated` history and rollback, a "next step" hint on the blank page.
- Settings moved from a modal to a page: project config, auto/budget, models, placement, and migration phase 2/3 switches;
  the modal only keeps shortcut entries. Advancing a phase requires ticking parity explicitly, with the command `migration.advance`.
- Session records: Copilot sessions, node `attempts`, cycle/expert runs; filterable by node; open native chat/trajectory.
- Audit·disputes: the hypothesis ledger projected from `ledger/open|confirm|rule_out`, the high-review decision chain (`resolvedBy` / `rationale`),
  nodes awaiting a ruling, the dispute table; each row can jump back to the node.
- Observability adds failure clusters: aggregated by `errorCode` / `causeId`, plus the failure timeline and stall attribution.

### Verification commands

```bash
cd dsh-metainfer-research-lab
npm run locale:sync
node --check client.js
node --check scripts/project-pages-selftest.mjs
node scripts/locale-selftest.mjs
node scripts/client-constants-selftest.mjs
node scripts/workspace-tabs-selftest.mjs
node scripts/project-pages-selftest.mjs
node scripts/expert-editor-selftest.mjs
node scripts/expert-overrides-selftest.mjs
node scripts/ui-selftest.mjs
npm test
```

`npm test` currently has **1178** `ok`, 0 FAIL, exit code 0; including newly added smoke tests for tabs, expert editing, override history, the phase 3 page and failure clustering.
The current changes take effect after a browser refresh (the client doesn't go through the dev watcher).

## V14: startup deep-link restore and removal of old entry points

### Deep-link semantics fix

- At boot the plugin's `apply` reads `?project` and automatically calls `layout.selectPanel('metainfer-research-lab')`;
  the main slot page reads it once more on mount, covering the timing of "the standalone panel mounts later".
- When URL parameters are missing, fall back to `localStorage['metainfer:last-route']`; when URL parameters exist, the URL wins.
- Any tab/node change writes back last-route; it's cleared when the user clicks "Back to project list", to avoid jumping back automatically next time.
- The query is lost on DSH's login 303 in core (`authorizeIndex` of `dsh-client-connection`);
  this round didn't modify the globally installed core, and the plugin uses last-route as a fallback. On a first visit with no last-route,
  DSH core or the entry link still needs to preserve `project/tab/node`.

Verification:

```bash
node scripts/deep-link-boot-selftest.mjs
node scripts/workspace-tabs-selftest.mjs
```

### Old entry point removal

- The top bar keeps only 7 actions: Manual/Auto, AutoStatusChip, ExpertChip, project chat, project menu, replay, Step.
- Removed the `📊`, `◫ Dashboard`, `Run records`, `⚙`, `Trajectories and skills` top-bar buttons; Dashboard exists only embedded as a tab,
  settings only as a page; the expert library only on the Experts tab.
- The cluster status entry moved into the project menu; the trajectory button moved to the session/run rows of "Session records".
- Deleted the dead components `ExpertLibraryPanel` and `SettingsQuickLinksModal` along with their dedicated i18n/CSS.

Verification:

```bash
node scripts/topbar-actions-selftest.mjs
node scripts/project-pages-selftest.mjs
node scripts/client-smoke.mjs
node scripts/locale-selftest.mjs
npm test
```

### Top bar tightening (measured at 1680 / 1280)

Playwright against `http://10.16.1.89:3080`, known project `schema-lite incremental rehearsal v2`:

| Viewport | `.rl-topbar` | `[role="tablist"]` | `.rl-canvas` top | Horizontal overflow | 7 tabs |
|---|---:|---:|---:|---|---|
| 1680×1050 | 42px | 30px | 72px | none | all visible |
| 1280×800 | 42px | 30px | 72px | none | all visible |

No top-bar controls truncated: `scrollWidth === clientWidth` (1400/1400 and 1000/1000 at the two sizes), all 7 `topbar-action-*` visible; the old 93px wrapping top bar + 38px tab row are gone. Regression guard: `node scripts/chrome-compact-selftest.mjs`.
