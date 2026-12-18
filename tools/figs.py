# -*- coding: utf-8 -*-
import sys, os
sys.path.insert(0, os.path.dirname(__file__))
from archsvg import D, INK, MUTED

OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "architecture-diagrams")
os.makedirs(OUT, exist_ok=True)


def fig1():
    d = D(1680, 1080)
    d.zone(300, 90, 960, 930, "DSH Host process (Node.js, single process)", fill="#fbfdff", stroke="#bfdbfe", label_color="#1d4ed8")
    d.zone(40, 250, 240, 400, "User side", fill="#f8fafc", stroke="#cbd5e1", label_color="#475569")
    d.zone(1300, 90, 340, 930, "Remote sites (pclab27 / pclab19)", fill="#fffbf7", stroke="#fed7aa", label_color="#c2410c")

    # interfaces
    d.box(340, 190, 220, 84, "HTTP control plane", ["48 route() · 53 pair", "/api/metainfer-…"], fill="#f1f5f9", stroke="#64748b")
    d.box(600, 190, 240, 84, "Agent tool", ["metainfer_lab", "97 ACTION_ENUM"], fill="#f1f5f9", stroke="#64748b")
    d.box(880, 190, 220, 84, "MCP service", ["13 tools (1 write 12 read)", "3080 /mcp"], fill="#f1f5f9", stroke="#64748b")

    # hub
    d.box(580, 330, 320, 92, "lab-service (ctx.metainferLab)", ["project/DAG use cases · auth · event wait · dispatch entry"], fill="#dbeafe", stroke="#2563eb", tcolor="#1e3a8a", bcolor="#1e40af")

    # control
    d.box(400, 500, 250, 86, "orchestrator + auto", ["advisor / scheduler rounds", "auto 2s tick · six breakers"], fill="#eef2ff", stroke="#4f46e5")
    d.box(790, 500, 250, 86, "dispatch + admission", ["deterministic pick · broker lease", "envelope commits node.claim"], fill="#eef2ff", stroke="#4f46e5")
    d.box(400, 640, 250, 78, "runtime (node lifecycle)", ["hostStart · finish · cleanup"], fill="#eef2ff", stroke="#4f46e5")

    # state
    d.box(1080, 300, 160, 230, "State and evidence", [], fill="#f5f3ff", stroke="#7c3aed")
    d.text(1096, 350, "kernel/executor", 12.5, "#5b21b6", "700")
    d.text(1096, 370, "single-writer CAS · events", 11, MUTED)
    d.text(1096, 405, "store", 12.5, "#5b21b6", "700")
    d.text(1096, 425, "DAG / runs / events", 11, MUTED)
    d.text(1096, 460, "git-engine", 12.5, "#5b21b6", "700")
    d.text(1096, 480, "worktree · commit · tag", 11, MUTED)

    # agents
    d.box(400, 770, 330, 170, "DSH agent sessions", [], fill="#ecfdf5", stroke="#059669")
    d.pill(416, 820, 140, 30, "lab-controller", "#d1fae5", "#065f46", 11.5)
    d.pill(566, 820, 140, 30, "anchor shell", "#d1fae5", "#065f46", 11.5)
    d.pill(416, 862, 140, 30, "lab-worker", "#a7f3d0", "#065f46", 11.5)
    d.pill(566, 862, 140, 30, "lab-advisor…", "#a7f3d0", "#065f46", 11.5)
    d.text(416, 918, "13 presets; each attempt has its own session tree", 10.5, "#047857")

    # sandbox lane
    d.box(790, 740, 440, 200, "Sandbox lane (Host side)", [], fill="#fff7ed", stroke="#ea580c", tcolor="#9a3412")
    d.text(808, 790, "sandbox-backend", 12.5, "#9a3412", "700")
    d.text(808, 810, "preflight / prepare / exec / collect", 11, "#7c2d12")
    d.text(808, 838, "sandbox-runtime", 12.5, "#9a3412", "700")
    d.text(808, 858, "binding · operation ledger · lane", 11, "#7c2d12")
    d.text(808, 886, "sandbox-worker", 12.5, "#9a3412", "700")
    d.text(808, 906, "metainfer_sandbox tool boundary", 11, "#7c2d12")

    # remote
    d.box(1320, 160, 300, 100, "SSH + bridge.py", ["ssh_exec / ssh_upload", "single-request CLI, one JSON on stdout"], fill="#fff7ed", stroke="#ea580c")
    d.box(1320, 320, 300, 120, "opensandbox-cluster", ["Bun + Elysia + SQLite", "pools/nodes/bindings/leases/proxy"], fill="#fef2f2", stroke="#dc2626", tcolor="#991b1b")
    d.box(1320, 500, 300, 120, "OpenSandbox node", ["FastAPI + execd", "127.0.0.1:18090"], fill="#f0fdfa", stroke="#0d9488", tcolor="#115e59")
    d.box(1320, 680, 300, 150, "Docker containers + DCU", ["dcu_adapter allow-list", "renderD128/129 (pclab27)", "execd :44772"], fill="#f0fdfa", stroke="#0d9488", tcolor="#115e59")
    d.note(1320, 870, 300, "Both sites currently have gpuCapacity=0; GPU scheduling is paused by the admin. profile: pclab19 / pclab27.", 11, title="Current state")

    # browser
    d.box(56, 330, 210, 240, "Browser Web GUI", ["sidebar icon + full-screen panel", "1.5s polling /state", "2s long polling /events/wait"], fill="#ffffff", stroke="#475569")
    d.text(56, 600, "53864 (DSH Web)", 11, "#64748b")

    # arrows
    d.arrow([(266, 380), (340, 380)], 1, "#2563eb", note="HTTP + operator token", note_at=(303, 362), note_dy=-6)
    d.arrow([(380, 274), (380, 300), (620, 300), (620, 330)], 2, "#334155", note="route dispatch", note_at=(500, 300), note_dy=20)
    d.arrow([(720, 274), (720, 330)], 3, "#334155", note="action=…", note_at=(736, 310), note_anchor="start", note_dy=0, badge_at=(720, 306))
    d.arrow([(990, 274), (990, 300), (850, 300), (850, 330)], 4, "#334155", note="13 tools", note_at=(905, 300), note_dy=20)
    d.arrow([(900, 380), (1080, 380)], 5, "#7c3aed", dashed=True, note="commitLocked(CAS)", note_at=(990, 380), note_dy=-12)
    d.arrow([(600, 422), (600, 460), (540, 460), (540, 500)], 6, "#4f46e5", note="step / tick", note_at=(616, 466), note_anchor="start", note_dy=0, badge_at=(600, 460))
    d.arrow([(650, 543), (790, 543)], 7, "#4f46e5", note="dispatch", note_at=(720, 527), note_dy=-6)
    d.arrow([(915, 586), (915, 640), (530, 640)], 8, "#4f46e5", note="runtime.start", note_at=(760, 628), note_dy=0, badge_at=(860, 640))
    d.arrow([(530, 718), (530, 770)], 9, "#059669", note="startActivation", note_at=(545, 752), note_anchor="start", note_dy=0, badge_at=(530, 744))
    d.arrow([(650, 660), (820, 660), (820, 740)], 10, "#ea580c", note="sandboxLane", note_at=(824, 700), note_anchor="start", note_dy=0)
    d.arrow([(1230, 770), (1280, 770), (1280, 210), (1320, 210)], 11, "#ea580c", note="RPC/receipt", note_at=(1292, 600), note_anchor="start", note_dy=0, badge_at=(1280, 600))
    d.arrow([(1470, 260), (1470, 320)], 12, "#dc2626", note="POST /api/v2", note_at=(1470, 292), note_dy=-6)
    d.arrow([(1470, 440), (1470, 500)], 13, "#dc2626", note="POST /v1/sandboxes", note_at=(1470, 472), note_dy=-6)
    d.arrow([(1470, 620), (1470, 680)], 14, "#0d9488", note="adapter + Docker", note_at=(1470, 652), note_dy=-6)
    d.arrow([(1380, 830), (1380, 855), (1240, 855), (1240, 920)], 15, "#ea580c", dashed=True, note="exec/collect/release", note_at=(1300, 855), note_dy=-10)

    d.arrow([(368, 370), (368, 410), (266, 410)], 16, "#64748b", dashed=True, note="state/events", note_at=(320, 430), note_dy=0)
    d.label(40, 1050, "Arrows 1–4 access; 5 state commit; 6–10 control plane; 11–15 remote linkage; 16 read-back", 12, "#475569", "start")
    d.save(os.path.join(OUT, "fig1-overview.svg"))


