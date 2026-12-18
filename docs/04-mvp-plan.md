# 04 · MVP scope, milestones and acceptance

> Conclusion first: **the MVP is a complete loop of "single user + single local Git repo + single-parent DAG"**: create projects, run nodes, let the expert panel grow the DAG, let the scheduler allocate resources,
> advance with manual Step / auto mode, double-click to see each agent's conversation, and find the matching commit in Git for any step.
> Multi-parent merges, real GPU isolation, cost-level token budgets etc. are left to v2.

---

## 1. MVP scope

### 1.1 In scope

| Module | Contents |
|---|---|
| Project | Bind a local Git repo (must pass validation); research goal brief; resource pools; concurrency/node limits; **default execution time limit (default 10min) + per-node limit (4h)**; model config for the three roles; prompt overrides; auto-mode budget |
| DAG | Node creation (root / expert panel / user manual), **single-parent** multi-child forking, parent-child relations, sealing (derived + tag), cancel, state machine; nodes have both `proposed` (pending) and `planned` (approved) states |
| Node | Prompt editable before execution; resource needs; completion criteria; **per-node execution time limit (default 10min, changeable at creation)**; report (structured); failure and retry |
| Git | Independent worktree + `dshex/...` branch per node; auto commit on completion; tag on sealing; base/head commit and diffstat; worktree cleanup entry (can live in settings for v1.0) |
| worker | One subagent session per node; single task, stops when done; structured report; unsealed leaves can continue the conversation; auto commit on completion |
| advisor | One one-shot activation per cycle; scans leaves + 2 ancestor levels; output schema + Host validation; **two integration modes**: `auto` (create planned directly and seal the parent) or `confirm` (create proposed and wait for human approval; does not block other nodes) |
| scheduler | One one-shot activation per cycle; decides what to start within resource pools + `maxRunningNodes`; picks only from **planned (approved)**; Host hard checks |
| Human confirmation | With `advisor.acceptMode='confirm'`, new proposals go into a "pending" queue; approve → planned + seal the parent; reject → delete the proposal (parent unaffected); **pending nodes do not block execution of any established node** |
| Orchestration | Manual Step (advisor pass + scheduler pass); auto mode (event triggers + timer fallback + cooldown + budget + idle/error circuit breakers + pause reasons + continue/stop); auto mode only waits for confirmation and does not block other branches |
| Persistence | Full state in storageDomain + event log; auto mode paused after restart; running nodes reconciled |
| UI | Sidebar icon + full-screen panel; DAG canvas (pan/zoom/select/path highlight); node inspector; chat drawer; activity log; run details; new-project wizard; settings; light/dark theme; Chinese/English |
| Ops | Error banners, connection backoff retry, subagent capacity alerts, sandbox read-only detection, ErrorBoundary |

### 1.2 Out of scope (written explicitly into the MVP boundary)

| Not doing | Reason / where it goes |
|---|---|
| Multi-parent merges (merge semantics) | MVP is a single-parent tree; **future fusion is inevitable**, v2 does `parentIds[]` + underlying git branch merge. Rollout order: first provide "manual merges via an interactive merge agent (human in the loop)" → then automate gradually. See 01 §12 |
| Adversarial multi-agent expert panel | MVP has a single advisor; v2 adds `reviewers: N` + aggregation. **Each reviewer can be configured with a different provider/model and perspective** to avoid a single model's blind spots |
| Real GPU isolation / containers / remote executors | MVP's `needs` is a scheduling ledger; v2 wires in nvidia-smi/cgroup/containers |
| Token-level cost budgets | MVP uses the cycle/node/duration triple budget; v2 aggregates from session logs |
| Remote repos / push / PR | MVP only commits + tags locally; v2 supports push and PR review |
| Per-node environments (conda/images/data mounts) | v2 |
| DAG drag-and-drop editing / manual edges | MVP grows only through "Add successor" |
| Multi-user / collaboration / permissions | Single user, single process |
| Automatic retry of failed nodes | Avoids burning money automatically; users retry manually |
| worker background job management (jobs) | Node tasks must finish within the timebox; long training in v2 |
| Mobile / narrow-screen support | ≥1024px guaranteed |
| One-click push/share of DAG reports | v2 |

### 1.3 Default parameters (all changeable in project/plugin config)

