# 03 · UI design (Client panel)

> Goal: provide a **full-screen experiment workbench** inside DSH Web GUI: view the DAG, edit prompts, watch each agent's conversation, switch manual/auto, click Step.
> The panel is a key in DSH's `main` slot (keyed), and its entry is an icon in `sidebar.panellist`; the two are linked by the same string id.

---

## 1. Registration (verified DSH contract)

| Item | Value |
|---|---|
| Panel key | `metainfer-research-lab` |
| `main` registration | `ctx.slots.inject('main', () => ctx.slots.register({ name:'main', key:'metainfer-research-lab', locale:'metainferLab', inject: () => ({}) }, MetainferLabPage))` |
| Sidebar entry | `ctx.slots.inject('sidebar.panellist', () => ctx.slots.register({ name:'sidebar.panellist', id:'metainfer-research-lab', order:20, locale:'metainferLab', label:() => t('panel') }, MetainferLabIcon))` |
| Click behaviour | The DSH sidebar calls `ctx.layout.selectPanel('metainfer-research-lab')` itself; **clicking throws if the `main` key isn't registered**, so both registrations must exist with the same id |
| Scope | `main` is root-scoped: no Session binding, no `useConversation`/`useInput`; the panel carries all its own state and fetches data through Host HTTP routes |
| Client dependencies | `inject: ['slots', 'locale', 'timer', 'uiWorkspace']` (`timer` for polling; `uiWorkspace` for the wizard's directory picker `pickDirectory()`; add `layout` if "back to conversation" is needed; `remote` not needed) |
| Module loading | `client.js` uses `window.__ModuleLoader__.load({ id, factory(require) {...} })`; React 18 comes from the module table via `require('react')`; **arbitrary npm packages cannot be imported** (no dagre/elkjs/React Flow), so the DAG layout is computed in-house |

```js
window.__ModuleLoader__.load({
  id: 'dsh-metainfer-research-lab',
  factory(require) {
    const React = require('react');
    const h = React.createElement;
    const PANEL_ID = 'metainfer-research-lab';
    const NS = 'metainferLab';

    return {
      inject: ['slots', 'locale', 'timer', 'uiWorkspace'],
      apply(ctx) {
        ctx.effect(() => ctx.locale.register(NS, { zh, en }), 'metainfer-research-lab: dictionaries');
        const t = ctx.locale.bind(NS);
        ctx.slots.inject('main', () => ctx.slots.register(
          { name: 'main', key: PANEL_ID, locale: NS, inject: () => ({ t }) }, MetainferLabPage));
        ctx.slots.inject('sidebar.panellist', () => ctx.slots.register(
          { name: 'sidebar.panellist', id: PANEL_ID, order: 20, locale: NS,
            label: () => t('panel') }, MetainferLabIcon));
      },
    };
  },
});
```

- All visible copy goes through `ctx.locale`; `label: () => t('panel')` uses a thunk so it re-projects automatically on language switch.
- Styles: class prefix `rl-`, only `--dsw-alias-*` tokens; inside the panel use a `<style>` element cleaned up on unmount, or `styles.insert`.
- Components must render defensively (a crashing slot entry blanks the whole block); wrap the outside in an ErrorBoundary.

---

## 2. Information architecture

```
MetaInfer Research Lab (main panel)
├── Top bar: project / repo / resource chips / manual·auto · AutoStatusChip · ExpertChip · project chat · ⋯ project menu · replay · Step
├── Status banner (as needed): auto-mode pause reason, capacity alert, storage error
├── Project tabs (URL: ?project=<id>&tab=<tab>&node=<id>)
│   ├── DAG: task list on the left / canvas in the centre / inspector on the right / activity log
│   ├── Observability: queue / Observer / failure clusters / timeline / evidence / disputes / retrospective / review
│   ├── Experts: catalog and project roster, lifecycle, override editing, budgets, recent decisions
│   ├── Dashboard: scripts, refresh, layout and chat
│   ├── Settings: project config / auto budget / models / migration phases 2/3
│   ├── Session records: Copilot sessions, node execution records, cycle / expert runs
│   └── Audit·disputes: hypothesis ledger, high-review decision chain, disputes
├── Drawers: node conversation / events / Git history
└── Modals: new-project wizard, add successor, run details, confirm dialogs
```

### 2.1 Tab contract

| Item | Contract |
|---|---|
| Default tab | `dag`; the default tab carries no `tab` parameter |
| Deep links | In-panel navigation writes `?project=<id>&tab=<tab>&node=<id>`; in-panel forward/back restores tab and node |
| Startup restore | At plugin boot, read the URL and auto-select the Lab main panel; read once more after page mount, to cover standalone panel mount timing |
| Refresh fallback | The last route is written to `localStorage['metainfer:last-route']`; restored when URL parameters are missing (e.g. after a login 303); cleared when the user goes back to the project list |
| Lazy mounting | Tab content mounts only on first visit (`mountedTabs`), not hidden with CSS; switching tabs doesn't re-request `/state` |
| Accessibility | `role="tablist"` / `role="tab"` / `role="tabpanel"`; ←/→/Home/End switch tabs; visible focus |
| Settings entry | No settings button in the top bar; config lives only on the `Settings` tab. The expert catalog likewise lives only on the `Experts` tab |
| Experts entry | Expert management is promoted to a top-level `Experts` tab; the settings tab no longer duplicates the expert catalog |
| Budget | The DAG first screen is still bound by `MAX_RENDERED_NODES` windowing and the 5 MiB state budget; other tabs request on demand |

### 2.2 Tab responsibilities

- **Settings**: project config (advisor / auto / resource pools / reviewers / modelOptions / prompts / placement), models, and the migration phase 2/3 switches. Before advancing a phase, S14 parity must be ticked explicitly; it advances only one step at a time, with the event `project/migration_advanced`. Settings exists only as a page, no longer as a dialog or a copy of the expert library.
- **Session records**: `/copilot` sessions + the `/runs` run ledger + node `attempts`; filterable by node; sessions can open native chat or "Open trajectory in DSH". By default each section renders at most 10 entries, and `Show more` adds 10 each time, so large projects don't spread out all at once.
- **Audit·disputes**: projects the hypothesis ledger from `ledger/open|confirm|rule_out` events; the high-review chain reads `resolvedBy` / `rationale` from `node/high_review_resolved` and shows nodes awaiting a ruling; disputes reuse `DisputeTablePanel`; each row can jump back to the DAG node.
- **Observability**: failure clusters aggregated by `errorCode` / `causeId`, plus the failure timeline and the Observer's stall attribution.

---

## 3. Wireframes

### 3.1 Empty state (no project yet)

```
┌──────────────────────────────────────────────────────────────────────────────┐
│  ◈ MetaInfer Research Lab                                             [＋ New project]  │
├──────────────────────────────────────────────────────────────────────────────┤
│                                                                              │
│                    ┌──────────────────────────────────────┐                  │
│                    │  ◈  Turn research into a reviewable experiment DAG │          │
│                    │                                      │                  │
│                    │  MetaInfer Research Lab needs a Git repo bound. │                  │
│                    │  Each experiment node gets its own worktree │                  │
│                    │  and its own agent session.            │                  │
│                    │                                      │                  │
│                    │  Repo path  [ ~/work/my-research  ]  📁 │                  │
│                    │  Project name [ my-research        ]  │                  │
│                    │                                      │                  │
│                    │            [ Validate and create project → ] │           │
│                    └──────────────────────────────────────┘                  │
│                                                                              │
│   Existing projects:  · LLM-finetune-0721   · scRNA-clustering                │
└──────────────────────────────────────────────────────────────────────────────┘
```

### 3.2 Workbench (manual mode)

```
┌──────────────────────────────────────────────────────────────────────────────────────────────────┐
│ ◈ MetaInfer Research Lab  [LLM-finetune-0721 ▾]   repo: llm-exp  main@3f2a1b0  [Manual|Auto]  [Step ▶] │
│                                          GPU 1/2 · nodes 8/60 · cycle 12   [⚙]                    │
├──────────────┬───────────────────────────────────────────────────────────────┬───────────────────┤
│ Pending (2) ⏳ │            ┌──────────┐        ┌──────────┐                   │  n-0007  ridge  │
│ ? n-0012 ... │            │ n-0001   │───────▶│ n-0003   │──┐                │  ─────────────    │
│ ? n-0013 ... │            │ baseline │        │ lr-sweep │  │                │  Status: completed │
│ Planned (2)   │            └──────────┘        └──────────┘  │                │  Prompt [Edit]    │
│ ● n-0010 ... │                                    │        │                │  ┌─────────────┐  │
│ ● n-0011 ... │            ┌──────────┐             ▼        ▼                │  │…            │  │
│              │            ┌──────────┐             ▼        ▼                │  └─────────────┘  │
│ Completed leaves (1)│      │ n-0002   │        ┌──────────┐ ┌──────────┐     │  Git: dshex/…     │
│ ✓ n-0007 ... │            │ seed-42  │───────▶│ n-0005   │ │ n-0008 ◐ │     │  base 3f2a1b0     │
│              │            └──────────┘        │ lr×bs    │ │ lora-r16 │     │  head 9c1e0f2     │
│ Failed (0)    │                                └──────────┘ └──────────┘     │  [View chat] [Add successor]│
│ Cancelled (0) │                                                               │                   │
├──────────────┴───────────────────────────────────────────────────────────────┴───────────────────┤
│ Activity log ▾   12:03 step → created 2 nodes, started 1 node   11:58 advisor → suggested lora-r16 ... │
└──────────────────────────────────────────────────────────────────────────────────────────────────┘
```

### 3.3 Auto mode + pause banner

```
│ [Manual|Auto●]  Auto running · cycle 12/50 · running for 01:24:30   [Stop]                          │
├──────────────────────────────────────────────────────────────────────────────────────────────────┤
│ ⚠ Auto mode paused: no new progress for 3 rounds in a row.  [Continue]  [Back to manual]              │
```

### 3.4 Node inspector + chat drawer

```
┌──────────────┬──────────────────────────────┬───────────────────────────────────────────────────┐
│  Task list    │        DAG canvas             │ Chat: n-0007 ridge-sweep            [Sealed🔒] [×] │
│              │                              │ ─────────────────────────────────────────────────  │
│              │                              │  User  ▶ Run node: sweep ridge on seed-42…          │
│              │                              │  Agent ▸ First I'll check the repo structure…       │
│              │                              │    ⚙ bash  "ls -la"                    [Expand]      │
│              │                              │    ⚙ edit  src/train.py                [Expand]      │
│              │                              │  Agent ▸ Training done: val_loss 0.84 → 0.79…       │
│              │                              │  ✅ structured_output  report submitted             │
│              │                              │ ─────────────────────────────────────────────────  │
│              │                              │  This node already has successors; conversation and worktree are sealed read-only. │
│              │                              │  [Chat] [Events] [Git history]                     │
└──────────────┴──────────────────────────────┴───────────────────────────────────────────────────┘
```

---

## 4. Top bar

| Area | Element | Behaviour |
|---|---|---|
| Left | Icon + `MetaInfer Research Lab` | Click to go back to the project list/empty state |
| Left | Project switcher dropdown | Lists all projects + "＋ New project"; resets panel state on switch |
| Centre | Repo chip | `repo name · baseBranch@short baseCommit hash`; hover shows the absolute path, click copies |
| Centre | Mode segmented control | `Manual / Auto`; switching to auto pops a confirmation (showing budget/cost hints); switching to manual stops the auto loop |
| Centre | Integration mode chip (confirm tier) | `Auto-accept / Human confirmation`; with `Human confirmation` it shows an `N pending` badge, click to jump to the left column's "Pending" group |
| Centre | `Step ▶` (manual mode only) | Triggers one cycle; disabled with a spinner while `cycleInFlight`; shows a summary toast/inline when done |
| Centre | Auto controls (auto mode only) | Running: `cycle n/max · duration` + `Stop`; paused: `reason` + `Continue` + `Back to manual`; `waiting`: `Waiting for human confirmation N` + Stop |
| Right | Resource chips | Each resource pool `gpu 1/2`; over-allocation is impossible (Host validates), and the chip turns warn-coloured when exhausted |
| Right | Node count | `nodes 8/60`, turns warn-coloured near the limit |
| Right | Seven actions | Manual/Auto · AutoStatusChip · ExpertChip (expert panel) · project chat · ⋯ project menu · replay · Step; there are no longer separate observability/Dashboard/run records/settings/trajectory buttons |

**Size budget**: the top bar is fixed at two rows and no longer wraps as controls are added. Row one (`.rl-topbar`) is 42px, row two (`.rl-topbar-tabs`, with 7 tabs and "project chat/replay" on the right) is 30px; so the canvas top edge is at 72px instead of the old 131px. Controls are uniformly 24px high, chips 20px, spacing 4–6px; the branch chip collapses below 1720px, and the full name/branch/resources stay in the project-name tooltip. Auto status, node budget and running count merge into one clickable status cluster that goes to the settings tab to view the budget. Only narrow screens compress, and main actions are never hidden to make room.

**Semantic hint for Step** (hover tooltip): "one expert-panel review (may add nodes) + one scheduler decision (may start nodes)".
After Step completes, a `cycle` summary is inserted into the activity log and the top bar briefly shows `+2 nodes / +1 started`.

---

## 5. Left task column

- Six collapsible groups (local UI state, not persisted):
  - **Pending proposed** (only shown in the confirm tier): ascending by proposal time; rows show parent node + proposal summary;
    hover shows `✓ Approve` / `✕ Reject`; click selects and edits in the inspector. **These nodes take no resources and don't block other nodes' execution.**
  - **Planned**: ascending by creation time; rows show needs chips; hover shows a "Start now" button (the Host still validates resources).
  - **Running**: by start time; shows elapsed time + needs; hover shows "Interrupt".
  - **Completed leaves (active leaves)**: `completed && children==0`, descending by completion time; shows short commit hash and whether reviewed.
  - **Failed**: shows an error summary.
  - **Cancelled**: collapsed by default.
- Clicking a row = selecting that node: the canvas centres and highlights the ancestor/descendant path, and the right column shows the inspector.
- Below 1100px panel width the left column collapses to an icon strip (hover expands a popover); below 900px the right column becomes a bottom drawer (the MVP may only guarantee ≥ 1024px, no mobile).

---

## 6. DAG canvas

### 6.1 Rendering approach

- Two layers: the bottom `<svg>` draws edges (bezier + arrow marker), and the top layer has absolutely positioned node cards (HTML divs, convenient for text ellipsis/buttons/hover).
- The outer `div` uses `transform: translate(px) scale(z)` for pan/zoom; canvas size is the node bounding box + 80px padding.
- **Layout algorithm** (no external dependencies):
  1. `depth(node) = parent ? depth(parent)+1 : 0` (the DAG is acyclic, so with a single parent this is the tree depth).
  2. Layer by depth; order within a layer follows parent order + creation time, for stability.
  3. x = layer * (cardW + 64), y = index * (cardH + 32) + centring offset; children of the same parent are laid out contiguously.
  4. Layout results are cached (node id → position); when nodes/edges change, recompute only the changed part or everything (full recompute is fast enough with ≤100 nodes).
- Zoom: `0.25 ~ 1.5`, the wheel zooms around the pointer; buttons `+ / − / Fit to canvas`; opening a project fits automatically the first time.
- Pan: background drag (pointer events); two-finger trackpad scroll = pan, Ctrl+wheel = zoom (optional in MVP).

### 6.2 Node card

```
┌────────────────────────────────┐
│ ● n-0007  ridge-sweep       🔒 │   ← status dot + id + title + seal lock
│   seed-42 → sweep ridge regularization │   ← parent node title / prompt summary (1 line with ellipsis)
│ [GPU×1] [9c1e0f2] [2 turns]    │   ← resources / short commit hash / conversation turns
└────────────────────────────────┘
```

| Status | Visual (token) | Motion |
|---|---|---|
| proposed (pending) | Dashed border `--dsw-alias-state-warn-primary`, status dot in the same colour, `?` badge at top right | None |
| planned | Border `--dsw-alias-border-l2`, status dot `--dsw-alias-label-tertiary` | None |
| running | Border/status dot `--dsw-alias-brand-primary`, thin bar on the left | Breathing dot animation (off under `prefers-reduced-motion`) |
| completed | Status dot `--dsw-alias-state-success-primary` | None |
| failed | Status dot `--dsw-alias-state-error-primary`; with `error.stage==='timeout'` also a `⏱ Timed out` badge | None |
| cancelled | 40% opacity overall + strikethrough title | None |
| sealed | 🔒 at top right, border `--dsw-alias-border-l3` | None |
| selected | Outer ring `--dsw-alias-brand-primary` 2px + shadow | None |

- hover: quick actions appear at top right (proposed=✓approve/✕reject; planned=▶start; running=⏹interrupt; completed unsealed=💬continue conversation).
- Double-click: opens the chat drawer (proposed/planned nodes have no session → opens the inspector; proposed opens the "proposal edit" view).
- When a node is selected: ancestor/descendant path edges are highlighted and unrelated nodes drop to 0.45 opacity; clicking empty space deselects.

### 6.3 Canvas empty states / hints

- Project just created (only a planned root node): "Root node ready: edit the prompt and click ▶ Start, or click Step to let the expert panel/scheduler decide".
- Completely empty (shouldn't happen): "No nodes, check project state" + refresh.
- Legend at bottom right (collapsible): status colours + resource chips + meaning of 🔒.

---

## 7. Node inspector (right column, 360px)

Shows different sections and actions by status:

| Section | Contents | Editable when |
|---|---|---|
| Header | Title, status pill, creator (user/advisor), node id; for proposed shows "awaiting human confirmation" countdown/age | proposed/planned can change the title |
| Proposal info (proposed only) | advisor rationale, expectedInfoGain, proposal run link, the parent head at proposal time | read-only |
| Prompt | textarea + save/reset; character count | proposed/planned |
| Resource needs | key-value chip editor (keys limited to the project's resource pool keys) | proposed/planned |
| Completion criteria | text | proposed/planned |
| **Execution time limit** | `timebox` picker (5/10/30/60/custom minutes, max `maxNodeTimeoutMs`); while running shows "mm:ss remaining · will be terminated deterministically on time"; failed(timeout) shows the termination timeline | proposed/planned editable |
| Git | branch, worktree path (copy), base/head commit, tag, number of changed files | read-only |
| Report | Structured report: summary / metrics table / changes / reproduce / next / risks; shows the text report when not structured | read-only |
| Follow-up conversation | Summary of the last N user→assistant turns + new commits | read-only |
| Error | error message + stage + time; timeouts additionally show: `termination` (killed PIDs/jobs, whether GPU was freed, whether verified clean), GC postmortem link | read-only |
| Times | created/started/completed/sealed | read-only |

**Action matrix**:

| Node status | Buttons |
|---|---|
| proposed (pending) | `✓ Approve` (goes to planned, may seal the parent at the same time), `✕ Reject` (deletes the proposal), `Edit prompt`, `💬 View parent conversation` |
| planned | `▶ Start now`, `Edit prompt`, `✕ Cancel` |
| running | `⏹ Interrupt`, `💬 View conversation` |
| completed (unsealed) | `💬 Continue conversation`, `＋ Add successor`, `✕ Discard` |
| completed (sealed) | `👁 View conversation (read-only)`, `＋ Add successor (fork from this baseline)` |
| failed | `↻ Retry`, `💬 View conversation`, `✕ Cancel` |
| cancelled | Read-only display only (no "Delete" action; node records are kept forever to avoid breaking the "sealing is derived from children" invariant) |

Every disabled button must have an explanatory tooltip (e.g. "Not enough resources: GPU 0/1 available", "This node is sealed", "The parent is running, approve later").

**"Approve proposal" interaction**: check the parent's status before approving; if the parent head changed during the proposal, the UI shows
"Parent baseline updated: {old} → {new}; after approval it will fork from this new baseline", and submits `node.approve` after the user confirms.
Rejection asks for a second confirmation (hint: "the proposal will be deleted, and the parent stays available for continued conversation").

**"Add successor" modal**:

```
＋ Add a successor experiment on n-0005
The parent will be sealed after creation (worktree tagged, conversation becomes read-only).
Title   [ ridge × batch-size interaction      ]
Task prompt
┌──────────────────────────────────────────────┐
│ On the parent baseline, fix the other hyperparameters and sweep ridge… │
└──────────────────────────────────────────────┘
Resource needs  [gpu ▾][1] [＋]
Time limit  [10 minutes ▾]   (forcibly terminated on time by the lab's script, no agent is asked)
Completion criteria  [ val_loss clearly below 0.84 and the reproduce command written in the report ]
                              [Cancel]  [Create node]
```

Created as `planned`, not started automatically (waits for the scheduler/the user to click start).

---

## 8. Chat drawer

- How to open: double-click a node / inspector button / node link in the activity log. Slides in from the right, 560px wide (draggable between 420–900px), Esc closes.
- Data: `GET api/metainfer-research-lab/transcript?projectId&nodeId&afterSeq` (relative URL), full on open, then polled incrementally by `seq` (1s);
  conversation content is read by the Host from `ctx.sessionQuery.readSession/readSurface` and converted into slim rows, so the client never touches raw events.
- Row types:
  - `user`: task prompt / user follow-up messages.
  - `assistant`: body (preformatted text; minimal rendering of ``` code blocks and lists, no markdown library).
  - `tool`: collapsed by default to one line `⚙ bash · command summary`, click to expand arguments and results (results over 4KB truncated + "View full" payload paging).
  - `report`: `structured_output` succeeded → rendered as a report card (summary + metrics table).
  - `error`: red row (turn error / tool failure).
- Bottom input box (unsealed leaves only):
  - placeholder: "Continue talking with this experiment agent (will occupy resources again: GPU×1)"
  - `Cmd/Ctrl+Enter` sends; after sending the status becomes running, and when done it refreshes automatically and commits a new version.
  - Sealed nodes: show a read-only banner, and the input box is replaced by "This node is sealed".
- Tabs: `Chat`, `Events` (node event stream), `Git` (commit list of `base..head` + `git show --stat` summary + copy command).

---

## 9. Activity log (bottom)

- One line high when collapsed: shows the latest event; about 180px when expanded, scrollable.
- Row contents: time, type icon, summary (`Created n-0010 "lora r16"` / `Started n-0009` / `advisor run done: 2 proposals / 1 rejected` / `Auto mode paused: noProgress`), clickable to jump to the node or open the run details.
- Timeout rows: `n-0009 terminated on timeout (10min): killed 3 processes / 1 job / GPU released`, `GC postmortem done: suggests split_into_smaller_nodes`, highlighted in warn colour on failure.
- "Run details" modal: role (advisor / scheduler / **gc**), model, duration, stopReason, input snapshot (collapsible formatted JSON), structured output, rejected proposals and reasons, raw text fallback; timeout/GC runs additionally show the reaper report, postmortem and leftover.
- Refresh: pulls `events?after=seq` incrementally with state polling; auto-scrolls to the bottom (paused when the user scrolls up).

---

## 10. Manual / auto mode interaction

| Action | Precondition | Result |
|---|---|---|
| Click `Step` | Manual mode, no cycle in progress | POST `project.step`; button spinner; on return the top bar flashes a summary + log appended |
| Switch to auto | No cycle in progress (otherwise hint to wait/finish first) | Confirmation modal (shows maxCycles/duration/node limit, warns about model costs) → POST `auto.start` |
| Click "Continue" after an auto pause | reason is recoverable | POST `auto.start` (resets idle/error counts, keeps total budget counts) |
| Approve/reject a pending proposal | Node is proposed | POST `node.approve` / `node.reject`; doesn't affect running nodes; schedules the next round automatically when done (the confirm-tier auto loop resumes from `waiting`) |
| Click "Stop"/switch to manual | — | POST `auto.stop`; a cycle in progress may finish, but no next round is scheduled |
| `Step` hidden while auto mode runs | — | Avoids two entry points; shown only in manual mode |
| Page closed/hidden | — | Polling pauses; the Host auto loop **does not depend on the page** and keeps running |

The confirmation modal copy must be explicit: "Auto mode will keep calling models and using resources; it pauses automatically when any of the limits 50 cycles / 6 hours / 60 nodes is reached."
All dangerous operations (interrupting a running node, discarding a node, deleting a project) require a second confirmation.

---

## 11. New-project wizard

Two steps (MVP has no paging animation, left-right layout):

**Step 1 · Bind a Git repo**
- Repo path: text input + `📁 Choose directory` (client `ctx.uiWorkspace.pickDirectory()`) + `Validate` button.
  - The Host returns `{ok, repoRoot, branches[], defaultBranch, baseCommit}` or a clear error (not a git repo/bare repo/no commits).
  - After validation shows the repo name, default branch and current commit; the user can pick a base branch (dropdown) or keep the default.
- Project name: defaults to the repo directory name, editable.
- If no repo is chosen → the "Create" button is disabled, with the hint "MetaInfer Research Lab must be bound to a Git repo".

**Step 2 · Research setup**
- Research goal / hypothesis `brief` (textarea, required, ≤ 4000 chars).
- Root node prompt (textarea, prefilled template; required).
- Resource pools: key-value editor (default `gpu: 1`), + add resource key.
- Concurrency limit `maxRunningNodes` (default 4), node limit (default 60).
- **Default execution time limit** `nodeTimeoutMs` (default **10 minutes**, changeable to 5/10/30/60/custom minutes) and **per-node limit** `maxNodeTimeoutMs` (default 4 hours).
- Models for the three roles: a `Use default model` switch (on by default); when off, fill in provider/model/reasoningEffort.
- **New-node integration mode**: radio `Auto-accept (auto)` / `Human confirmation (confirm)`, default auto; in confirm mode a note below says "pending proposals do not block execution of other nodes".
- Advanced (collapsed): prompt overrides, auto-mode budget, `advisor.maxPendingProposals` (default 20).
- Create → `POST /api/metainfer-research-lab/projects` (same route as the list GET) → panel switches to the workbench; the root node is already `planned`.

---

## 12. Data interfaces (Host side, `ctx.connection.fetch.register`)

> All are same-origin routes; **paths registered by the Host start with `/api/`** (consistent with DSH's `dsh-client-ui-deliverables`:
> `{ path: '/api/present.host', ... }`); **the Client uses relative URLs without the leading `/`** (`fetch('api/metainfer-research-lab/state')`),
> so it also works in deployments with a mount prefix. The Host plugin's full dependency declaration is
> `export const inject = ['connection','storageDomain','agents','agentPresets','subagents','sessionQuery','sessions','sandboxPolicy','agentDefaultModel','subprocess']`
> (missing any one makes the corresponding capability unavailable at activation; to let the plugin load in profiles missing a service, use `ctx.inject([...])` for an optional branch).
> Each route is registered with
> `ctx.connection.fetch.register({ path, methods, requestBody:'buffered', fetch })`; routes sit behind the Connection auth fence.

| Route | Method | Parameters | Returns |
|---|---|---|---|
| `/api/metainfer-research-lab/projects` | **GET + POST** (registered once, `methods:['GET','POST']`) | GET list; POST `{name, repoPath, brief, baseBranch?, initialPrompt, config, prompts?}` | GET `{projects:[...]}`; POST `{projectId}` or `{ok:false,error}` |
| `/api/metainfer-research-lab/repo` | GET | `?path=` | `{ok, repoRoot, branches, defaultBranch, baseCommit}` or an error |
| `/api/metainfer-research-lab/state` | GET | `?projectId=&revision=` | Full state; returns `{unchanged:true}` when `revision` hasn't changed |
| `/api/metainfer-research-lab/events` | GET | `?projectId=&after=` | `{events:[...], next}` |
| `/api/metainfer-research-lab/transcript` | GET | `?projectId=&nodeId=&afterSeq=` | `{rows:[...], nextSeq, running}` |
| `/api/metainfer-research-lab/runs` | GET | `?projectId=&runId=` | run details (with input snapshot/output/rejections) |
| `/api/metainfer-research-lab/commands` | POST | `{type, ...}` | Command result (see below) |

**Command types**:

| type | Payload | Effect |
|---|---|---|
| `project.step` | `{projectId}` | Run one cycle manually |
| `auto.start` | `{projectId}` | Start the auto loop and set `project.mode='auto'`; "Continue" after a pause uses this command too (resets idle/error counts, keeps total budget counts) |
| `auto.stop` | `{projectId}` | Stop the auto loop and set `project.mode='manual'` |
| `project.update` | `{projectId, config?, prompts?, brief?}` | Update config (incl. `advisor.acceptMode`, `advisor.maxPendingProposals`) |
| `project.delete` | `{projectId, removeWorktrees?}` | Delete the project (optionally cleaning worktrees; Git branches/tags kept by default) |
| `node.edit` | `{projectId, nodeId, title?, prompt?, needs?, successCriteria?, timeboxMinutes?}` | proposed / planned |
| `node.approve` | `{projectId, nodeId}` | Confirm tier approves a proposal: commit+tag seals the parent (if first), node moves to planned |
| `node.reject` | `{projectId, nodeId}` | Confirm tier rejects a proposal: deletes the proposal record, parent stays unsealed |
| `node.start` | `{projectId, nodeId}` | Manual start (the Host still validates resources; proposed cannot start directly) |
| `node.cancel` | `{projectId, nodeId}` | Cancel planned/running/failed |
| `node.retry` | `{projectId, nodeId}` | Failure retry: no `sessionId` (start-stage failure) → back to planned and restart; existing session → send a follow-up message (with error context) |
| `node.successor` | `{projectId, nodeId, title, prompt, needs?, successCriteria?, timeboxMinutes?}` | Add a successor manually (seals the parent; timebox defaults to the project default) |
| `node.message` | `{projectId, nodeId, text}` | Continue the conversation (unsealed leaves only) |
| `node.seal` | — | Not provided: sealing can only be triggered indirectly by "create successor" |

**Unified response**: `{ok:true, data}` or `{ok:false, error:{code, message, details?}}`; HTTP status 200 expresses business results.
All commands go through methods of the Host's `ctx.metainferLab` service (the UI and future agent tools share one implementation).

**Polling strategy**:
- When the panel is visible and `document.visibilityState==='visible'`: `state` 1.5s; `transcript` (when the drawer is open) 1s; `events` 2s.
- All polling pauses while the page is hidden; pull once immediately when it becomes visible again.
- Request failure: exponential backoff (1.5 → 3 → 5s cap), with "Connection lost, retrying" shown at the top; cleared on success.
- Each request carries an `AbortController`, aborted when switching projects/closing the drawer.

---

## 13. Visual spec

| Use | Token |
|---|---|
| Panel background | `--dsw-alias-bg-base` |
| Top bar/left column/inspector background | `--dsw-alias-bg-layer-1` |
| Card/input background | `--dsw-alias-bg-layer-2` (overlays `-bg-overlay`) |
| Border (default/emphasis) | `--dsw-alias-border-l1` / `--dsw-alias-border-l2` |
| Primary/secondary/auxiliary text | `--dsw-alias-label-primary` / `-label-secondary` / `-label-tertiary` |
| Brand/selected/link | `--dsw-alias-brand-primary` / `--dsw-alias-link` |
| Status: running | `--dsw-alias-brand-primary` (or `-state-business-primary`) |
| Status: success/completed | `--dsw-alias-state-success-primary` |
| Status: waiting | `--dsw-alias-state-warn-primary` |
| Status: failed | `--dsw-alias-state-error-primary` |
| Status: cancelled/idle | `--dsw-alias-state-idle-primary` |
| Edges | `--dsw-alias-border-l2`; highlighted edges `--dsw-alias-brand-primary` |
| Code/hash | `font-family: ui-monospace, SFMono-Regular, Menlo, monospace` |

- Font sizes: titles 14, body 13, auxiliary 12, hash/chip 11; spacing 4/8/12/16/24.
- Corner radius: cards 10px, chips 6px, buttons 8px.
- Both light and dark themes must be verified (DSH switches via `body[data-ds-dark-theme]`).
- Icons: hand-drawn SVG (DAG fork icon), coloured with `currentColor`; the sidebar entry uses the brand colour when active.
- Motion: 2s breathing dot on running nodes; drawer slides in over 160ms; all off under `prefers-reduced-motion`.

---

## 14. Multi-language and plugin metadata

- The Client dictionary is embedded in `client.js` (`zh` is the source of the key set, `en` fully corresponds), namespace `metainferLab`; all strings go through `t()`.
- `package.json` exports `./locale/*.json`, and the files only hold plugin display metadata:
  - `locale/zh.json`: `{"meta":{"title":"MetaInfer Research Lab · 科研实验台","description":"用动态 DAG 组织科研实验：每个节点绑定独立 git worktree 与 subagent，专家组生长计划、调度器分配资源，支持手动 Step 与自动挡。"}}` (Chinese metadata: "Research Lab"; "Organize research experiments as a dynamic DAG: each node binds an independent git worktree and subagent, the expert panel grows the plan, the scheduler allocates resources, supports manual Step and auto mode.")
  - `locale/en.json`: the English equivalent.
- Plugin icon: `icon.svg` (original DAG fork graphic, < 256 KiB, exported with the package as `./icon`).

---

## 15. Empty/error/edge states

| Scenario | UI |
|---|---|
| No projects | §3.1 empty state + list of existing projects |
| Repo validation failed | Inline error in the wizard (not a git repo / bare / no commits / path unreadable) |
| Deployment sandbox is read-only | Red top banner "This deployment forbids file writes; the lab cannot execute nodes" + settings guidance |
| Subagent capacity alert | Shown only when `ACTIVATION_LIMIT_REACHED` actually happens (momentary concurrency too high in one activation tree); suggests checking `maxActiveSubagents` in Settings → Subagent (default 8, normally enough) |
| Auto mode paused | Yellow banner + reason text + continue/switch to manual |
| Auto mode `waiting` (confirm tier) | Blue/neutral banner "Waiting for human confirmation of N proposals; approved nodes keep executing" + "View pending" button; running nodes unaffected |
| Pending proposals pile up | Banner when pendingProposals ≥ `maxPendingProposals`; the advisor pass stops producing new proposals until a human handles them |
| Node timeout (normal path) | Node card turns red with a `⏱ Timed out` badge; inspector shows the termination timeline and "partial report"; activity log shows "deterministic termination + GC postmortem"; auto mode not paused |
| Reaper verification failed (leftover processes/GPU) | Red banner "Leftovers after termination: …" + `needsAttention` + auto mode paused + "Clean now" (triggers the deterministic reaper again)/"View GC" |
| Storage write failure | Red banner + auto mode paused; further operations blocked until recovery |
| Polling interrupted | Small text in the top bar "Connection lost, retrying…" |
| Slot component exception | ErrorBoundary shows "Panel rendering error" + retry button, so the whole slot isn't blank |
| Project deleted (multiple tabs) | Fetch gets 404 → back to the project list with a hint |

---

## 16. Implementation file structure (suggested)

```text
Repo root (the plugin is the repo)
  package.json                 # dsh.bundle.patch (array) + dsh.client + exports/files
  cordis.patch.yml             # host plugin row
  presets.patch.yml            # 4 @deepseek-ai/dsh-agent-preset rows
  index.js                     # Host apply: inject, routes, services, lifecycle
  host/
    domain.js                  # storageDomain spec + ProjectStore
    git-engine.js              # exec spawn wrapper + worktree/commit/tag
    orchestrator.js            # cycle / auto / budget / locks
    node-runner.js             # node lifecycle + subagent calls
    advisor.js  scheduler.js   # snapshot + validation + activation
    snapshot.js  prompts.js    # snapshot building / prompt templates
    http.js  commands.js        # routes + command dispatch
  client.js                    # Client bundle (can be generated by concatenating client/src/*.js)
  client/src/
    page.js topbar.js rail.js canvas.js node-card.js inspector.js
    drawer.js activity.js create-wizard.js settings.js run-modal.js
    api.js layout.js poll.js locale.js error-boundary.js
  locale/en.json  locale/zh.json  icon.svg
  scripts/build-client.mjs     # no build dependencies: concatenates into client.js in import order (or maintain a single file by hand)
```

- The Client does not allow arbitrary npm imports, so **no build chain is introduced**: `client.js` can be hand-written as a single file (MVP kept to ~2–3k lines),
  or a 20-line concatenation script merges `client/src/*.js` (in import order → a single IIFE), with zero runtime dependencies on the Client side.
- Host-side dependencies: Node built-in modules + services injected by DSH (via `inject`) + **`zod`** (for the storageDomain value schema).
  `zod` is declared in the bundle `dependencies`; a local link install won't install dependencies for us, so M0 first runs `pnpm install` once in this directory
  (the resulting `node_modules/zod` is resolved by the plugin process via the real path). **Do not** import any `@deepseek-ai/dsh-*` package:
  the local bundle is a link install, and Node can't resolve the DSH install directory.
- All node/controller sessions are created with `origin:'subagent'` and not shown in DSH's sidebar; users enter from the MetaInfer Research Lab panel.

---

# Appendix: M3–V2 UI additions (2026-10-23)

- **Step/run records**: manual Step (spinner + summary), runs/cycles panel (2s polling, details JSON, rejected, lens/panelSize/usage), run links in the activity log.
- **Confirm tier**: proposed cards/candidate group, inspector approve/reject (confirm dialog), parent not sealed before approval.
- **Auto mode**: manual/auto switch + budget confirmation modal; running/paused/waiting chips (localized pause reasons, continue/stop, budget tokens).
- **Settings**: acceptMode, proposal/pending limits, auto budget (incl. maxTokens), default/max time limit, concurrency and resource pools, role models, reviewers editor, prompts; only on the settings tab, with no settings entry in the top bar anymore.
- **Failures/ops**: ↻ retry for failed nodes; project deletion (worktree cleanup checkbox); GC postmortem panel and gc run details.
- **V2 merge**: create-merge-node modal (multi-select 2–4 completed nodes), merge badge/multi-parent subtitle, running merge inspector (conflicted files, parent baselines, lastReport, ✓ Finish merge),
  and the conversation composer for running merges.
- **V2 review/tokens/push**: lens/review panel/token chips and details in runs; token display for nodes/auto mode/settings; project-menu modal for pushing branches/tags.