def fig2():
    d = D(1680, 1120)
    cols = [(150, "Browser Web GUI", "#f8fafc", "#475569"),
            (430, "HTTP carrier", "#f1f5f9", "#64748b"),
            (720, "lab-service", "#dbeafe", "#2563eb"),
            (1020, "kernel/executor", "#f5f3ff", "#7c3aed"),
            (1320, "store / event table", "#f5f3ff", "#7c3aed")]
    for x, name, fill, stroke in cols:
        d.box(x - 105, 110, 210, 70, name, [], fill=fill, stroke=stroke, align="middle")
        d.parts.append(f'<line x1="{x}" y1="180" x2="{x}" y2="1040" stroke="#cbd5e1" stroke-width="1.3" stroke-dasharray="5 6"/>')

    d.arrow([(150, 245), (430, 245)], 1, "#2563eb", note="POST /commands (operator token)", note_at=(290, 245), note_dy=-12)
    d.arrow([(430, 305), (720, 305)], 2, "#334155", note="command dispatch (no policy)", note_at=(575, 305), note_dy=-12)
    d.arrow([(720, 365), (1020, 365)], 3, "#4f46e5", note="service method + load", note_at=(870, 365), note_dy=-12)
    d.arrow([(1020, 425), (1320, 425)], 4, "#7c3aed", note="executor.commitLocked", note_at=(1170, 425), note_dy=-12)
    d.arrow([(1320, 490), (1020, 490)], 5, "#7c3aed", dashed=True, note="events → saveNode → saveProject", note_at=(1170, 490), note_dy=-12)
    d.arrow([(1020, 555), (720, 555)], 6, "#7c3aed", dashed=True, note="ack: eventSeq / new rev", note_at=(870, 555), note_dy=-12)
    d.arrow([(720, 615), (430, 615)], 7, "#334155", dashed=True, note="result", note_at=(575, 615), note_dy=-12)
    d.arrow([(430, 675), (150, 675)], 8, "#334155", dashed=True, note="200 JSON + revision", note_at=(290, 675), note_dy=-12)
    d.arrow([(150, 760), (430, 760)], 9, "#2563eb", note="GET /events/wait?after=seq", note_at=(290, 760), note_dy=-12)
    d.arrow([(430, 820), (720, 820)], 10, "#334155", note="waitForEvents", note_at=(575, 820), note_dy=-12)
    d.arrow([(720, 880), (1320, 880)], 11, "#7c3aed", note="read events after seq", note_at=(1020, 880), note_dy=-12)
    d.arrow([(1320, 940), (720, 940)], 12, "#7c3aed", dashed=True, note="batch", note_at=(1020, 940), note_dy=-12)
    d.arrow([(720, 1000), (150, 1000)], 13, "#334155", dashed=True, note="events → incremental UI render", note_at=(435, 1000), note_dy=-12)

    d.note(1420, 230, 220, "The operator token is a Host-process-level HMAC bearer that becomes invalid on Host restart. It proves \"this is the local operator\", not a body field a model could forge.", 10.5, title="Auth key points")
    d.note(760, 700, 300, "Writes are business-validated in the service first, then enter the kernel; events, nodes and the project are persisted in the same commit, and eventSeq is the commit confirmation point.", 10.5, title="Why events before nodes")
    d.label(40, 1090, "Figure 2 · One write command through to event read-back; 13 arrows", 12, "#475569", "start")
    d.save(os.path.join(OUT, "fig2-request.svg"))