| Parameter | Default | Notes |
|---|---|---|
| `resourcePools` | `{ gpu: 1 }` | Resource pools; keys are arbitrary, the Host only checks sums |
| `maxRunningNodes` | `4` | Limit on concurrently running nodes (what really constrains concurrency is this and the resource pools; `maxActiveSubagents` is per tree and not a bottleneck) |
| `maxNodes` | `60` | Limit on total project nodes (hard limit) |
| `nodeTimeoutMs` | `10min` | Default node hard timeout; when reached, the Host watchdog **terminates deterministically** (not decided by an agent) |
| `maxNodeTimeoutMs` | `4h` | Upper limit of the execution time a single node can choose |
| `timeoutSweepMs` / `timeoutWarningRatio` | `1000` / `0.8` | Watchdog scan period / soft reminder to the worker at 20% remaining |
| `advisor.maxProposalsPerPass` | `3` | Max proposals accepted per cycle |
| `advisor.acceptMode` | `'auto'` | `'auto'` goes straight to planned; `'confirm'` goes to proposed first and waits for human approval (does not block other nodes) |
| `advisor.maxPendingProposals` | `20` | Limit on pending proposals; once reached, the advisor pass stops producing new proposals |
| `advisor.ancestorDepth` | `2` | Number of ancestor levels the expert panel can look back |
| `auto.maxCycles` | `50` | Max auto-mode cycles |
| `auto.maxWallClockMs` | `6h` | Max auto-mode run time |
| `auto.idleCycleLimit` | `3` | Circuit-breaker threshold for consecutive cycles without progress |
| `auto.debounceMs` / `cooldownMs` | `1500` / `5000` | Event debounce / expert-panel cooldown |
| DSH `maxActiveSubagents` | `8` (DSH default, adjustable in Settings → Subagent) | Subagent capacity **per activation tree**; in this design workers each hang under a node anchor and advisor/scheduler under the controller, so it's usually not a bottleneck |
| Default role models | Inherit `agentDefaultModel` | Can be overridden per role in project config |

### 1.4 What "done" means for the MVP (in one sentence)

On a real repo, after the user clicks Step a few times or turns on auto mode, they can watch the DAG grow from 1 root node into a forking experiment tree;
every node has an independent worktree, a reviewable agent conversation, and a verifiable commit/tag; resource constraints are never broken;
and the whole path can be audited both ways through Git and the DAG.

---

## 2. Deliverables

```text
Repo root (the plugin is the repo)
  package.json                 # bundle patch (array) + client declaration + exports/files
  cordis.patch.yml             # host plugin row
  presets.patch.yml            # 4 preset rows (worker/advisor/scheduler/controller)
  index.js                     # Host apply / inject / routes / lifecycle
  host/*.js                    # domain, git-engine, orchestrator, node-runner,
                               # advisor, scheduler, snapshot, prompts, http, commands
  client.js                    # Client panel (or concatenated from client/src/*.js)
  locale/zh.json locale/en.json
  icon.svg
  docs/                        # this design package
```

Installation (once implemented): in the Web GUI go to Plugins → Add → install the local bundle directory (`plugin_manager install_bundle`,
requires user approval); after installing, the MetaInfer Research Lab icon appears in the sidebar.

---

## 3. Milestones

> Estimates assume 1 engineer "familiar with DSH plugins + front end", including self-testing; excluding user confirmation and real-machine tuning.

### M0 · Installable skeleton (0.5–1 day) ✅ Done (2026-10-23)

