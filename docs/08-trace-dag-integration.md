# 08 · DAG nodes ↔ profile traces: display and comparison

> Operator-facing feature description + implementation index. Follow-up requirement of issue #94:
> "after selecting a DAG node, open the traces it produced directly; allow several traces open at once for comparison".

## 1. Experience

### 1.1 Opening from a node (DAG → trace)

The node inspector (right side) gains a **Profile traces** section:

1. It scans the node's worktree for trace files (`results/**` etc.) and lists relative path + size;
2. Select one → **Open**: switches to the "Profile traces" tab and loads that trace;
3. Select ≥2 → **Compare selected**: switches tab, opens each one, and goes straight to the comparison table.

When there are no candidates it shows a clear empty state instead of making the user guess absolute paths.

### 1.2 Opening directly in the Profiler tab

The top of the Profiler tab gains an **Open from DAG node** picker: choose a node → list candidates → tick → open / compare.
Suits the flow "look at traces first, then decide which node to look at".

### 1.3 Comparing multiple traces

- Up to **8** traces open at once (`MAX_TRACES`); 2–3 columns are recommended for the comparison table;
- The comparison table **aligns by kernel name**; the first column is the baseline, and `Δ` is the time difference against the baseline;
- Each row highlights the fastest column; the header gives each trace's **total kernel time** and total Δ%;
- More than 200 rows are truncated (`COMPARE_MAX_ROWS`) with a "showing only the first N rows" hint.

## 2. Implementation

### 2.1 Host

| File | Responsibility |
|---|---|
| `host/profiler/node-traces.js` | `listNodeTraces(worktree)`: bounded walk (depth 4 / 4000 files / skips `.git` `node_modules`), **lists only `*.json.gz`** (operator decision 2026-11-23: this is the only packaging experiments actually produce), does not parse contents; `resolveNodeTracePath(root, relPath)`: the path must fall inside the worktree, otherwise `bad_request` |
| `host/profiler/compare.js` | `compareTraces(entries)`: pure function, aligns by kernel name, outputs columns / totals / rows (with `fastest`, `deltaPct`) |
| `host/profiler/store.js` | Open limit 3 → **8**; records `nodeId/projectId/relPath` provenance on open, returned by `list()` |
| `host/lab-service.js` | `nodeTraceCandidates(projectId,nodeId)` / `resolveNodeTrace(projectId,nodeId,relPath)` |
| `host/http.js` | `GET /trace?view=candidates`, `GET /trace?view=compare&traceIds=a,b`; `trace.open` supports `{projectId,nodeId,relPath}` |

Security boundary: scanning is read-only and does not follow symlinks; the open path is re-checked for containment, so the client cannot get files outside the worktree.

**Why filter by suffix instead of sniffing content**: deciding the type requires decompressing/parsing each file, which is slow and would stuff unindexable files into the list.
The listing stage only filters by suffix (`*.json.gz`); **validation happens at load time**: anything that is not a valid chrome trace raises an error
(`trace_invalid_json` / `trace_is_tarball` / `trace_invalid_gzip`).
Bare `.json` and `tar.gz` are never listed; calling `trace.open` on a tar.gz by relative path still yields `trace_is_tarball`.

### 2.2 Client

| Location | Behaviour |
|---|---|
| `NodeTraceSection` (inspector) | Fetches `view=candidates`, lists candidates, tick, open/compare |
| `ProfilerTab` | New node picker + candidate list + comparison table; the `request` prop takes over cross-panel requests |
| `Workspace` | Listens for the `metainfer:open-trace` window event → sets `traceRequest` + switches to the trace tab |

Cross-panel decoupling: the inspector holds no tab state and only calls `dispatchEvent`; Workspace is the only place that knows about tabs.
Event detail = `{ projectId, nodeId, relPaths[], at }`; `at` guarantees that picking the same batch of files again re-opens them.

## 3. Verification

```
node scripts/profiler-selftest.mjs       16/16  (parsing / degradation without Perfetto assets)
node scripts/profiler-host-selftest.mjs  20+ checks (candidate scan, out-of-bounds rejection, provenance, comparison alignment)
node scripts/profiler-ui-selftest.mjs    13 new checks (node section, tick to unlock, comparison table, Δ rendering)
```

Host cases cover: non-trace JSON filtered out, `node_modules` skipped, `../../../etc/passwd` rejected,
two traces from the same node with different ids, `compare` with fewer than two traces returns `bad_request`.

## 4. Known limitations

- Only `*.json.gz` is listed; bare json / tar.gz are not in the list (opening by relative path can still be tried; non-standard files fail).
- The list gives candidates by suffix, which does not mean they are valid traces; non-chrome traces fail on open (by design).
- Comparison aggregates by kernel **name**; kernels with the same name but different shapes are merged (see detail in the view).
- The Perfetto UI needs `npm run perfetto:fetch` to download it online; if missing, it falls back to the built-in viewer (the comparison table does not depend on Perfetto).

---

# Appendix: DAG canvas (10k nodes)

## 1. Why rewrite

The old canvas mounted one DOM card per visible node and **hard-truncated** to `MAX_RENDERED_NODES = 300`
(top-right hint "300/10000 in viewport"). At 10k nodes two problems hit at once: nodes **could not all be seen**,
and every pan/zoom made React re-render the whole card tree, so dragging visibly dropped frames.

## 2. New structure