def fig3():
    d = D(1680, 970)
    d.text(40, 110, "One research loop (slow path): who writes to the DAG, and when?", 17, INK, "700")
    a = d.box(40, 160, 220, 110, "Trigger", ["user Step", "or auto tick every 2s"], fill="#f8fafc", stroke="#475569")
    b = d.box(320, 160, 250, 110, "orchestrator.step", ["cycleLocks single flight", "cycle/started"], fill="#eef2ff", stroke="#4f46e5")
    c = d.box(630, 160, 330, 120, "advisor snapshot", ["unreviewed completed leaves", "+ recent ancestors + ledger"], fill="#ecfdf5", stroke="#059669")
    e = d.box(1020, 160, 320, 120, "runRole('advisor') × N", ["multiple reviewers in parallel · each with a lens", "structured_output proposals"], fill="#ecfdf5", stroke="#059669")
    f = d.box(1400, 160, 240, 120, "applyAdvisorOutput", ["checkProposal", "parent must be completed+commit"], fill="#ecfdf5", stroke="#059669")

    g = d.box(1370, 430, 250, 130, "planned or proposed", ["confirm mode enters the queue", "no resources, non-blocking"], fill="#fffbeb", stroke="#f59e0b")
    h = d.box(1080, 430, 240, 130, "approve + sealParent", ["parent commit + tag", "dshex-sealed/…"], fill="#fffbeb", stroke="#f59e0b")
    i = d.box(800, 430, 230, 130, "scheduler pass", ["starts[] order suggestion", "no GPU reservation"], fill="#eef2ff", stroke="#4f46e5")
    j = d.box(530, 430, 230, 130, "runtime.start", ["self-admission without a lease", "→ hostStart"], fill="#eef2ff", stroke="#4f46e5")
    k = d.box(260, 430, 230, 130, "hostFinish + commit", ["Host commits the worktree", "report/head in the same commit"], fill="#dbeafe", stroke="#2563eb")

    l = d.box(260, 680, 330, 120, "next round review", ["node.review{decision,", "reviewedHeadCommit}"], fill="#ecfdf5", stroke="#059669")

    d.arrow([(260, 215), (320, 215)], 1, "#334155", note="Step/tick", note_at=(290, 215), note_dy=-12)
    d.arrow([(570, 215), (630, 215)], 2, "#334155", note="snapshot", note_at=(600, 215), note_dy=-12)
    d.arrow([(960, 215), (1020, 215)], 3, "#334155", note="concurrent review", note_at=(990, 215), note_dy=-12)
    d.arrow([(1340, 215), (1400, 215)], 4, "#334155", note="proposals", note_at=(1370, 215), note_dy=-12)
    d.arrow([(1520, 280), (1520, 360), (1495, 360), (1495, 430)], 5, "#334155", note="0–3 successors", note_at=(1520, 360), note_dy=-12)
    d.arrow([(1370, 495), (1320, 495)], 6, "#334155", note="approve", note_at=(1345, 495), note_dy=-12)
    d.arrow([(1080, 495), (1030, 495)], 7, "#334155", note="sealed", note_at=(1055, 495), note_dy=-12)
    d.arrow([(800, 495), (760, 495)], 8, "#334155", note="starts[]", note_at=(780, 495), note_dy=-12)
    d.arrow([(530, 495), (490, 495)], 9, "#334155", note="done", note_at=(510, 495), note_dy=-12)
    d.arrow([(260, 740), (220, 740), (220, 300), (775, 300), (775, 280)], 11, "#059669", dashed=True, note="propose again", note_at=(600, 300), note_dy=-10)

    d.arrow([(375, 560), (375, 680)], 10, "#059669", note="next round review", note_at=(391, 620), note_anchor="start", note_dy=0, badge_at=(375, 620))

    d.note(40, 840, 500, "Every 2s auto first runs the dispatchOnce(maxStarts:4) fast path; if started>0 this round calls no LLM, and this figure doesn't run.", 11, title="This figure is the slow path")
    d.note(580, 840, 500, "The scheduler's starts[] is an order suggestion; applySchedulerOutput calls runtime.start directly, which self-admits via hostAdmission without a lease.", 11, title="The scheduler reserves no resources")
    d.note(1120, 840, 500, "In confirm mode new proposals go to proposed: no resources, no scheduling, non-blocking; after a 10min timeout they still wait for a human and are never let through silently.", 11, title="Human confirmation window")
    d.label(40, 945, "Figure 3 · Slow path (advisor + scheduler); numbers are execution order, 10 is the next round's review, 11 is the feedback edge", 12, "#475569", "start")
    d.save(os.path.join(OUT, "fig3-cycle.svg"))