- [x] `package.json` (`dsh.bundle.patch` array + `dependencies.zod`) / `cordis.patch.yml` (host plugin row) / `presets.patch.yml` (**5** preset rows) / `index.js` / `client.js` / `locale` / `icon.svg`
- [x] `pnpm install` in this directory (installs `zod`; a local link install won't install dependencies for us; the store points at the workspace)
- [x] `ctx.effect` registers `/api/metainfer-research-lab/{health,projects}` via `ctx.connection.fetch.register` (projects is GET+POST on the same route)
- [x] `ctx.storageDomain.open` succeeds (domain name `metainfer_research_lab`, per-record; M0 table schema is permissive for now, typed in v2)
- [x] Install the bundle: `application: applied`, no warnings; plugin row and 5 preset rows `fiberPhase=active`; sidebar icon and `main` panel slot active
- Verification record: [docs/05-verification.md](05-verification.md); browser visuals pending the user refreshing and clicking the icon

### M1 · Project + DAG data + canvas (1.5–2 days) ✅ Host/Client implemented (2026-10-23)

- [x] `ProjectStore` (projects/nodes/events, `__` key, per-project lock, revision, event retention)
- [x] `GitEngine` repo validation (rev-parse / bare / branches / default branch / baseCommit / dirty)
- [x] New-project wizard (repo validation, branch selection, brief, root node prompt, resource pools, concurrency/node/timeout settings)
- [x] state / events / commands routes + client polling (revision short-circuit, visibility, backoff) + error handling
- [x] DAG canvas: layered layout, node cards, edges, selection, pan/zoom/fit to canvas
- [x] Inspector read-only + prompt/completion criteria/time limit editing (planned)
- [x] Host offline self-tests 17/17 passing (`scripts/selftest.mjs`), HTTP envelope contract covered
- [ ] End-to-end confirmation in the user's browser (refresh → create demo project → edit node → refresh to check persistence)
- Verification record: [docs/05-verification.md](05-verification.md) (M1 section)

### M2 · Node execution + Git version binding (2–3 days)

- [ ] Controller agent creation/cold resume (`agents.create` + `agents.resume` + preset mount)
- [ ] `NodeRunner.start`: validate → reserve resources → `git worktree add` → `startActivation(lab-worker, cwd=worktree, outputSchema)`
- [ ] Completion callback: branch check → commit → headCommit/report → release resources → events → wake the auto loop
- [ ] **Watchdog / Reaper**: deadline registration + per-second wall-clock scan + deterministic termination sequence (cancel/dispose → jobs → /proc processes → nvidia-smi → finally release resources → verify)
- [ ] Per-node `timeboxMs` (default 10min, changeable when creating/editing/approving nodes, max 4h) + soft reminder + timeout failure recording
- [ ] Failure/timeout/cancel paths; commit identity fallback; worktree reuse (crash recovery)
- [ ] Chat drawer: transcript route (`sessionQuery` reads + slimmed rows), incremental polling, collapsed tool calls, report card
- [ ] Continue conversation: `sendMessage` → listen for `turn/end` → commit again → update reportText/followUps
- Verification: start the root node manually → worker edits files → auto commit → node completed → double-click to see the conversation → continuing the conversation produces a second commit.

### M3 · Expert panel + scheduler + manual Step (2–3 days) ✅ Implemented and E2E-verified (2026-10-23)

- [x] The three role presets really run (worker/advisor/scheduler; the controller takes no part in tasks)
- [x] Snapshot building (leaves + 2 ancestor levels + resources + recent/pending proposals; truncation rules)
- [x] advisor/scheduler activation + `outputSchema` + structured output parsing + 180s timeout
- [x] Host validation and application: parent/title/prompt/needs/timebox/dedup/`maxNodes`, sealing order (commit parent → write child → tag+sealedAt)
- [x] `acceptMode='confirm'`: proposed creation / approve (seal parent) / reject (delete) / edit; the parent stays conversable during approval
- [x] Scheduler validation and application: resource ledger, concurrency limit, item-by-item start and rejection records (picks only from planned)
- [x] `Orchestrator.runCycle` + Step button + run records/details + activity log
- [x] Fixes: multiple proposals in one pass wrongly rejected, proposed children misjudged as sealed
- Verification record: [docs/05-verification.md](05-verification.md) (M3 section); real Step creating/sealing/starting nodes passes

### M4 · Auto mode + recovery + polish (2 days) ✅ Implemented and E2E-verified (2026-10-23)

- [x] Auto mode (2s scan + cycle mutual exclusion; budget/pause reasons; wake after approval)
- [x] `waitingConfirmation`: waits for a human when only pending proposals remain, running/approved nodes keep executing; continues automatically after approval
- [x] Budgets and pause conditions (maxCycles/maxWallClock/maxNodes/noProgress/idle/errors; paused after restart)
- [x] Restart recovery: running reconcile → failed(restart), resources released; auto mode paused with hostRestarted
- [x] Confirm mode + settings panel (resources/models/prompts/auto budget/default time limit/acceptMode)
- [x] Timeout path E2E: deterministic kill on time → reaping verification → failed(timeout)
- [x] `lab-gc` preset + async cleanup postmortem (GC takes no part in kills and doesn't block resource release); GC run records and UI
- [ ] Polishing default prompts, manual check of light/dark themes (browser confirmation pending)
- [x] Records for acceptance checklist items 23–26 written to `docs/05-verification.md`
- Verification: auto mode pauses on maxCycles after 2 cycles; confirm wait → approve → wake; GC produces a postmortem successfully

**About 8–11 working days in total.**

---

## 4. Acceptance scenarios (manual E2E checklist)

| # | Scenario | Expected |
|---|---|---|
| 1 | Create a project without binding a git path | Create button disabled / Host returns a clear error, no project created |
| 2 | Create a project on a real repo | Root node planned; `baseCommit` equals the commit recorded at project creation |
| 3 | Start the root node | The matching worktree directory and `dshex/...` branch appear; node running; the node session is not shown in DSH's sidebar, but the panel can open the transcript |
| 4 | worker finishes normally | Node completed; worktree has a commit; UI shows the report and headCommit; resources released |
| 5 | Double-click an unsealed leaf and continue the conversation | Drawer accepts input; the new turn produces a new commit when it ends; node is still a leaf; review mark cleared; the follow-up does not require structured_output |
| 6 | Step (with active leaves) | advisor runs and creates successor nodes; parent **sealed**: tag exists, drawer read-only, `node.message` rejected |
| 7 | Resource constraint | `gpu=2`, 3 gpu nodes planned → only 2 start; the 3rd waits; starts in the next cycle after release |
| 8 | Scheduler chooses not to start | Returning `starts:[]` is valid; node stays planned; no error |
| 9 | Invalid advisor output | run recorded failed / partially rejected; no invalid node created; reason visible in the activity log |
| 10 | Auto mode runs 2–3 generations | Successors created and started automatically; top-bar counters change; pauses with a shown reason on budget/idle |
| 11 | Restart the host (reload the plugin) | Auto mode paused (hostRestarted); nodes/events/conversations intact; running nodes reconciled; can continue manually |
| 12 | worker failure | Node failed; resources released; retry after a start-stage failure → back to planned and rerun; retry after a failure with an existing session → continue conversation; error visible |
| 13 | Git history audit | `git log --all --graph --decorate` shows each node's branch and sealing tag; tags point at the headCommit recorded in the UI |
| 14 | Two projects in parallel | No state crosstalk; resource ledgers independent |
| 15 | Theme/language | Light and dark themes both work; after switching Chinese/English, sidebar label and panel copy update together |
| 16 | Double-click a sealed node | Drawer read-only, no input box, sealed banner shown |
| 17 | Reaching maxNodes | advisor proposals rejected; auto mode paused with a hint |
| 18 | Page hidden/restored | Polling pauses/resumes, data refreshes automatically; auto mode keeps running in the Host |
| 19 | Confirm mode: proposals don't block | Auto mode produces proposed nodes while running; approved/running nodes keep executing unaffected; enters `waitingConfirmation` when only proposed remain |
| 20 | Confirm mode: approve | After approval the parent is committed + tag-sealed, the proposal becomes planned and can start next cycle; continued conversation on the parent during approval is not silently dropped (baseCommit recomputed at approval with a hint) |
| 21 | Confirm mode: reject | Proposal record deleted, parent stays unsealed and conversable; no Git branch/worktree produced |
| 22 | Avoiding model blind spots (reserved for v2) | With multiple reviewers + different models configured, each reviewer outputs independently and the Host aggregates and dedups (v2 acceptance) |
| 23 | Default 10-minute hard timeout | worker deliberately hangs beyond 10min → watchdog terminates it on time; node failed(stage=timeout), resources released; **no agent is asked**; other nodes unaffected |
| 24 | Choosing execution time at node creation | 5/10/30/60/custom minutes selectable when creating/editing/approving; deadline correct; exceeding `maxNodeTimeoutMs` rejected |
| 25 | Deterministic kill + reaping verification | worker leaves background processes/occupies simulated GPU → after termination no PIDs under the worktree in `/proc`, that session's jobs cleared, resourcesHeld released, nvidia-smi shows no matching PID; deliberately make the kill fail → project needsAttention + auto mode paused |
| 26 | GC cleanup | After a timeout termination, async GC produces a postmortem; the next advisor snapshot shows the timeout info and postmortem, and can decide to split/extend/change approach/abandon |

---

## 5. Risks and mitigations

| Risk | Impact | Mitigation |
|---|---|---|
| DSH API version drift (this design is based on 0.2.1-rc.2 source) | High | Before implementing, re-check every Service/Event used with `cordis_inspect_query`; optional services go in `inject`; run the M0 smoke test right after installing |
| **The sandbox boundary depends on a per-node anchor** | High | A subagent child session's header.cwd inherits from the parent, and `request.cwd` only changes the workingDirectory projection; hanging directly under the controller would make the writable boundary repoRoot. Isolate with an anchor (root agent, cwd=worktree), and assert `child.session.header.cwd === worktreePath` after start; verifying this is the first thing in M2 |
| anchor/controller session management gets complex | Medium | Each node has 1 anchor + 1 worker child session, both hidden; session ids are pre-allocated and persisted, recoverable with `agents.resume` after a crash; implementation folds "ensure live" into one `ensureAgentLive(sessionId, cwd, preset)` |
| `maxActiveSubagents` default 8 | Low | Each activation tree has its own quota: each worker hangs under a node anchor with only 1 child, and advisor/scheduler are at most 2 in the controller tree; the real limits are `maxRunningNodes` and resource pools. Still catch `ACTIVATION_LIMIT_REACHED` and keep planned |
| The plugin runs git directly (no sandbox/approval) | Medium | Only plugin code runs git; workers are forbidden git writes and branches are checked; docs state this is a trust boundary |
| worker doesn't follow "no commit / stay in bounds" | Medium | Strong prompt constraints + branch and worktree checks on completion + violations judged failed |
| Host depends on `zod` parsing | Medium | bundle `dependencies` declares zod; run `pnpm install` before a local link install; the M0 smoke test verifies `storageDomain.open` succeeds. If the installer can't install dependencies, fall back to a temporary "hand-written schema-like `.parse` validation object" (only written as a fallback, not used by default) |
| Auto-mode cost out of control | High | Triple budget + pause reasons + paused by default after restart + confirmation when switching to auto; conservative defaults |
| Confirm tier: parent baseline drift between proposal and approval | Medium | Proposals record the parent's headCommit; approval recomputes headCommit and the UI shows "baseline updated"; approval is refused while the parent is running (hint to retry later) |
| Confirm tier: pending proposals pile up / slow human feedback | Low | proposed take no resources, don't take part in scheduling and don't block other nodes; after `maxPendingProposals=20` the advisor stops producing new proposals with a hint; auto mode enters `waiting` instead of spinning |
| Crashes/races cause inconsistent state | High | Per-project mutex + three-phase cycle + derived sealed + idempotent git operations + startup reconcile; all mutations go through a single path |
| worktree disk use keeps growing | Medium | Doc hint; settings provide "clean worktrees of cancelled/deleted nodes"; tags/branches keep history |
| Model doesn't follow the schema | Medium | structured_output validation + text fallback + visible failures; advisor/scheduler retry at most once (v1.1) |
| Child sessions clutter the sidebar | Low | controller/anchor/worker sessions are all created with `origin:'subagent'`, not shown in DSH's sidebar; users enter from the MetaInfer Research Lab panel |
| Presets appear in the preset picker of ordinary sessions | Low | Description says "Do not select manually" + order 90+; v2 can switch to runtime registration |
| Root-scope panel can't get Session context | Low | The panel carries all its own state and doesn't depend on conversation props |
| Client has no third-party libraries | Low | Home-grown SVG layout; performance is enough with ≤100 nodes; virtualization of huge DAGs in v2 |
| Native session entry for sealed nodes | Low | All node/controller sessions are created with `origin:'subagent'`, not shown in DSH's sidebar, so users can only enter from the MetaInfer Research Lab panel; double-checked by panel and Host API. M4 still adds a `session/event` alert fallback (records a violation if a sealed node gets a new user message) |
| Long training task timeouts | Medium | Default 10min hard timeout; nodes that need longer pick a longer timebox explicitly at creation (max 4h); v2 supports long tasks and background jobs |
| **Timeout termination not clean enough (leftover processes/GPU)** | High | Termination sequence = cancel/dispose the agent tree → kill jobs → `/proc` scan of worktree processes SIGTERM/SIGKILL → `nvidia-smi` verification → release resources in `finally`; verification failure marks `needsAttention` and pauses auto mode; the GC agent only does cleanup and requests deterministic cleanup (I13–I15) |
| **The Host event loop hangs entirely** | Medium | The L2 watchdog is in-process, so it can't save itself if the event loop hangs; the MVP lists this explicitly as ops-layer v2 (external supervisor heartbeat + Host restart) rather than pretending it's solved |
| **Cross-platform differences in process/GPU reaping** | Medium | Linux (/proc + nvidia-smi) is the MVP main path; macOS uses `lsof`/`ps` best-effort; reaping failures always mean `needsAttention`, never silent |

---

## 6. Test strategy

1. **Host unit tests** (node --test, zero dependencies): snapshot building, advisor/scheduler validation functions, resource ledger, state machine transitions, dedup hashes, prompt rendering.
2. **GitEngine tests**: build repos with `git init` in a temp directory, covering worktree add/commit/tag/reuse/cleanup/identity fallback.
3. **Integration tests**: run the M2–M4 acceptance scenarios on a toy repo with real DSH + a cheap model (deepseek-flash); script curl calls to `/api/metainfer-research-lab/commands`.
4. **Static checks**: `node --check` on all JS; parse `package.json` / patch YAML; locale key set consistency; icon is valid SVG and < 256 KiB.
5. **Manual acceptance**: record the §4 checklist item by item in `docs/verification.md`, with screenshots/command output.

---

### V1 · Polish and ops (MVP close-out)

1. ✅ Project deletion (with optional worktree cleanup; Git branches/tags kept by default)
2. ✅ Failed-node retry (no session → back to planned and restart; with session → follow-up with error context)
3. ✅ worktree cleanup entry, event retention, orphan session cleanup
4. ✅ Install/upgrade/reload instructions, demo data, verification records and known limitations
5. ✅ More offline self-tests (19/19) and a real E2E review (record in the V1 section of 05-verification.md)

### V2 · Research capability extensions

1. ✅ **Multi-parent merge nodes**: `parentIds[]` + underlying git branch merge; the Host creates a merge worktree and attempts the merge,
   and on conflict starts an **interactive merge agent (human in the loop)**: the user confirms the choices in the chat drawer, clicks "Finish merge", and the Host checks
   `git diff --diff-filter=U`, auto-stages resolved files, then commits the merge commit; parents are sealed at creation. E2E passes.
2. ✅ **Adversarial review with heterogeneous models**: `advisor.reviewers[] = {lens, provider, model, reasoningEffort?}` (≤4); the Host runs multi-perspective reviewers in parallel,
   and applies after aggregation and dedup; `acceptMode='confirm'` applies to the aggregated result. E2E two-lens panel passes.
3. ✅ **Token budget**: aggregate node/role token usage from session events; project-level `auto.maxTokens` triggers `paused/maxTokens`. E2E passes.
4. ✅ **Remote collaboration**: `project.push` pushes the `dshex/*` branches and `dshex-sealed/*` sealing tags that actually exist (the foundation for PR-style review). E2E passes.
5. Kept on the roadmap: real GPU isolation/containers, DAG drag-and-drop editing, multiple repos, a multi-conflict step-by-step strategy for interactive merges.

---

### V3 · Extensions (implemented, 2026-10-23)

1. ✅ **Lightweight multi-instance whole-GPU coordinator**: a coordinator embedded in DSH (HTTP+JSON, Bearer token, machine/instance registration heartbeats,
   lease/queue/FIFO+priority, TTL reaper, GPU-second usage); the Host leases before running, queues with `resourceWait`, renewal/lease-loss terminates,
   restart does releaseAllMine+reconcile; auto `awaitingGpu`. Multiple machines/instances connect over HTTP; no Slurm/K8s.
2. ✅ **Per-node model/reasoning effort**: `modelOptions`+role defaults+allowlist, `GET /models` catalog and prices;
   node `model/modelResolved/attempts`; manual `node.escalate`/`node.retry {model|upgrade}`; auto-upgrade toggle
   (`routing.autoUpgrade`, constrained by maxAttempts and `auto.maxCostUsd`).
3. ✅ **Cost**: attempt/node cost computed from modelOptions unit prices, `auto.maxCostUsd` → `paused/maxCost`.
4. ✅ Ops layer: coordinator built-in board, CLI `scripts/cluster-status.mjs`, `GET /v1/status`,
   three multi-coordinator safeguards: `clusterId` check, state file lock, machine claim.
5. ✅ **Pure GUI config**: `GET /cluster/config` + `commands cluster.config` (Host validation/persistence/hot restart);
   the config form opens from the project list page, workspace menu and cluster dialog; token masking, read-only status, activity warnings; no command line/JSON/plugin reload needed.
6. Next: cross-machine execution (remote provider/shared FS), quotas/audit/preemption, container/MIG strong isolation, GPU-second billing panel, coordinator HA/leader election.

Design, implementation mapping, verification and limitations are in
section 8 of [docs/06-multi-tenant-and-model-routing.md](06-multi-tenant-and-model-routing.md) and
the V3 section of [docs/05-verification.md](05-verification.md).

---

## 7. Confirmed decisions (2026-10-23)

| # | Topic | Conclusion |
|---|---|---|
| 1 | **Naming** | Plugin/repo name **`dsh-metainfer-research-lab`**; panel title "MetaInfer Research Lab · Research Lab"; Host service `ctx.metainferLab`; HTTP prefix `/api/metainfer-research-lab`; storage domain `metainfer_research_lab` |
| 2 | **Multi-parent merges** | MVP stays **single-parent**; but **fusion is the inevitable direction**: v2 supports multiple parents per node, corresponding to a merge of underlying git branches. Rollout: first **manual merges via an interactive merge agent (human in the loop)** (conflicts/choices confirmed by a human), then automate gradually. See 01 §12 |
| 3 | **Adversarial expert-panel review** | MVP single advisor; v2 supports adversarial multiple reviewers, **each reviewer configurable with a different provider/model and perspective**, avoiding a single model's blind spots; the Host aggregates, dedups and applies |
| 4 | **Auto-mode budget + human-confirmation tier** | Budget of 50 cycles / 6h / 60 nodes confirmed; **new "human confirmation of new nodes" tier** (`advisor.acceptMode='confirm'`), and **nodes awaiting human confirmation do not block execution of other established nodes** (humans give slow feedback, and the pipeline can't be stalled) |
| 5 | **worker network access** | `web_search`/`web_fetch` allowed (tool-web kept in the preset); can be turned off per project in v2 |
| 6 | **Demo/acceptance repo** | Create a minimal ML experiment repo: `<workspace>/metainfer-demo-repo/` (pure-stdlib linear regression/SGD mini experiment, supports lr/ridge/seed sweeps; already `git init` + initial commit), without polluting `battle-city` |
| 7 | **Timeouts and resource reaping** | Default hard timeout **10 minutes**; 5/10/30/60/custom minutes selectable at node creation (max 4h). **Timeout kills are executed deterministically by Host scripts, not through an agent**: cancel/dispose the agent tree → kill session jobs → `/proc` reaping of processes under the worktree → `nvidia-smi` GPU verification → `finally` release resources → verify nothing is left. After the kill, an async **lab-gc cleanup agent** does the postmortem / requests deterministic cleanup; after seeing the timeout failure, the expert panel decides on its own to split, extend, change approach or abandon |
| 8 | **Confirm tier default and throttling** | Default `acceptMode='auto'`; the `confirm` tier throttles with `maxPendingProposals=20` (once reached, the advisor stops producing new proposals); both confirmed |

**No remaining blockers**: all key decisions are confirmed, and M0 implementation can start.
Default acceptance model `deepseek-flash`, default 10min timeout; more conservative models/budgets can be set in project settings.

---

## 8. Definition of Done

- [ ] After installing, the icon appears in the sidebar and clicking it enters the full-screen panel with no console errors
- [ ] All §4 acceptance scenarios 1–26 pass and are recorded (incl. confirm tier 19–21, deterministic timeout/GC 23–26)
- [ ] Auto mode runs ≥ 2 generations in a row, then pauses normally on budget/idle, and does not auto-resume after restart
- [ ] Every node has a locatable commit in Git; sealed nodes have tags; the UI's headCommit matches `git rev-parse`
- [ ] After sealing: the session accepts no more input (API rejects + UI read-only), and the worktree no longer changes
- [ ] The resource ledger never over-allocates at any moment (verified by a script injecting concurrent start requests)
- [ ] Hard timeout kill path: default 10min always kills on time, no leftover processes/jobs/GPU, resources always released, GC postmortem visible
- [ ] Light/dark theme, Chinese/English, layout OK at 1024px width
- [ ] Docs: README + 4 design docs + `verification.md` after implementation
- [ ] Plugin metadata (title/description/icon/locale) shows correctly on the plugin management page