A single `<canvas>` carries the whole graph; the DOM keeps only **the selected card** (so quick actions such as "Continue / Raise priority /
Retry" remain).

| Concern | Approach |
|---|---|
| Drawing | `buildDagScene()` compresses nodes/edges into a draw model with absolute coordinates (x-sorted array + neighbour table), built once per data change |
| Pan/zoom | Only changes `viewRef` (pan/zoom) and coalesces redraws with `requestAnimationFrame`; **React never re-renders**, and the zoom percentage updates at most 8 times/second |
| Visibility | `visibleDagItems()` binary-searches the x range, then filters by y; only cards in the viewport are drawn, **the data layer is always complete** (`scene.count === node count`) |
| Level of detail | With > 1400 nodes in the viewport or zoom < 0.35, only colour blocks and status bars are drawn (still all of them); titles/status text return automatically when zoomed in |
| Hit testing | `hitTestDag()` binary-searches the x-sorted array + rectangle test; click selects, double-click opens, arrow keys pan, `+/-/0` zoom |
| Highlighting | Selected node gets a bold outline, related edges get an accent colour, unrelated nodes get reduced opacity |

## 3. Verification (`scripts/dag-canvas-selftest.mjs`, 17 checks)

- The scene contains all **10000** nodes and 9999 edges;
- In the fit viewport, the visible set = the whole graph, and `paint()` **actually draws 10000 cards** (fill ≥ 10000), not 300;
- With 10k visible, text detail turns off automatically (`fillText === 0`), single frame < 120 ms (timed with a recording context);
- After zooming in, visible nodes drop to < 200 and text returns;
- Hit testing: hits at the centre, misses in gaps, misses outside the graph;
- After mounting: 1 canvas, **0 per-node DOM cards**, clicking selects the right node.

## 4. Trade-offs

- Hover no longer pops quick buttons (the DOM card is only for the selected node); hover shows an outline highlight, and one click brings up the full card and actions.
- Canvas colours follow `prefers-color-scheme` and do not read CSS variables (canvas needs concrete colour values).

## 5. Listing only nodes with traces

The Profiler tab's "Open from DAG node" no longer lists all nodes; instead the Host scans once for the nodes that
**actually produced `*.json.gz`** (`GET /trace?view=nodes&projectId=…`).

- The scan is **bounded + cached**: it only runs `stat` on nodes with a recorded worktree and skips missing directories;
  each worktree stops at its first trace hit (`stopAfter: 1`), concurrency 8, results cached for 120 seconds.
- The return value includes `nodeId / title / status / sample / latestMtimeMs`, sorted by newest trace first,
  and the front end uses it directly to fill the dropdown; after selection it goes through `view=candidates` to list files.
- When no node matches, the dropdown shows "No node has produced a trace" and the button stays disabled.

So out of 900 nodes only those with real data appear, and "picked a node only to find it has no files" no longer happens.

## 6. DAG context menu (slimming the right column)

The right column keeps only "look at details"; **actions on a node move into the canvas context menu**, and clicking runs the existing dialog/action:

| Location | Menu items |
|---|---|
| On a node | Create child node · View files · View profile traces · Open native session · Continue conversation · Retry · Upgrade model · Raise/lower priority · Copy node ID |
| On empty space | Fit view · Zoom in · Zoom out · Clear selection |

- The canvas calls `preventDefault()` in `onContextMenu`, suppressing the browser's default menu;
- Right-click first selects the node under the cursor (empty space clears the highlight), and the menu carries a line with the node id as an anchor;
- Clicking a menu item closes the menu immediately; a `pointerdown` outside the menu or `Esc` also closes it;
- **The Profile traces section in the right column is removed**: instead the menu's "View profile traces" → switches to the Profiler tab, preselects the node and lists its traces.

Tests (`dag-canvas-selftest`): right-click suppresses the default menu, hitting a node selects it, the menu has the three required items,
clicking an item runs the action and closes the menu, empty-space menu, Esc closes.

## 7. Node detail popover window (right column removed)

The right-column inspector is removed; instead **double-clicking a node opens a popover window** (`NodeDetailWindow`):

- One window per node, **several can be open at once** for comparison; double-clicking an already open one brings it to the front
- Windows behave like desktop windows: drag the title bar, resize from the bottom-right corner (minimum 360×220), `—` minimizes to a title strip, `✕` closes
- Content inside the window is split into tabs to avoid one endless scroll:
  `Overview · Edit · Execution · Report · Stats`
- The tab split is **derived by dividing the sections evenly** (`inspectorSectionIndexes(count)`),
  so adding a new piece of content never drops a section (a probe asserts the union covers every index exactly)
- Double-click no longer opens the trajectory: double-click = details, the trajectory is in the context menu (low-frequency action)
- The context menu gains "Open detail window", equivalent to double-click

CSS: `.rl-workspace-grid` goes from three columns to two (rail + canvas); the window layer `.rl-node-windows`
is absolutely positioned over the workspace with `pointer-events: none`, so only the windows themselves receive pointer events.

Tests: `scripts/node-window-selftest.mjs` (11 checks) cover tab rendering/switching, dragging, resizing,
minimize/restore, bring to front, close, and section-union completeness.

## 8. Node list becomes a popover

The always-on left list is removed in favour of a **popover that is closed by default** (`NodeRail` with `open`) that does not push the canvas:

- Canvas toolbar "Node list / Hide list" toggle; when closed, no DOM is rendered
- The popover is translucent (`bg-layer-1 @78%` + `backdrop-filter: blur(8px)`) with a hairline shadow
- Drag the title bar to move it, `✕` to close; it takes no workspace grid column (`position: absolute`)
- Inside it is **tabbed by status** (a tab only appears if nodes in that status exist), each tab shows a count, and each tab pages at 200 entries:
  `Planned 12 · Running 3 · Completed 480 · …`
- Switching tabs resets paging to 200, so scrolling far in "Completed" and then switching to "Failed" doesn't show only a few entries

Tests: `scripts/node-window-selftest.mjs` adds 7 checks (not rendered by default, can open, paged by status with correct counts,
switching tabs shows only that status, draggable, closable).