def fig4():
    d = D(1680, 1080)
    d.text(40, 80, "The 9 write points of one sandbox experiment: from prepare to verifiedClean", 17, INK, "700")
    s1 = d.box(40, 150, 480, 130, "① sandbox-backend.prepare", ["gpuCount 0–4 · machines=1", "preflight → binding + sourceFiles"], fill="#dbeafe", stroke="#2563eb")
    s2 = d.box(600, 150, 480, 130, "② Host: ledger + request file", ["intent → completed / unknown", "O_EXCL 0600 · canonical JSON"], fill="#dbeafe", stroke="#2563eb")
    s3 = d.box(1160, 150, 480, 130, "③ bridge.py acquire", ["cluster key → POST /v2", "sandbox_id · lease"], fill="#ffedd5", stroke="#ea580c")
    s4 = d.box(1160, 430, 480, 130, "④ opensandbox-cluster", ["reserve transaction → pick node", "POST /v1/sandboxes → providerId"], fill="#fce7f3", stroke="#db2777")
    s5 = d.box(600, 430, 480, 130, "⑤ node: adapter + Docker", ["validate_request → allow-listed GPU", "execd :44772 · fixed image"], fill="#dcfce7", stroke="#16a34a")
    s6 = d.box(40, 430, 480, 130, "⑥ bridge: ready + upload source", ["binding ready", "source manifest (path/size/hash)"], fill="#ffedd5", stroke="#ea580c")
    s7 = d.box(40, 710, 480, 130, "⑦ worker: exec / read / write", ["metainfer_sandbox tool boundary", "commands in container /workspace/project"], fill="#dbeafe", stroke="#2563eb")
    s8 = d.box(600, 710, 480, 130, "⑧ Host: collect", ["manifest check · deleting source files forbidden", "restoreWorktreeFiles"], fill="#dbeafe", stroke="#2563eb")
    s9 = d.box(1160, 710, 480, 130, "⑨ release + verifiedClean", ["DELETE → GET 404", "adapter verifies physical absence"], fill="#fce7f3", stroke="#db2777")

    d.arrow([(520, 215), (600, 215)], 1, "#334155", note="capture", note_at=(560, 215), note_dy=-12)
    d.arrow([(1080, 215), (1160, 215)], 2, "#334155", note="SSH+bridge", note_at=(1120, 215), note_dy=-12)
    d.arrow([(1400, 280), (1400, 430)], 3, "#334155", note="POST v2", note_at=(1416, 355), note_anchor="start", note_dy=0, badge_at=(1400, 355))
    d.arrow([(1160, 495), (1080, 495)], 4, "#334155", note="create", note_at=(1120, 495), note_dy=-12)
    d.arrow([(600, 495), (520, 495)], 5, "#334155", note="ready", note_at=(560, 495), note_dy=-12)
    d.arrow([(220, 560), (220, 710)], 6, "#334155", note="runnable", note_at=(236, 635), note_anchor="start", note_dy=0, badge_at=(220, 635))
    d.arrow([(520, 775), (600, 775)], 7, "#334155", note="done", note_at=(560, 775), note_dy=-12)
    d.arrow([(1080, 775), (1160, 775)], 8, "#334155", note="collect", note_at=(1120, 775), note_dy=-12)
    d.arrow([(1640, 775), (1660, 775), (1660, 110), (280, 110), (280, 150)], 9, "#db2777", dashed=True, note="binding cleared · next experiment", note_at=(900, 110), note_dy=-10)

    d.note(40, 900, 500, "The Host never runs docker exec directly and holds no node management key: it can only upload requests, wait for bridge.py to return one JSON, then CAS on binding.operationId.", 11, title="Why the Host doesn't \"operate\" the remote directly")
    d.note(580, 900, 500, "An operation has only two states, completed/unknown; unknown is never replayed automatically and must be reconciled by a human with evidence or ruled on by fileSha256 history.", 11, title="Why unknown blocks forever")
    d.note(1120, 900, 500, "gpu passes only a count; the concrete renderD is picked by the adapter under a lock, a pending marker is written before creation, and failures need human confirmation: better to refuse than double-allocate.", 11, title="Why the adapter claims the GPU")
    d.label(40, 1050, "Figure 4 · prepare / acquire / upload / exec / collect / release; 9 is the feedback edge to the next experiment", 12, "#475569", "start")
    d.save(os.path.join(OUT, "fig4-sandbox.svg"))


