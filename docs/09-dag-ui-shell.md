# DAG interaction shell (2026-11 refactor)

This doc describes the DAG page's **current interaction model**, and why it is no longer "list on the left + inspector on the right".

## 1. Layout

```
┌──────────────────────────────────────────────────────────┐
│ Top bar (project / resources / auto mode / tabs)         │
├──────────────────────────────────────────────────────────┤
│                                                          │
│   canvas (whole DAG, full screen width)                   │
│                                                          │
│   ┌ Node list (optional popover, closed by default)       │
│   └ Node details (double-click a node; several can open)  │
│                                                          │
└──────────────────────────────────────────────────────────┘
```

The workspace grid is now **one column**: the canvas. The left list and right inspector both moved into popovers,
so the canvas width is no longer squeezed by column widths, and the breakpoint problem "the list disappears below 990px" no longer exists.

## 2. Gesture table

| Action | Result |
|---|---|
| Click a node | Select (canvas highlight + related edges accented + unrelated nodes faded) |
| Double-click a node | Open the node's **detail popover** (brought to front if already open) |
| Right-click a node | Select and show the **node menu** (with nested submenus) |
| Right-click empty space | Canvas menu (fit view / zoom in / zoom out / clear selection) |
| Drag empty space | Pan; wheel zooms (anchored at the pointer) |
| Arrow keys | Pan; `+` / `-` / `0` zoom / fit |
| `Esc` | Close the menu; press again to clear selection |
| Toolbar "Node list" | Toggle the left popover (closed by default; no DOM when closed) |

**Double-click no longer opens the trajectory**: the trajectory is a low-frequency action and lives in the context menu (`View profile traces` /
`Open native session`).

## 3. The popover family

The three popovers share the same look and behaviour: translucent background + hairline shadow + draggable title bar + `✕` close.

| Popover | How to open | Features |
|---|---|---|
| Node list | Toolbar toggle | **Tabbed by status** (planned/running/completed/failed/candidate…), 200 entries per page per tab; translucent + 8px background blur |
| Node details | Double-click a node / menu "Open detail window" | 5 tabs: Overview / Edit / Execution / Report / Stats; resizable from bottom-right (minimum 360×220); `—` minimizes to a title strip; several can be open for comparison, click to bring to front |
| Context menu | Right-click | Supports submenus at any depth (`Priority ▸`), flips left when there is not enough room on the right; `Esc` / outside click / after running closes it |

### Node menu items (trimmed by status)

Common: Open details · Create child node · View files · View profile traces · Open native session · Copy node ID

| Status | Extra items |
|---|---|
| planned | ▶ Start node, Priority ▸ |
| running | ■ Cancel run, Continue conversation (merge nodes only) |
| completed (unsealed leaf) | Continue conversation |
| completed | Create merge node |
| proposed | Approve proposal / Reject proposal |
| failed | Retry, Upgrade model |
| cancelled | Retry |

The rules are centralized in one place, `nodeActionsOf({status, childCount, sealed, isMerge})`:
**the menu does not judge status by itself**, to avoid another drift from Host predicates like "parent nodes can also continue the conversation".

## 4. Event boundaries

The canvas container's wheel handler only zooms when **the target is not a popover**:

```js
target.closest('.rl-rail-window, .rl-node-window, .rl-dag-menu, .rl-canvas-toolbar, .rl-canvas-replay')
```

Otherwise scrolling inside a popover turns into canvas zoom (exactly the earlier bug). Likewise, the context-menu handler is attached to
the **container** rather than the `<canvas>`, so `preventDefault()` covers the whole canvas area.

## 5. Invariants (all guarded by probes)

1. All 10k nodes are drawn, not truncated to 300 (`dag-canvas-selftest`)
2. Pan/zoom never triggers a React re-render; only the zoom percentage updates, throttled (with a trailing flush)
3. Selection mounts no DOM card; popovers are the only detail carrier
4. The tab split is derived from the number of sections, and **the union covers every section exactly**, so nothing is left unrendered
5. The set of menu items = the output of `nodeActionsOf`, with no second place that decides
6. When the node list is closed it produces no DOM and takes no grid column

## 6. Restarting the service interrupts the current session (not an auto-mode stop)

`dsh web` hosts the running agent sessions. Restarting the process = killing the sessions, and the chat window shows
**"Task stopped"**: this is Host behaviour and unrelated to the plugin's auto mode (the auto mode pause text is
"Auto mode stopped after the Host restarted; confirm to continue"; the two are easy to confuse).

`scripts/restart-dsh.sh` therefore does two things:

1. **Waits until the port is really released** before starting: a killed process may leave a child holding `:3081`,
   and jumping the gun gets `EADDRINUSE`, which leaves a gap where "the old service is dead and the new one hasn't started"; during that time
   the page cannot connect and sessions have already been marked stopped;
2. **Cleans up leftover listeners** (`ss -ltnp` finds the pid on `:3081` and runs `kill -9`), so a second
   dsh instance doesn't fail to start.

Interrupting sessions cannot be avoided: loading new Host/plugin code requires a restart. In practice you should
**batch changes and restart once**, and announce it before restarting, rather than restarting after every change.

## 7. Popover consistency (unified shell)

Every popover on the page comes from the same `FloatWindow` shell, so look and capabilities are consistent:

| Capability | Implementation |
|---|---|
| Translucency + background blur | `background: bg-layer-1 @82%` + `backdrop-filter: blur(10px)` |
| Drag | Title bar pointer events (the button area does not trigger) |
| Resize | Bottom-right handle, minimum 320×200 |
| Minimize | `—` collapses to a title strip, `▢` restores; **double-clicking the title bar** toggles too (desktop window gesture; double-clicks on buttons don't trigger) |
| Close | `✕` |
| Bring to front | Click anywhere in the window (`onPointerDown`) → shared z counter +1 |
| Optional tabs | `tabs` / `tab` / `onTab` |

The four windows that use it:

1. **Node details** (double-click a node)
2. **Node list** (toolbar toggle, status tabs)
3. **History** (top-bar clock icon: change log + DAG replay)
4. **Change details** (WAL row → full record)

They all render in the same layer `.rl-node-windows` (`position: absolute; inset: 0`, `pointer-events: none`),
so bring-to-front compares across all four window kinds, and "node windows always cover the history window" cannot happen.

Consistency is guarded by probes: `wal-ui-selftest` asserts the history window has the `rl-node-window` class, a resize handle,
is draggable and minimizable; `node-window-selftest` does the same for the node list.
