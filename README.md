> **English translation** of [HuangPuStar/MetaInfer](https://github.com/HuangPuStar/MetaInfer) at commit `7c5bf32`.
> Translated: README, docs, code comments, UI/error strings, prompts, figure scripts.
> Left as-is on purpose: `locale/zh.json` and the embedded zh bundle in `client.js` (so the language toggle still works);
> `docs/refactor/VERIFICATION.md` and `docs/refactor/DESIGN-CHECKLIST.md` (large raw logs, still Chinese);
> Chinese keywords/regexes that parse user input or provider errors (`host/placement.js`, `host/auto.js`, `host/role-errors.js`, `host/webots-server-intake.js`) and test fixtures that exercise them.
> Upstream ships no LICENSE file.

# DSH MetaInfer Research Lab · Research Lab (MVP design)

> Turn DeepSeek Harness from a "general coding agent" into an "IDE-style experiment platform that explores research and iterates on optimization automatically".
> This repo currently contains only the **MVP design docs**; no code is implemented yet.

## In one sentence

A DSH plugin: research experiments are organized as a **dynamic DAG**; each node = an editable experiment instruction + an independent git worktree + a subagent session;
the **expert-panel agent** reviews results and grows the DAG, and the **scheduler agent** decides which nodes run first under limited resources (e.g. GPUs);
in the web GUI the user drives experiments at two paces, **manual (Step) / auto**, and the whole iteration path stays in Git history and the DAG.

## Core loop

```
                    ┌──────────────────────────────────────────────┐
                    │ Expert-panel agent (reviewer/mentor)          │
                    │ Looks at leaves + recent ancestors → proposes new successor nodes (prompts) │
                    └───────────────┬──────────────────────────────┘
                                    │ Create planned nodes / freeze parent nodes
                                    ▼
  User Step / auto tick ───►  Scheduler agent (resource scheduling)
                                    │ Picks startable nodes within GPU/concurrency limits
                                    ▼
                    ┌──────────────────────────────────────────────┐
                    │ Node execution: git worktree + single-task subagent session │
                    │ Done → auto commit → release resources → back to expert panel │
                    └──────────────────────────────────────────────┘
```

## Browsing a node's worktree files

The node inspector provides **"View worktree files"**. It reuses DSH's official implementation instead of building its own file previewer:

- `@deepseek-ai/dsh-client-ui-sidebar-files`: DSH's native file tree;
- `@deepseek-ai/dsh-client-ui-sidebar-documentpreview`: previews for text, Markdown, PDF, images, etc.;
- `@deepseek-ai/dsh-client-ui-sidebar-right`: puts the file page into DSH's native right sidebar.

On click, the Host makes sure the node's worktree exists, then opens the file sidebar of that node's session. If the worktree was deleted by disk reclamation, the Host first runs `git worktree prune` and then re-checks it out from the node branch; planned nodes get a branch created from the recorded base commit. The preview header has a file download button; the download is streamed back by the Lab Host after it validates the path, with no third-party file service. The whole process never starts an experiment.

## Local agent execution drivers and trajectories

A node can run outside DSH's local worker, handed to an official local Agent SDK. Codex is currently integrated:

- SDK: `@openai/codex-sdk`, driving local `codex` (by default the CLI inside the package; `codexPath` can point at a local install);
- Events: `thread.started`, `turn.started`, `item.started/updated/completed`, `turn.completed`;
- Trajectory: raw events are written one by one to `~/.dsh/metainfer-research-lab/executions/<project>/<node>/<attempt>.jsonl`;
- Display: the node inspector's "Execution trajectory" polls in real time and keeps the full record after the run ends;
- Report: Codex `outputSchema` produces the structured node report directly;
- Resume: `threadId` is persisted, so a retry can resume the same Codex thread.

Example project config:

```json
{
  "execution": {
    "profiles": {
      "dsh": { "driver": "dsh" },
      "codex": { "driver": "codex" },
      "codex-strong": {
        "driver": "codex",
        "model": "gpt-5-codex",
        "reasoningEffort": "high"
      }
    },
    "taskTypes": {
      "code": "codex-strong"
    }
  }
}
```

In a proposal an expert can give an `executionProfile` or `taskType`; the node inspector can also pick a profile for planned nodes. Different profiles can point to different local runtimes, models or reasoning effort. The experts' own models are still set by role config such as `config.models.advisor` / `config.models.scheduler`.

Codex uses the machine's native Codex login/config, not the DSH model API. Before first use, run `codex login` and make sure the local Codex at `~/.codex` or `codexPath` works.

## DAG growth replay

The **DAG growth replay** in the top nav bar rebuilds the historical DAG from the project event stream:

- The timeline spans from the first node's creation to the last node's activity;
- Drag the timeline or press play to show the nodes, states and parent-child edges as of that moment;
- Replay is read-only and does not modify nodes, the project or run state;
- Closing replay restores the live view;
- Data comes from `/api/metainfer-research-lab/replay`: current nodes, edges, all retained events and node time ranges.

## Dashboard

The project's top nav bar has a **Dashboard** button; it opens a full-screen translucent panel without changing the size or position of the DAG canvas.

- Supports multiple widgets; drag the title bar to move, drag the bottom-right corner to resize;
- Resizing pushes overlapping neighbouring widgets out of the way and snaps to the grid and to the edges/centres of adjacent widgets;
- Hovering a widget's title bar shows a gear; clicking it shows how the widget works: data source, computation/display rules, generation mode, layout, raw config/data;
- Widget types: metric, text, list, activity, chart (multi-series line chart);
- The UI side panel includes Dashboard Chat: add, change and delete widgets in natural language;
- Dashboard Chat is handled by the `lab-dashboard` subagent, which returns a reply and the full widget list and can also change the refresh interval/on-off/mode;
- Existing widgets keep their id and dragged position; new widgets get a default position from the Host;
- Each widget owns its own data-collection logic:
  - `config.collector: "agent"` + `config.query`: calls the dashboard subagent separately for that widget;
  - `config.collector: "script"` + `config.script`: runs a deterministic script separately for that widget;
  - Background refresh runs each widget independently, not one piece of shared logic;
- Cross-widget data sharing is not implemented yet; it will be designed first;
- The activity log and the Dashboard share one panel;
- Layout is persisted in `project.dashboard.widgets[].layout`; chat history in `project.dashboard.chat`;
- Only one dashboard refresh/chat run per project at a time; chat has a 120-second timeout and an immediate pending UI.

## Doc index

| Doc | Contents | For whom |
|---|---|---|
| [docs/00-system-map.md](docs/00-system-map.md) | **One-page system map**: 7 layers, which layers the agents live in, three entry points one facade, four pitfalls everyone hits, check scripts | **New sessions/new agents read this first** |
| [docs/01-architecture.md](docs/01-architecture.md) | Goals, invariants, overall architecture, data model, node state machine, Git version binding, storage/concurrency/security | Understanding "why the system is designed this way" |
| [docs/02-agents-orchestration.md](docs/02-agents-orchestration.md) | Three agent types (worker/advisor/scheduler), prompts, structured output, manual/auto orchestration, budgets and failure handling | Changing prompts or orchestration strategy |
| [docs/03-ui-spec.md](docs/03-ui-spec.md) | UI information architecture, DAG canvas, node inspector, chat drawer, mode switch/Step, empty states, visual spec | Front end/interaction work |
| [docs/04-mvp-plan.md](docs/04-mvp-plan.md) | MVP scope (in/out), milestones, acceptance scenarios, risks, open decisions | Scheduling or acceptance |
| [docs/06-multi-tenant-and-model-routing.md](docs/06-multi-tenant-and-model-routing.md) | V3 design and implementation: lightweight multi-instance whole-GPU coordinator, per-node model/effort, cost budgets; section 9 is the coordinator usage/visualization/multi-coordinator governance manual | Deploying a cluster or doing model routing |
| [cluster.example.json](cluster.example.json) | Coordinator/client config sample (off by default) | Multi-machine shared GPU deployments |

## Design conclusions at a glance (TL;DR)

1. **Plugin form**: one bundle (Host + Client halves). The Host is a new service `ctx.metainferLab` + declared in `presets.patch.yml`
   4 agent presets (worker/advisor/scheduler/controller) + a set of `ctx.connection.fetch` data routes; the Client adds an icon to DSH Web GUI's
   `sidebar.panellist` and registers a full-screen panel `main#metainfer-research-lab` in the `main` slot (the two are linked by the same id).
2. **Node = git worktree + subagent session**: the plugin manages worktrees with `git worktree add` (it does **not** use DSH's built-in
   `ctx.worktrees`, because that moves the caller session's cwd and only supports creation). DSH's sandbox boundary comes from `session.header.cwd`,
   and a subagent child session inherits header.cwd from its parent, so each node first gets a **node anchor agent with cwd=worktree**,
   and the worker is created under it with `ctx.subagents.startActivation({provider:'spawn', request:{cwd:<worktree>, parent:<node anchor>, prompt, agentPreset:'lab-worker', outputSchema}})`.
3. **Completion signal**: `await activation.result` (with `structured` and `stopReason`); the `subagent/end` event only carries stopReason and is for observation only.
   The completion signal for a continued conversation is the durable `turn/end` (only `reason.kind==='completed'` counts). On completion the Host auto-commits the worktree and writes the report into the node record.
4. **Authoritative state lives in the Host**: projects/DAG/nodes/run records are in `ctx.storageDomain`; the Git repo holds code history; agent output is only a "proposal",
   and must pass the Host's schema + business-rule validation before it becomes a node or a start action.
5. **Resource constraints are hard checks**: the scheduler agent only advises; the Host enforces resource pools and concurrency limits before starting a node; expert-panel output is validated the same way.
6. **Auto mode is safe by default**: auto mode is off after a process restart; the auto loop has max steps/max nodes/max runtime/idle circuit breakers.
7. **History can be reviewed**: the DAG + each node's commit + the `dshex/...` git tag at sealing time + advisor/scheduler run records + the event log
   together form the complete research iteration path.
8. **The human-confirmation tier does not block**: with `advisor.acceptMode='confirm'`, new expert-panel proposals first go into a `proposed` (pending) queue;
   approving commits+tags (seals) the parent node and moves it to `planned`; rejecting deletes the proposal. Pending nodes take no resources, do not take part in scheduling, and **do not block** the execution of any
   established node; when only pending proposals remain, auto mode enters a `waiting` state instead of spinning idle.
9. **Deterministic timeout + cleanup agent**: every node has a default **10-minute** hard timeout (changeable at node creation, max 4h). When it fires, the Host's
   **Watchdog / Reaper (pure code)** terminates it: cancel the agent tree → kill session jobs → reap OS processes under the worktree → `nvidia-smi`
   verifies the GPU → `finally` releases resources → verify nothing is left; **no LLM is involved at any point**. After the kill, a `lab-gc` cleanup agent starts asynchronously to do a
   postmortem and "request deterministic cleanup"; after seeing the timeout failure, the expert panel decides on its own to split the task / extend the time / change approach / abandon the branch.

## Naming conventions (placeholders, changeable)

| Item | Value |
|---|---|
| Bundle package name | `dsh-metainfer-research-lab` |
| Host entry id | `metainfer-research-lab` |
| Host service | `ctx.metainferLab` |
| HTTP prefix | `/api/metainfer-research-lab` |
| Storage domain | `metainfer_research_lab` (under `$DSH_HOME/storages/`; DSH requires `/^[a-z][a-z0-9_]*$/`) |
| Git branch/tag prefix | `dshex/<projectId>/<nodeId>` |
| UI title | MetaInfer Research Lab · Research Lab |

## Usage (quick start)

1. Open/refresh `http://127.0.0.1:3080` in a browser (after a Host hot reload, the client needs one page refresh to load the current version).
2. Click the **MetaInfer Research Lab** icon in the left sidebar to open the panel.
3. Click "New project"; set the repo path to `../metainfer-demo-repo` (or any local git repo; on Windows use an absolute path such as
   `C:\path\to\metainfer-demo-repo`), and fill in the research brief / root node prompt /
   timebox (minutes) and resource needs; the Host validates the repo and creates the first node (planned).
4. Select the planned node → **▶ Start**: the Host creates an independent git worktree, an anchor + worker subagent, and auto-commits on completion;
   running cards show a deadline countdown and can be cancelled / have their conversation viewed / continued.
5. In manual mode click **▶ Step** to trigger one round of advisor + scheduler; run records show proposal/scheduling/review details.
6. **Auto mode**: switch to auto and confirm the budget (maxCycles / duration / tokens); the Host keeps advancing within budget; pause reasons are shown and you can resume/stop.
7. **Confirm tier**: after setting `acceptMode=human confirmation` in settings, the advisor only produces proposed nodes (no parent sealing), which the inspector can edit/approve/reject.
8. **Merge**: select several completed nodes → `⊕ Create merge node`; a running merge node can be talked to in the "Continue conversation" dialog with the merge agent
   (history is viewed with DSH's native trajectory); after resolving conflicts click **✓ Finish merge**, and the Host auto-stages and commits the merge commit.
9. **Node model/effort**: configure `modelOptions` (with prices/tags) and role defaults in project settings; create/successor/merge/inspector can pick the model and
   reasoning effort; failed nodes can "Retry with a stronger model", or enable `routing.autoUpgrade` in settings for automatic upgrades (budget-constrained;
   each upgrade is a new attempt and history is kept).
10. **Multi-machine GPU sharing (pure GUI, no command line)**: open any project/project list page → **Cluster settings** →
    tick enable, choose role **Coordinator/Both**, fill in `clusterId`, `machineId`, listen address, token → **Save and apply**;
    on the other machines also go to **Cluster settings** → role **Client** → fill in the same `clusterId`+token and the coordinator `url` → Save.
    The Host hot-restarts the coordinator/client and persists the config (no plugin reload/JSON/terminal needed). GPU nodes automatically queue for whole GPUs.
    Visualization: the cluster chip in DSH's top bar + the cluster dialog; the coordinator's built-in board `http://<coordinator>:<port>/` (refreshes every 3s after entering the token);
    API `GET /v1/status` for monitoring; CLI `scripts/cluster-status.mjs` is only an ops fallback.
    Governance: **one cluster runs only one coordinator**, the rest are clients; three safeguards exist: clusterId check, state file lock, machine claim.
    **Remote GPU fleet (V6)**: if the control machine has no GPU, expand "Remote GPU machines (Fleet over SSH)" in the same "Cluster settings",
    fill in SSH/container/NFS mapping and devices; add `machines` to a node's needs to request whole GPUs across machines, and the Host generates `.dshex-run/remote.sh|launch.sh`
    so the worker executes remotely (see the capability notes below).
    Note: local placement is still machine-affine; fleet placement (V6) lets the coordinator issue multi-machine whole-GPU leases across several registered remote GPU machines;
    the control machine needs no GPU, and the worker executes remotely via SSH/container/NFS. Details in [docs/06 sections 9/11/12](docs/06-multi-tenant-and-model-routing.md).
11. **Other**: ↻ retry failed nodes; project deletion (optionally cleaning worktrees); push branches/tags from the `⋯` menu; runs/inspector show tokens/cost;
   after a deterministic timeout kill, GC generates a postmortem asynchronously.

## Onboarding guide (animated cards)

The **"? Onboarding guide"** in the project list header opens near-full-screen, swipeable 10-page SVG animated cards: from "a node is an experiment task"
to Git worktrees, the DAG experiment lineage, async execution, the scheduling queue, cluster whole-GPU leases, expert review and human decision rights. Page 7 gives the full global architecture diagram for technical readers, with an embedded 8-step **Previous/Next** flow demo (root prompt → execution → expert panel creates child nodes → scheduler ready queue → coordinator whole-GPU lease → Git version iteration → DAG growth → merge/push); page 8 is an interactive **simulated Lab workbench** (no LLM calls) where you can start manually, view interaction records, switch on auto mode and watch the DAG grow; the last page gives the
mental model "goal → grow → execute → review → merge". Supports left/right buttons, dots, keyboard ← →, Esc, touch swipe/mouse drag;
animations use CSS keyframes + SVG SMIL moving particles. The new-project entry is still in the same header and opens as a popover.

## Responsive sizing (V12)

- The workspace's three columns, settings/review/model tables, Modal, Drawer, the large Copilot drawer, Topbar and activity log all gained
  clamp/minmax/media breakpoints (1180 / 980 / 760 / 640 / 420px); narrow screens hide the NodeRail, switch to a stacked layout,
  and collapse tables to 2/1 columns.
- DAG node coordinates are logical canvas coordinates, and the canvas has fit/zoom; node coordinates are not re-laid out with window size (otherwise edges and zoom would misalign).
- The back-to-Lab button moved to a safe position at the top; the large Copilot drawer adapts to the viewport and keeps the native-open fallback.

## Copilot native conversation embedding experiment (V12)

Project Copilot now tries to **embed DSH's native Conversation**: a persistent `lab-chat` session, native Chat/Trajectory/live thinking/
composer, in a near-full-screen slide-out drawer (not a narrow sidebar). When opened from the right side/top bar it renders the native session via `SessionProvider` +
`renderFactorySlot('conversation.content')`; close/Esc closes it and releases the session reference.
If embedding that Slot is unavailable in the current DSH version, the drawer shows a fallback: **Open in DSH native window / Open trajectory / Retry**,
and the header always keeps a native-open button. It reuses the same project.copilotSessionId so history is kept; Copilot is read-only by default and has project-context tools.

## Live visibility of the expert panel and project Copilot (V11)

- The project top bar has a new **"Expert panel" chip**: shows live running counts and role mix of background advisor / reviewer / scheduler / GC;
  open Runs to see live status, elapsed time and model, and **open the trajectory or conversation in DSH** directly (native Trajectory/Chat,
  live while running too), without waiting for the expert run to finish.
- The project main page has a new collapsible **Project Copilot** sidebar on the right: discuss the whole project's DAG progress, node reports,
  failure causes, runs and next steps; Copilot gets a full project state snapshot each turn and can call `metainfer_lab` for live state.
  The top-bar toggle/panel close/Esc all collapse it, and the expanded state is remembered per project; it is read-only by default and never starts or cancels experiments on its own.
- When auto mode stops or the Host reloads, leftover expert runs are cancelled/marked, avoiding a fake forever-"running" state.

## UI navigation and configuration experience (V10)

- After opening a node's DSH native conversation/trajectory, a **← Back to Lab project** appears at the bottom right; clicking it or the Lab icon in the sidebar returns to
  the same project/node you were on, instead of falling back to the task list.
- Project settings "Prompt overrides" now shows the Host's default prompt directly (when not overridden) and marks "Using default / Overridden";
  each item can "Restore default", and saving never stores the default text as an override by mistake. The worker prefix has no extra prefix by default; the Host appends
  rules/schema/snapshot after the custom base prompt.
- Fields with enumerated config are now dropdowns: model provider/model (node model, project role models, reviewers, modelOptions),
  reasoning effort, placement mode/container runtime, etc.; resource-need keys come from a dropdown of project resource pools. Free text (lens, id, tags, prices,
  repo path, task prompt) stays as input.

## Windows compatibility

The Host plugin only uses Node built-in modules + zod, and the main flow can run on DSH on Windows:

- **Agent presets**: on Windows, worker/merge automatically enable `tool-pwsh` and disable `tool-bash` (the presets already have the
  `!!js process.platform === 'win32'` condition); the prompts themselves contain no POSIX-only commands.
- **Paths**: project/worktree/config paths all go through `node:path`; Git worktree list path comparison normalizes separators
  (Windows Git outputs forward slashes, Node uses backslashes); `.dshex-run/` and storage paths are compatible too.
- **Timeout reaping**: Linux scans `/proc/<pid>/cwd` and sends SIGTERM/SIGKILL; Windows has no `/proc`, so DSH's
  session jobs (Windows job objects) handle the main process-tree termination, and the termination record carries
  `reaper: "unsupported"` / `reaperSupported: false` with an explanation; GPU verification still runs. macOS is likewise best-effort.
- **Remote Fleet**: each node generates `.dshex-run/remote.sh|launch.sh` (POSIX), `remote.ps1|launch.ps1` and
  `remote.cmd|launch.cmd` (Windows), plus a cross-platform `runner.mjs`; the worker prompt gives commands for the Host platform.
  Local Windows worktree paths (such as `C:\...`) must be mapped via **Fleet pathMap** to
  POSIX/NFS paths inside the Linux container, otherwise start fails explicitly with `fleet_path_map_required`.
- **Self-tests**: temp files use `os.tmpdir()` instead of a hard-coded `/tmp`; the demo repo path can come from the
  `MIRL_DEMO_REPO` env var or a sibling `../metainfer-demo-repo`.
- **Known limits**: not E2E-verified on Windows with real GPU/SSH/containers (the dev machine is Linux); remote fleet containers
  still assume Linux + bash; leftover-process detection on local Windows is weaker than on Linux. Before going live, run
  `node --check host/*.js client.js`, `node scripts/selftest.mjs` and a local demo project on the target Windows machine.

## Multi-machine multi-node capability (V6 remote GPU fleet)

Use case: DSH Lab runs on a control machine without GPUs, and GPUs are on several servers; all machines mount NFS, training runs in containers,
and the control machine can SSH into GPU machines and enter containers. V6 already supports:

- Configuring a **Fleet (SSH + container + NFS)** in cluster settings: machines, SSH, containers, devices, pathMap;
- A node declares `needs: {gpu: 4, machines: 2}`: the Host **first** requests a cross-machine whole-GPU lease from the coordinator (if not enough, the whole request queues),
  **then** generates `.dshex-run/remote.sh` / `.dshex-run/launch.sh` in the worktree (injecting rank/world size/GPU/master env),
  and the worker SSHes into the remote container through the wrapper to run the GPU program;
- The worktree is on NFS, so containers see the same code; `.dshex-run/` is git-excluded and never enters the experiment commit;
- Supports single-machine multi-GPU, single-machine multi-node, and a single node across multiple machines (torchrun/MPI-style launch).

Remaining limits: the worker agent itself still runs on the control machine (only GPU commands run remotely); containers/SSH must be preconfigured; remote processes are not
automatically killed when the lease expires; the project DAG is still single-DSH local storage (no cross-DSH project federation); K8s/Slurm orchestration is not supported.
See [docs/06 section 11](docs/06-multi-tenant-and-model-routing.md).

## Node session history reuses DSH's native trajectory (V8)

Opening a node's conversation history no longer uses the Lab's own simple transcript; instead DSH's `uiWorkspace.openSession` directly opens that
agent's native Conversation with the **Trajectory** tab preselected: turn/step boundaries, timeline overview, long-history paging/search/folding,
tool-call categories and a call-detail inspector are all provided natively by DSH. The node inspector also lists each attempt's Session so each can be opened.
The native trajectory tab must be enabled in DSH Settings → General → Show code work view (otherwise native falls back to Chat, and the Lab shows a hint).
Continuing a conversation still goes through the Lab's "Continue conversation" dialog (`node.message`), to keep experiment semantics such as sealing/resources/leases. See
[docs/06 section 13](docs/06-multi-tenant-and-model-routing.md).

## GPU node placement requests (natural language, V7)

Project settings has a new **"GPU node placement request (natural language)"**: e.g. "must use A100; same rack if possible; NVLink interconnect; no H100".
The Host compiles it into structured constraints (hard require / soft prefer / exclude / same rack), and the coordinator applies them during fleet allocation:
if hard constraints are not met the whole request queues, and soft preferences are matched in order. In the GUI, "Parse preview" shows the summary/per-clause explanation/warnings
before saving. Fleet machine config gains labels (e.g. gpu=a100, rack=rack-a, interconnect=nvlink) for policy matching;
the node lease panel shows machine labels. See [docs/06 section 12](docs/06-multi-tenant-and-model-routing.md).

## Division of labour between the "in-project scheduler" and the "coordinator" in cluster mode

- **In-project scheduler (the scheduler prompt in settings)**: the LLM scheduler within each project/DSH instance; it only decides
  "which planned nodes of this project start first"; it **cannot pre-reserve GPUs** and cannot choose machines. Its snapshot includes a
  `cluster` section (global free GPUs, this project's leases/queue, project GPU quota, machineId), and its prompt automatically appends
  a note that "the coordinator is the GPU admission authority".
- **Cluster coordinator**: a deterministic service and the sole authority for cluster-level whole-GPU leases; it handles granting/queueing/renewal/TTL/usage.
  Whether a GPU node can actually start depends on whether the coordinator grants GPUs; the scheduler's suggestion is only a request.
- When projects compete for the same GPU, the order is set by `clusterPriority` (0–100, adjustable in project settings) + queue FIFO;
  a project's own `resourcePools.gpu` is a **project concurrency quota**, and exceeding it is rejected by the Host with `project_gpu_quota`.
- In cluster mode, GPU nodes do not support in-place follow-up (there would be no lease); to "continue", use retry/escalate to open a new attempt,
  which re-acquires whole GPUs automatically. Detailed mechanism in [docs/06 section 10](docs/06-multi-tenant-and-model-routing.md).

> Tip: worker/merge run inside the sandbox, where the `.git` directory is read-only to them; all git writes (commit/merge/push) are done by the Host.
> If the plugin updates Host code, use `plugin_manager set_bundle` to disable and re-enable for a hot reload; for client updates just refresh the page.

## Status

- Design baseline: locally installed DSH `0.2.1-rc.2` (`$DSH_INSTALL/`)
- [x] Feasibility study of Host / Client extension points (based on the locally installed DSH source and types)
- [x] Design of architecture, data model, state machine, Git strategy, agent roles and UI (docs/01–04)
- [x] Source-level re-check of key APIs: preset mounting, `dsh.bundle.patch` arrays, storage domain naming, Connection fetch routing,
      sandbox boundary, `sessionQuery`, `maxActiveSubagents`, the cwd side effect of `worktrees`
- [x] Re-checked and revised by an independent review agent (sandbox boundary changed to per-node anchor, removed the wrong `maxDepth:0`,
      fixed the per-record key rule, fixed the outputSchema subset, added controller/anchor session persistence, auto-mode self-excitation guard, etc.)
- [x] Key decisions confirmed (2026-10-23): name `dsh-metainfer-research-lab`, MVP single parent + v2 git merge fusion,
      v2 heterogeneous-model adversarial review, confirm human-confirmation tier (non-blocking), worker has network access, new demo repo (`../metainfer-demo-repo/`)
- [x] Timeout/GC decisions confirmed (2026-10-23): default 10min hard timeout, execution time selectable at node creation, deterministic kill by Host script
      (cancel/dispose → jobs → /proc processes → GPU verification → finally release), GC cleanup agent only does postmortem/cleanup requests,
      the expert panel decides follow-up on its own after a timeout
- [ ] Remaining details for the user to confirm (see end of 04 §7; not blocking the start)
- [x] **M0 done and installed**: installable skeleton, Host storage/HTTP, Client panel/icon/locale; install result `application: applied`,
      Host plugin and 5 preset rows active, Client sidebar icon and `main` panel slot active. Verification record in
      [docs/05-verification.md](docs/05-verification.md)
- [x] **M1 Host/Client implemented and hot-reloaded**: GitEngine (repo validation), ProjectStore (projects/nodes/events + revision),
      project creation/root node, `/state` `/events` `/commands`, project wizard + layered DAG canvas + inspector + activity log + polling;
      offline self-test 17/17 passing. Verification record in [docs/05-verification.md](docs/05-verification.md)
- [x] **M2 implemented and E2E-verified**: per-node worktree + anchor + worker activation, auto commit, fail/cancel/continue conversation,
      transcript drawer, deterministic timeout watchdog + Reaper (works on a real demo repo; timeout kill verifiedClean), `metainfer_lab` agent tool.
      Record in [docs/05-verification.md](docs/05-verification.md)
- [x] **M3 implemented and E2E-verified**: advisor/scheduler + manual Step + successor nodes/sealing + runs/cycles + run details;
      confirm mode proposed/approve/reject works. Record in [docs/05-verification.md](docs/05-verification.md)
- [x] **M4 implemented and E2E-verified**: auto mode (budget/pause reasons/waitingConfirmation), confirm approval, restart reconcile,
      GC cleanup agent (timeout → async postmortem). Record as above
- [x] **V1 implemented and verified**: project deletion (optional worktree cleanup), failed-node retry, 19/19 offline self-tests,
      E2E deletion of 5 test projects with worktree cleanup
- [x] **V2 implemented and E2E-verified**: multi-parent merge nodes + human-in-the-loop merge agent (conflict resolution, Host auto-stages then commits the merge commit),
      heterogeneous-model review panel (two lenses in parallel), token usage/budget (auto.maxTokens → paused), remote push, GC cleanup, interactive run details
- [x] **V3 implemented and E2E-verified**:
      **Per-node model/reasoning effort** (`modelOptions`/`models`/`routing` + `GET /models` + attempts timeline + per-attempt cost +
      manual `node.escalate`/`node.retry {model|upgrade}` + auto-upgrade toggle, constrained by `auto.maxCostUsd`);
      **Lightweight multi-instance whole-GPU coordinator** (any DSH instance can be the coordinator, HTTP+JSON+Bearer, machine/instance heartbeats,
      lease/queue/renewal/TTL reclaim, GPU-second usage; GPU nodes lease before running, queue with `resourceWait`, auto `awaitingGpu`).
      Config example in [cluster.example.json](cluster.example.json); detailed design and verification in
      [docs/06-multi-tenant-and-model-routing.md](docs/06-multi-tenant-and-model-routing.md),
      [docs/05-verification.md](docs/05-verification.md)
- [ ] End-to-end confirmation in the user's browser (refresh → all M1–V3 UI paths; record in the last chapter of docs/05-verification.md)