def fig5():
    d = D(1680, 1080)
    d.text(40, 80, "Three gates on the write path: from clicking Step to project.revision incrementing", 17, INK, "700")
    s1 = d.box(40, 140, 760, 140, "① Web GUI sends a command", ["Step = project.step", "auto = auto.start / auto.stop"], fill="#f8fafc", stroke="#475569")
    s2 = d.box(880, 140, 760, 140, "② HTTP command bus", ["POST /commands · operator token", "39 types, dispatched by an if chain"], fill="#dbeafe", stroke="#2563eb")
    s3 = d.box(880, 340, 760, 140, "③ lab-service business validation", ["business validation → service.step", "actor = human:operator"], fill="#dbeafe", stroke="#2563eb")
    s4 = d.box(40, 340, 760, 140, "④ kernel validation", ["schema / business invariants", "rejection is an error with no side effects"], fill="#ede9fe", stroke="#7c3aed")
    s5 = d.box(40, 540, 760, 140, "⑤ kernel mutations", ["generate events + node changes", "no direct store writes"], fill="#ede9fe", stroke="#7c3aed")
    s6 = d.box(880, 540, 760, 140, "⑥ executor.commitLocked", ["events → saveNode → saveProject", "CAS rev/basis · strictWrites"], fill="#ede9fe", stroke="#7c3aed")
    s7 = d.box(880, 740, 760, 140, "⑦ store commit + rev++", ["eventSeq is the commit confirmation", "project.revision increases monotonically"], fill="#ede9fe", stroke="#7c3aed")
    s8 = d.box(40, 740, 760, 140, "⑧ HTTP returns {rev}", ["the UI uses rev for incremental /changes", "the front end never derives the DAG itself"], fill="#dbeafe", stroke="#2563eb")

    d.arrow([(800, 210), (880, 210)], 1, "#334155", note="POST", note_at=(840, 210), note_dy=-12)
    d.arrow([(1260, 280), (1260, 340)], 2, "#334155", note="route", note_at=(1276, 310), note_anchor="start", note_dy=0, badge_at=(1260, 310))
    d.arrow([(880, 410), (800, 410)], 3, "#334155", note="validate", note_at=(840, 410), note_dy=-12)
    d.arrow([(420, 480), (420, 540)], 4, "#334155", note="mutation", note_at=(436, 510), note_anchor="start", note_dy=0, badge_at=(420, 510))
    d.arrow([(800, 610), (880, 610)], 5, "#334155", note="commit", note_at=(840, 610), note_dy=-12)
    d.arrow([(1260, 680), (1260, 740)], 6, "#334155", note="write", note_at=(1276, 710), note_anchor="start", note_dy=0, badge_at=(1260, 710))
    d.arrow([(880, 810), (800, 810)], 7, "#334155", note="ack", note_at=(840, 810), note_dy=-12)
    d.arrow([(40, 810), (20, 810), (20, 210), (40, 210)], 8, "#2563eb", dashed=True, note="", badge_at=(20, 600))
    d.label(48, 122, "next /changes?after=rev poll", 10.5, "#2563eb", "start")

    d.note(40, 890, 500, "HTTP, the agent tool and MCP are only entry points: real writes must go through the kernel's validate→mutation→commit, with no write interface that bypasses the store.", 11, title="Why every write goes through the kernel")
    d.note(580, 890, 500, "Events are the source of audit and projection, nodes/projects are projections; saveProject is written last so project.revision stays monotonic and clients can safely do incremental reads.", 11, title="Why events first, project last")
    d.note(1120, 890, 500, "The operator token only proves \"local operator\", not a model safety boundary; the agent's 97-action allowlist is computed separately by policy, and neither replaces the other.", 11, title="Why a token is not authorization")
    d.label(40, 1040, "Figure 5 · Write path; 8 is the next incremental poll, not part of the same request", 12, "#475569", "start")
    d.save(os.path.join(OUT, "fig5-write-path.svg"))


def fig6():
    d = D(1680, 1000)
    d.text(40, 80, "Current deployment: local Host + two remote sites (both with gpuCapacity 0 online)", 17, INK, "700")
    d.zone(40, 120, 440, 720, "Local Windows · DSH Host", "#eef2ff")
    d.box(70, 300, 340, 180, "DSH Host (single Node process)", ["plugin dsh-metainfer-research-lab v0.11.0", "HTTP 53864 · MCP 3080", "tick 1s · lease pump 2s"], fill="#ffffff", stroke="#4f46e5")
    d.box(70, 520, 340, 120, "Local config", ["~/.dsh/…/opensandbox*.json", "cluster.json: does not exist"], fill="#f8fafc", stroke="#475569")
    d.note(70, 680, 340, "host/cluster.js (whole-GPU coordinator between DSH instances) is not enabled; it and the remote opensandbox-cluster are two separate codebases.", 10.5, title="Don't confuse the two clusters")

    d.box(520, 390, 200, 120, "SSH channel", ["ssh_exec / ssh_upload", "pclab2 via the pclab jump host"], fill="#f8fafc", stroke="#475569")

    d.zone(780, 110, 860, 320, "pclab27 · 42.228.13.157:40908", "#fff7ed")
    d.pill(1420, 135, 190, 30, "gpuCapacity = 0", fill="#fee2e2", color="#b91c1c")
    d.box(810, 180, 190, 150, "opensandbox-cluster", [":18080 · Bun/Elysia", "pool pclab27-dcu-0-3"], fill="#fce7f3", stroke="#db2777")
    d.box(1040, 180, 180, 150, "OpenSandbox node", ["127.0.0.1:18090", "execd :44772"], fill="#dcfce7", stroke="#16a34a")
    d.box(1260, 180, 340, 150, "adapter + Docker", ["dcu_adapter allow-list · private data-root", "/data/opensandbox-cluster-metainfer-20261111"], fill="#dcfce7", stroke="#16a34a")

    d.zone(780, 520, 860, 320, "pclab19 · 10.211.12.19:22", "#fff7ed")
    d.pill(1420, 545, 190, 30, "gpuCapacity = 0", fill="#fee2e2", color="#b91c1c")
    d.box(810, 590, 190, 150, "opensandbox-cluster", [":18080 · resource mode", "pool pclab2-node19-dcu-4-7"], fill="#fce7f3", stroke="#db2777")
    d.box(1040, 590, 180, 150, "OpenSandbox node", ["127.0.0.1:18090", "pclab19-safe-dcu"], fill="#dcfce7", stroke="#16a34a")
    d.box(1260, 590, 340, 150, "adapter + Docker", ["dcu_adapter allow-list · private data-root", "/mnt/newdata/…/metainfer-opensandbox-19"], fill="#dcfce7", stroke="#16a34a")

    d.arrow([(410, 390), (520, 400)], 1, "#334155", note="SSH", note_at=(465, 385), note_dy=-10)
    d.arrow([(720, 410), (760, 410), (760, 255), (810, 255)], 2, "#334155", note="SSH", note_at=(760, 330), note_anchor="start", note_dy=0, badge_at=(760, 330))
    d.arrow([(720, 450), (760, 450), (760, 665), (810, 665)], 3, "#334155", note="SSH", note_at=(760, 560), note_anchor="start", note_dy=0, badge_at=(760, 560))
    d.arrow([(1000, 255), (1040, 255)], 4, "#db2777", note="HTTP", note_at=(1020, 255), note_dy=-10)
    d.arrow([(1220, 255), (1260, 255)], 5, "#16a34a", note="adapter", note_at=(1240, 255), note_dy=-10)
    d.arrow([(1000, 665), (1040, 665)], 6, "#db2777", note="HTTP", note_at=(1020, 665), note_dy=-10)
    d.arrow([(1220, 665), (1260, 665)], 7, "#16a34a", note="adapter", note_at=(1240, 665), note_dy=-10)
    d.arrow([(240, 520), (240, 480)], 8, "#475569", note="read", note_at=(256, 500), note_anchor="start", note_dy=0, badge_at=(240, 500))

    d.note(40, 870, 500, "The Host only calls bridge.py through SSH tools; it doesn't connect to Docker directly or hold remote management keys.", 11, title="Control plane")
    d.note(580, 870, 500, "cluster/node/unit are running on both sites, but the admin set GPU capacity to 0: only CPU experiments can run right now.", 11, title="Current capacity")
    d.note(1120, 870, 500, "The remote sites only run sandboxes and cluster/node; DSH, presets, models and DAG state all live in the local Host.", 11, title="Responsibility boundary")
    d.label(40, 970, "Figure 6 · Deployment topology; 1–3 control/create, 4–7 in-site proxy, 8 local config read", 12, "#475569", "start")
    d.save(os.path.join(OUT, "fig6-deploy.svg"))


def fig7():
    d = D(1680, 920)
    d.text(40, 80, "Node state machine: 6 statuses; review / deferred / merge are not statuses", 17, INK, "700")
    d.box(60, 220, 220, 140, "proposed", ["acceptMode=confirm", "enters planned only on human approval"], fill="#f1f5f9", stroke="#64748b")
    d.box(360, 220, 240, 140, "planned", ["schedulable; can also be deferred", "takes no slot, no GPU"], fill="#dbeafe", stroke="#2563eb")
    d.box(700, 220, 240, 140, "running", ["hostStart switched to a new session", "claim + admission kept"], fill="#ede9fe", stroke="#7c3aed")
    d.box(1040, 220, 240, 140, "completed", ["Host commit + report", "headCommit written in the same commit"], fill="#dcfce7", stroke="#16a34a")
    d.box(1380, 220, 250, 140, "merge node (kind='merge')", ["still goes planned→running", "→completed; merge.state recorded separately"], fill="#dcfce7", stroke="#16a34a")
    d.box(360, 500, 240, 120, "cancelled", ["user cancel / withdraw", "worktree can roll back"], fill="#f1f5f9", stroke="#64748b")
    d.box(700, 500, 240, 120, "failed", ["failure stage kept", "retry with a new attempt"], fill="#fee2e2", stroke="#dc2626")
    d.box(1040, 500, 300, 140, "review (metadata, not a status)", ["node.review{decision,", "reviewedHeadCommit, runId}"], fill="#ecfdf5", stroke="#059669")

    d.arrow([(280, 290), (360, 290)], 1, "#334155", note="approve/auto", note_at=(320, 270), note_dy=0, badge_at=(340, 290))
    d.arrow([(600, 290), (700, 290)], 2, "#334155", note="dispatch", note_at=(650, 290), note_dy=-12)
    d.arrow([(940, 290), (1040, 290)], 3, "#334155", note="hostFinish", note_at=(990, 290), note_dy=-12)
    d.arrow([(480, 360), (480, 500)], 4, "#64748b", note="cancel", note_at=(496, 430), note_anchor="start", note_dy=0, badge_at=(480, 430))
    d.arrow([(820, 360), (820, 500)], 5, "#dc2626", note="fail", note_at=(836, 430), note_anchor="start", note_dy=0, badge_at=(820, 430))
    d.arrow([(820, 620), (820, 680), (300, 680), (300, 150), (520, 150), (520, 220)], 6, "#dc2626", dashed=True, note="retry (new attempt)", note_at=(560, 680), note_dy=-12)
    d.arrow([(1280, 290), (1380, 290)], 7, "#16a34a", note="autoJoin", note_at=(1330, 290), note_dy=-12)
    d.arrow([(1505, 220), (1505, 160), (820, 160), (820, 220)], 8, "#16a34a", dashed=True, note="same runtime lane", note_at=(1160, 160), note_dy=-10)
    d.arrow([(1160, 360), (1160, 500)], 9, "#059669", note="next advisor round", note_at=(1176, 430), note_anchor="start", note_dy=0, badge_at=(1160, 430))

    d.pill(360, 180, 240, 28, "deferred = priority.class", fill="#fef3c7", color="#92400e")

    d.note(40, 700, 600, "When HOST_EFFECTS_UNCONFIRMED / HOST_CLEANUP_UNCONFIRMED / sandbox_restart_held appear, always hold; they can only be cleared by human reconciliation or reconciliation after a Host restart, and code never steps past them automatically.", 11, title="Three cold uncertainty gates (not statuses)")
    d.note(680, 700, 520, "merge is just a node with kind='merge': it goes planned→running→completed as usual; merge.state separately records pending/clean/conflict/committed, and needs a human finish_merge to commit.", 11, title="Why merge isn't a seventh status")
    d.note(1240, 700, 380, "deferred is just priority.class: the node is still planned and not scheduled; changing it to p0..p3 requeues it without changing the status.", 11, title="Why deferred isn't a status")
    d.label(40, 890, "Figure 7 · Solid = state transitions; dashed = retry / reuse of the same runtime; review, deferred, merge.state are all metadata", 12, "#475569", "start")
    d.save(os.path.join(OUT, "fig7-state.svg"))


def fig8():
    d = D(1680, 980)
    d.text(40, 80, "GPU scheduling: the Host only decides \"run or not, how many GPUs\"; the remote decides \"which GPU\"", 17, INK, "700")

    d.zone(40, 110, 1600, 180, "① DAG scheduling layer (Host): which node runs first, and whether it needs GPUs", fill="#eff6ff", stroke="#bfdbfe")
    d.box(60, 150, 280, 110, "planned node", ["needs.gpu = N", "only a count, not GPU ids"], fill="#ffffff", stroke="#2563eb")
    d.box(380, 150, 280, 110, "deterministic ordering", ["class → CFS vruntime", "p0 reservation / preemption"], fill="#ffffff", stroke="#2563eb")
    d.box(700, 150, 280, 110, "broker lease", ["sandbox-admission", "issues logical permits only"], fill="#ffffff", stroke="#2563eb")
    d.box(1020, 150, 300, 110, "hostBudget", ["project GPU quota", "CAS write of reservation"], fill="#ffffff", stroke="#2563eb")

    d.arrow([(340, 205), (380, 205)], 1, "#2563eb", note="order", note_at=(360, 190), note_dy=0, badge_at=(360, 205))
    d.arrow([(660, 205), (700, 205)], 2, "#2563eb", note="request", note_at=(680, 190), note_dy=0, badge_at=(680, 205))
    d.arrow([(980, 205), (1020, 205)], 3, "#2563eb", note="debit quota", note_at=(1000, 190), note_dy=0, badge_at=(1000, 205))
    d.arrow([(1170, 260), (1170, 305), (200, 305), (200, 370)], 4, "#2563eb", note="send gpuCount", note_at=(700, 305), note_dy=-10)

    d.zone(40, 330, 1600, 180, "② Sandbox resource layer (opensandbox-cluster): which node has quota", fill="#fdf2f8", stroke="#fbcfe8")
    d.box(60, 370, 300, 110, "sandbox prepare", ["gpuCount 0..4", "machines = 1"], fill="#ffffff", stroke="#db2777")
    d.box(400, 370, 300, 110, "pool reserve", ["cpu / mem / disk / gpu", "exact decimal sums"], fill="#ffffff", stroke="#db2777")
    d.box(740, 370, 300, 110, "pick node", ["all four dimensions satisfied", "score ascending, ties by node id"], fill="#ffffff", stroke="#db2777")
    d.box(1080, 370, 360, 110, "binding", ["creating → active", "lease + attempt_id"], fill="#ffffff", stroke="#db2777")

    d.arrow([(360, 425), (400, 425)], 5, "#db2777", note="request resources", note_at=(380, 405), note_dy=0, badge_at=(380, 425))
    d.arrow([(700, 425), (740, 425)], 6, "#db2777", note="filter", note_at=(720, 405), note_dy=0, badge_at=(720, 425))
    d.arrow([(1040, 425), (1080, 425)], 7, "#db2777", note="reserve", note_at=(1060, 405), note_dy=0, badge_at=(1060, 425))
    d.arrow([(1260, 480), (1260, 525), (200, 525), (200, 590)], 8, "#db2777", note="physical allocation", note_at=(700, 525), note_dy=-10)

    d.zone(40, 550, 1600, 180, "③ Physical GPU layer (node adapter): which renderD", fill="#f0fdf4", stroke="#bbf7d0")
    d.box(60, 590, 300, 110, "adapter lock", ["flock + full inspect", "pending marker"], fill="#ffffff", stroke="#16a34a")
    d.box(400, 590, 300, 110, "allow-list mapping", ["logical GPU → renderD", "pclab27 only has 128/129"], fill="#ffffff", stroke="#16a34a")
    d.box(740, 590, 300, 110, "Docker container", ["/dev/kfd + renderD", "cap_drop ALL"], fill="#ffffff", stroke="#16a34a")
    d.box(1080, 590, 360, 110, "verifiedClean", ["inspect shows no container + 404", "only then is release allowed"], fill="#ffffff", stroke="#16a34a")

    d.arrow([(360, 645), (400, 645)], 9, "#16a34a", note="pick GPU", note_at=(380, 625), note_dy=0, badge_at=(380, 645))
    d.arrow([(700, 645), (740, 645)], 10, "#16a34a", note="mount", note_at=(720, 625), note_dy=0, badge_at=(720, 645))
    d.arrow([(1040, 645), (1080, 645)], 11, "#16a34a", note="accept", note_at=(1060, 625), note_dy=0, badge_at=(1060, 645))

    d.note(40, 770, 500, "host/cluster.js is the whole-GPU coordinator between DSH instances, used only when cluster.enabled; ~/.dsh/metainfer-research-lab/cluster.json doesn't currently exist, so it's not enabled.", 11, title="The other cluster, don't mix them up")
    d.note(580, 770, 500, "The Host only records \"how many GPUs\": needs.gpu=2 doesn't mean GPUs 2 and 3; physical GPUs are allocated exclusively by the remote adapter within the allow-list.", 11, title="Count ≠ GPU id")
    d.note(1120, 770, 500, "Both sites' cluster gpuCapacity is currently 0: gpuCount>0 fails with NO_CAPACITY at layer ②; CPU experiments are unaffected.", 11, title="Current real capacity")
    d.label(40, 950, "Figure 8 · Three GPU scheduling layers; 1–4 Host, 5–8 cluster, 9–11 adapter; numbers are decision order, not one network request", 12, "#475569", "start")
    d.save(os.path.join(OUT, "fig8-gpu.svg"))


if __name__ == "__main__":
    fig1()
    fig2()
    fig3()
    fig4()
    fig5()
    fig6()
    fig7()
    fig8()
