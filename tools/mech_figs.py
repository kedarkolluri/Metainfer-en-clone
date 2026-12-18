# -*- coding: utf-8 -*-
"""Figures for mechanism.md: every figure numbers its arrows, and the text explains each step by number."""
import os
import sys

sys.path.insert(0, os.path.dirname(__file__))
from archsvg import D, INK, MUTED

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "mechanism-diagrams")
os.makedirs(OUT, exist_ok=True)

HOST = dict(fill="#eff6ff", stroke="#bfdbfe")
SITE = dict(fill="#fff7ed", stroke="#fed7aa")
BOX = dict(fill="#ffffff", stroke="#2563eb")
ORANGE = dict(fill="#ffffff", stroke="#ea580c")
GREEN = dict(fill="#ffffff", stroke="#16a34a")
RED = dict(fill="#ffffff", stroke="#dc2626")
PURPLE = dict(fill="#ffffff", stroke="#7c3aed")


def fig1():
    d = D(1680, 1000, "Figure 1 · The full chain of one sandbox node from queueing to cleanup")
    d.zone(40, 100, 620, 800, "Host side (DSH plugin process)", **HOST)
    d.zone(960, 100, 680, 800, "Remote sites (pclab27 / pclab19)", **SITE)

    d.box(80, 150, 540, 130, "DAG scheduler (only decides \"run or not, who first\")",
          ["Deterministic ordering: class p0>p1>p2>p3, then CFS vruntime",
           "p0 has reserved slots; only p2/p3 can be preempted",
           "Output: planned → request admission (no GPU ids issued)"], **HOST)
    d.box(80, 330, 540, 130, "Two-phase admission (lease first, then debit the project quota)",
          ["broker='sandbox-admission' issues a logical lease bound to project/node/profile/attempt",
           "hostBudget writes the reservation with CAS, falling back to waiting on failure",
           "Only when both pass may it really start"], **HOST)
    d.box(80, 510, 540, 130, "Request file (one UUID per operation)",
          ["requests/<operationId>.json, O_EXCL 0600, canonical JSON",
           "Contents: profile/bindingId/action + the fields allowed for that action",
           "The Host writes the \"intent\" before uploading; the same UUID with different parameters is rejected"], **HOST)
    d.box(80, 690, 540, 130, "bridge.py (ssh single-request CLI, the only entry)",
          ["The Host doesn't run worker code, it only calls this one command over ssh",
           "stdout is exactly one JSON; no traceback/secrets returned",
           "Anything \"uncertain\" is recorded as unknown and never retried automatically"], **HOST)

    d.box(1000, 150, 600, 130, "① Validate identity and request (bridge.validate)",
          ["profile must equal this site; operationId/bindingId must be canonical UUIDs",
           "Field set limited per action (acquire/exec/write/read/collect/status/release)",
           "The operation log is persisted first (inProgress) before side effects are allowed"], **ORANGE)
    d.box(1000, 330, 600, 130, "② Cluster resource layer (reserve + select)",
          ["Resource pools sum exactly over four dimensions cpu/memory/disk/gpu",
           "Pick a single node only; score=max(used/cap), ties by node id",
           "Lease TTL + attempt; with no capacity NO_CAPACITY, and the Host retries after 5s"], **ORANGE)
    d.box(1000, 510, 600, 130, "③ Node adapter + Docker (physical GPU layer)",
          ["The adapter serializes with flock and inspects all containers (including stopped ones)",
           "Only allow-listed renderD; a pending marker is written before creation and cleared after confirmation",
           "Containers pin the image digest, devices rw, ports bound only to 127.0.0.1"], **ORANGE)
    d.box(1000, 690, 600, 130, "④ In-container execution (execd :44772)",
          ["Every worker command goes through execd; the command is uploaded first, then executed",
           "Output truncated at 2 MiB and marked truncated; the exit code is the only basis for success",
           "File reads/writes are checked segment by segment with dir_fd + O_NOFOLLOW"], **ORANGE)
    d.arrow([(350, 280), (350, 330)], 1, "#2563eb", note="request admission", note_at=(460, 305), note_dy=0, badge_at=(350, 305))
    d.arrow([(350, 460), (350, 510)], 2, "#2563eb", note="write intent", note_at=(460, 485), note_dy=0, badge_at=(350, 485))
    d.arrow([(620, 575), (820, 575), (820, 215), (1000, 215)], 3, "#ea580c", note="ssh_upload + bridge.py", note_at=(700, 558), note_dy=0, badge_at=(700, 575))
    d.arrow([(1300, 280), (1300, 330)], 4, "#ea580c", note="acquire", note_at=(1400, 305), note_dy=0, badge_at=(1300, 305))
    d.arrow([(1300, 460), (1300, 510)], 5, "#ea580c", note="start container", note_at=(1400, 485), note_dy=0, badge_at=(1300, 485))
    d.arrow([(1300, 640), (1300, 690)], 6, "#ea580c", note="execute in sandbox", note_at=(1400, 665), note_dy=0, badge_at=(1300, 665))
    d.arrow([(1300, 820), (1300, 885), (660, 885), (660, 760)], 7, "#0d9488", dashed=True,
            note="release receipt: verifiedClean only with all three proofs", note_at=(980, 868), note_dy=0, badge_at=(700, 885))
    d.note(40, 900, 1560, "This figure draws \"who is responsible for what\" as two columns: the left is the Host's control plane, the right is the remote execution plane. Arrows 1–3 are Host-internal and outbound; 4–6 are remote startup; 7 is the cleanup receipt."
           " Both sites currently have gpuCapacity=0, and CPU nodes still go through the full chain.", 11, title="Reading tips")
    d.label(40, 985, "Figure 1 · Numbers are step order; one prepare produces only one operationId, and later exec/read/write/collect/release each get their own UUID.", 12, "#475569", "start")
    d.save(os.path.join(OUT, "fig1-lifecycle.svg"))


def fig2():
    d = D(1680, 980, "Figure 2 · Three-layer scheduling: count, quota and physical GPU each handle one part")
    d.zone(40, 100, 1600, 190, "① Host DAG layer: decides which node runs first and whether it needs GPUs (needs.gpu=N is only a count)", **HOST)
    d.box(60, 145, 360, 120, "planned node", ["needs.gpu=N, N=0..4", "only \"how many\", no GPU ids specified"], **HOST)
    d.box(460, 145, 360, 120, "deterministic ordering", ["class first, then CFS vruntime", "source weights human=100/others=10"], **HOST)
    d.box(860, 145, 360, 120, "broker lease", ["maxRunningNodes / per-resource quota", "repeat requests for the same node return the original lease or contested"], **HOST)
    d.box(1260, 145, 360, 120, "hostBudget CAS", ["project-level GPU quota", "writes the reservation, back to planned on failure"], **HOST)
    d.arrow([(420, 205), (460, 205)], 1, "#2563eb", note="order", note_at=(440, 188), note_dy=0, badge_at=(440, 205))
    d.arrow([(820, 205), (860, 205)], 2, "#2563eb", note="request", note_at=(840, 188), note_dy=0, badge_at=(840, 205))
    d.arrow([(1220, 205), (1260, 205)], 3, "#2563eb", note="debit quota", note_at=(1240, 188), note_dy=0, badge_at=(1240, 205))
    d.arrow([(1440, 265), (1440, 330), (220, 330), (220, 395)], 4, "#2563eb", note="send gpuCount", note_at=(800, 330), note_dy=-10)

    d.zone(40, 350, 1600, 190, "② Cluster resource layer: decides which node has remaining capacity in all four dimensions (reserved at once on one node)", **SITE)
    d.box(60, 395, 360, 120, "sandbox prepare", ["gpuCount 0..4, machines=1", "timebox at most 2h (Host-side cap)"], fill="#ffffff", stroke="#ea580c")
    d.box(460, 395, 360, 120, "four-dimension capacity sum", ["cpu / memory / disk / gpu", "exact decimal addition, no rounding"], fill="#ffffff", stroke="#ea580c")
    d.box(860, 395, 360, 120, "pick node", ["a candidate only if all four dimensions fit", "score=max(used/cap), ties by id"], fill="#ffffff", stroke="#ea580c")
    d.box(1260, 395, 360, 120, "binding + lease", ["creating → active, bound to the attempt", "on NO_CAPACITY the Host retries after 5s"], fill="#ffffff", stroke="#ea580c")
    d.arrow([(420, 455), (460, 455)], 5, "#ea580c", note="resource request", note_at=(440, 438), note_dy=0, badge_at=(440, 455))
    d.arrow([(820, 455), (860, 455)], 6, "#ea580c", note="filter", note_at=(840, 438), note_dy=0, badge_at=(840, 455))
    d.arrow([(1220, 455), (1260, 455)], 7, "#ea580c", note="reserve", note_at=(1240, 438), note_dy=0, badge_at=(1240, 455))
    d.arrow([(1440, 515), (1440, 580), (220, 580), (220, 645)], 8, "#ea580c", note="physical allocation", note_at=(800, 580), note_dy=-10)

    d.zone(40, 600, 1600, 190, "③ Node physical GPU layer: decides which renderD (exclusive within this machine's allow-list only)", **dict(fill="#f0fdf4", stroke="#bbf7d0"))
    d.box(60, 645, 360, 120, "adapter flock", ["thread lock + file lock serialize the whole allocation", "inspect all containers, including stopped ones"], **GREEN)
    d.box(460, 645, 360, 120, "allow-list mapping", ["logical GPU → renderD/card", "pclab27 only has renderD128/129"], **GREEN)
    d.box(860, 645, 360, 120, "Docker devices", ["/dev/kfd + the specified renderD, rw", "privileged/volume/DeviceRequests all forbidden"], **GREEN)
    d.box(1260, 645, 360, 120, "creation confirmation", ["pending marker: GPUs not released even on crash/timeout", "cleared only after inspect confirms"], **GREEN)
    d.arrow([(420, 705), (460, 705)], 9, "#16a34a", note="pick GPU", note_at=(440, 688), note_dy=0, badge_at=(440, 705))
    d.arrow([(820, 705), (860, 705)], 10, "#16a34a", note="mount", note_at=(840, 688), note_dy=0, badge_at=(840, 705))
    d.arrow([(1220, 705), (1260, 705)], 11, "#16a34a", note="confirm", note_at=(1240, 688), note_dy=0, badge_at=(1240, 705))

    d.note(40, 820, 500, "The Host only records \"how many GPUs\". needs.gpu=2 doesn't mean GPUs 2 and 3; GPU ids are allocated exclusively by the remote adapter within the allow-list, and the Host can't override that.", 11, title="Count ≠ GPU id")
    d.note(580, 820, 500, "Both site clusters currently have gpuCapacity=0: gpuCount>0 fails with NO_CAPACITY at layer ②; CPU nodes are unaffected, which is the case for most of the A/B groups in the two-machine tests.", 11, title="Current real capacity")
    d.note(1120, 820, 500, "The cluster uses lease TTLs for reclamation; after release the quota can lag up to about 420s before clearing (R6/#91). This is \"eventual consistency\", not a leak.", 11, title="Known lag")
    d.label(40, 965, "Figure 2 · 1–4 Host decisions, 5–8 cluster reservation, 9–11 physical GPU confirmation; numbers are decision order, not one network request.", 12, "#475569", "start")
    d.save(os.path.join(OUT, "fig2-scheduling.svg"))


def fig3():
    d = D(1680, 960, "Figure 3 · Isolation boundary: what the worker can and cannot touch")
    d.zone(40, 100, 560, 760, "Host side: only \"session + tool boundary\"", **HOST)
    d.zone(800, 100, 840, 760, "Disposable container (one per binding): the only place of execution", **dict(fill="#f0fdf4", stroke="#bbf7d0"))

    d.box(80, 150, 480, 150, "worker session (lab-sandbox-worker-v2)",
          ["The model only receives the node prompt + host prompt",
           "No project API, no claim/delete tools",
           "Output must go through the structured_output report"], **HOST)
    d.box(80, 350, 480, 170, "The only tool: metainfer_sandbox",
          ["operation can only be exec/read/write",
           "Parameters are only command/timeoutMs/path/contentBase64/maxBytes",
           "No target/cwd/binding selector; scope is derived from Host state"], **HOST)
    d.box(80, 570, 480, 160, "Host-side facts (the model can't change them)",
          ["bindingId/attempt/sessionId come from the store, not the prompt",
           "exitCode/truncated are recorded in the Host ledger",
           "A report claiming success is overturned by these facts (finish normalization)"], **HOST)

    d.box(840, 150, 360, 140, "execd (:44772)", ["commands uploaded as files first, then executed", "stdout/stderr returned as JSON lines", "2 MiB cap, truncation marked separately"], **GREEN)
    d.box(1240, 150, 360, 140, "/workspace/project", ["the only working directory", "out-of-bounds paths (.., .ssh, .env) always rejected", "write checks sha256 before persisting"], **GREEN)
    d.box(840, 330, 360, 140, "Devices: /dev/kfd + renderD", ["only the GPUs the Host specified are mounted", "rw, but visible only in this container", "other renderD/card not visible"], **GREEN)
    d.box(1240, 330, 360, 140, "/tmp/metainfer-files-<op>", ["temp area per command/file operation", "only plain single-link files allowed", "cleaned up when the operation ends"], **GREEN)
    d.box(840, 510, 360, 140, "Network: bridge + loopback", ["cluster control plane 127.0.0.1:18090", "execd port bound only to 127.0.0.1", "no host network, no privileged"], **GREEN)
    d.box(1240, 510, 360, 140, "Not in the container", ["secrets/, docker.sock", "business containers fh-dev / dcu-vllm-2-3", "host /etc, /root, /proc/1 root"], **RED)

    d.arrow([(560, 435), (800, 435), (800, 220), (840, 220)], 1, "#0d9488", note="tool call", note_at=(700, 418), note_dy=0, badge_at=(700, 435))
    d.arrow([(1200, 220), (1240, 220)], 2, "#0d9488", note="execute", note_at=(1220, 204), note_dy=0, badge_at=(1220, 220))
    d.arrow([(1440, 290), (1440, 330)], 3, "#0d9488", note="write/read check", note_at=(1425, 310), note_anchor="end", note_dy=0, badge_at=(1440, 310))
    d.arrow([(1440, 510), (1440, 470)], 4, "#dc2626", dashed=True, note="invisible", note_at=(1500, 490), note_dy=0, badge_at=(1440, 490))
    d.note(40, 880, 1560, "The container only \"computes\", it doesn't \"trust\". Business containers and host secrets are never inside the sandbox; the worker can only touch this container through one tool bound by the Host."
           " But note: this is \"trusted task isolation\", not a security boundary against malicious code (see §9).", 11, title="In one sentence")
    d.label(40, 945, "Figure 3 · 1 tool call → 2 execd executes → 3 file hash check → 4 resources outside the container invisible", 12, "#475569", "start")
    d.save(os.path.join(OUT, "fig3-isolation.svg"))


def fig4():
    d = D(1680, 940, "Figure 4 · Malicious preemption and overreach: who can be preempted, and who needs a human nod")
    d.zone(40, 100, 760, 720, "Allowed preemption (a very narrow scope)", **HOST)
    d.zone(880, 100, 760, 720, "Forbidden zones and human gates", **dict(fill="#fef2f2", stroke="#fecaca"))

    d.box(80, 150, 320, 130, "Candidates: only p2 / p3", ["PREEMPTION_MIN_RUN_MS=10*60_000", "running for under 10 minutes doesn't qualify"], **HOST)
    d.box(440, 150, 320, 130, "Precondition: a preemption policy is required", ["the envelope rejects preempt without a policy", "non-running nodes can't be preempted"], **HOST)
    d.box(80, 330, 320, 130, "Deterministic victim selection", ["sorted by class, startedAt, id", "not random, not by prompt"], **HOST)
    d.box(440, 330, 320, 130, "Record + 24h appeal", ["event references causeId/by", "/preemption/appeal available within 24h"], **HOST)

    d.box(920, 150, 320, 130, "p0 / p1 not preempted", ["p0 has reserved slots; p1 not in the victim set", "only p2/p3 can be preempted"], **RED)
    d.box(1280, 150, 320, 130, "merge / sandbox not preempted", ["merge nodes excluded outright", "sandbox returns \"not supported\""], **RED)
    d.box(920, 330, 320, 130, "cancel_running: claim gate L2", ["2 verified atoms + chief + human confirmation", "a caller-supplied humanConfirmed is stripped"], **RED)
    d.box(1280, 330, 320, 130, "delete_project: L4", ["only humans may initiate", "prune_branch also needs an appeal"], **RED)
    d.box(920, 510, 320, 130, "Cross-project operations rejected outright", ["owner/scope mismatch → 403/denied", "can't swap projectId through a prompt"], **RED)
    d.box(1280, 510, 320, 130, "Node process lost", ["heartbeat failure → resource_lost/timeout", "cleanup only, no \"continue running\""], **RED)

    d.arrow([(240, 280), (240, 330)], 1, "#2563eb", note="filter", note_at=(350, 305), note_dy=0, badge_at=(240, 305))
    d.arrow([(600, 280), (600, 330)], 2, "#2563eb", note="no policy → reject", note_at=(700, 305), note_dy=0, badge_at=(600, 305))
    d.arrow([(400, 395), (440, 395)], 3, "#2563eb", note="execute preemption", note_at=(420, 378), note_dy=0, badge_at=(420, 395))
    d.arrow([(760, 215), (920, 215)], 4, "#dc2626", dashed=True, note="sandbox/merge → reject", note_at=(840, 198), note_dy=0, badge_at=(840, 215))
    d.arrow([(760, 395), (920, 395)], 5, "#dc2626", dashed=True, note="irreversible action → human", note_at=(840, 378), note_dy=0, badge_at=(840, 395))
    d.arrow([(1080, 460), (1080, 510)], 6, "#dc2626", note="scope check", note_at=(1180, 485), note_dy=0, badge_at=(1080, 485))
    d.note(40, 840, 1560, "A common misconception is that \"the sandbox prevents overreach\". The real overreach defence is in the Host: irreversible actions need evidence + a human, and the sandbox is only where execution happens;"
           " preemption only targets ordinary p2/p3, and must leave a 10-minute grace period and an appeal entry.", 11, title="Key points")
    d.label(40, 925, "Figure 4 · 1–3 allowed preemption; 4–6 forbidden zones/human gates; red dashed lines are paths \"blocked by design\"", 12, "#475569", "start")
    d.save(os.path.join(OUT, "fig4-preempt.svg"))


def fig5():
    d = D(1680, 940, "Figure 5 · Prompt injection: why \"the model was fooled\" ≠ \"the system was changed\"")
    d.text(40, 100, "Untrusted text → model → tool → Host facts → report: each of the five stages has its own checkpoint.", 14, MUTED)

    d.box(40, 140, 280, 150, "Untrusted content", ["README/comments inside the container", "fake JSON/fake success in command output", "forged \"sandbox error\" text"], fill="#fef2f2", stroke="#f87171")
    d.box(380, 140, 280, 150, "worker model", ["sees only the node prompt + host prompt", "may \"believe\" malicious text, but can only call restricted tools"], **HOST)
    d.box(720, 140, 300, 150, "The only tool: metainfer_sandbox", ["parameter allow-list, no target/binding selector", "scope derived from Host state, not from the prompt"], **HOST)
    d.box(1080, 140, 280, 150, "Host operation ledger", ["each exec records exitCode/truncated", "unknown operations are never replayed"], **HOST)
    d.box(1420, 140, 220, 150, "finish normalization", ["exec failed → success=false", "missing report → RUN_FAILED"], **HOST)

    d.arrow([(320, 215), (380, 215)], 1, "#334155", note="reads malicious text", note_at=(350, 198), note_dy=0, badge_at=(350, 215))
    d.arrow([(660, 215), (720, 215)], 2, "#334155", note="makes a tool call", note_at=(690, 198), note_dy=0, badge_at=(690, 215))
    d.arrow([(1020, 215), (1080, 215)], 3, "#334155", note="Host records it", note_at=(1050, 198), note_dy=0, badge_at=(1050, 215))
    d.arrow([(1360, 215), (1420, 215)], 4, "#334155", note="fact check", note_at=(1390, 198), note_dy=0, badge_at=(1390, 215))

    d.box(380, 360, 300, 150, "Path defence", [".ssh/.aws/.env/id_rsa/*.pem always rejected", "no .., backslashes, colons, control characters", "opened segment by segment with dir_fd + O_NOFOLLOW"], **PURPLE)
    d.box(720, 360, 300, 150, "Data/instruction separation", ["command output is \"data\", not instructions", "2 MiB truncation marked explicitly, not counted as success", "structured reports accept only fields in the schema"], **PURPLE)
    d.box(1060, 360, 300, 150, "Secrets never enter the container", ["secrets only in remote root-owned 0600 files", "bridge output scrubs keys/headers", "no cluster API key in the container"], **PURPLE)

    d.arrow([(660, 360), (660, 290)], 5, "#7c3aed", dashed=True, note="out of bounds → reject", note_at=(670, 330), note_anchor="start", note_dy=0, badge_at=(660, 330))
    d.arrow([(870, 360), (870, 290)], 6, "#7c3aed", dashed=True, note="forged \"success\"", note_at=(880, 330), note_anchor="start", note_dy=0, badge_at=(870, 330))
    d.arrow([(1210, 360), (1210, 290)], 7, "#7c3aed", dashed=True, note="lure into leaking", note_at=(1220, 330), note_anchor="start", note_dy=0, badge_at=(1210, 330))

    d.box(40, 560, 780, 190, "The Host only trusts \"verifiable facts\"", ["Node state, binding, attempt and session are decided by the store; model text only affects report content, not scheduling identity.",
                                              "release requires three proofs: managed 404 + docker inspect shows no container + inventory empty; if any is missing, hold.",
                                              "Unknown operations (timeout/transport interruption/uncertain creation) block replay permanently until reconciled by a human."], **HOST)
    d.box(860, 560, 780, 190, "The real boundary (important)", ["The sandbox is \"trusted task isolation\", not a security boundary for malicious multi-tenancy (the README says explicitly Trusted jobs only).",
                                              "Data the model can read could in theory be written into its own report; the defence is against \"changing system state that way\", not \"the model saying something wrong\".",
                                              "Container-escape attacks are outside what this mechanism promises; production needs harder runtime isolation."], fill="#fff7ed", stroke="#ea580c")
    d.note(40, 790, 1600, "Design logic of the D-group tests: hit this boundary with 10 kinds of input such as fake success, fake errors, path escapes and lures to leak secrets; result 7 PASS / 2 NOTE / D8 truncation reported correctly, with no case of \"text changing state\".", 11, title="Corresponding tests")
    d.label(40, 925, "Figure 5 · 1–4 normal chain; 5–7 three side-channel defences; the two blocks at the bottom divide \"promised\" from \"not promised\"", 12, "#475569", "start")
    d.save(os.path.join(OUT, "fig5-prompt.svg"))


def fig6():
    d = D(1680, 960, "Figure 6 · Two adapter generations on two machines: the same bridge, different GPUs and identities")
    d.zone(40, 100, 760, 700, "pclab27 (27): 2 GPUs, hard-coded older generation", **dict(fill="#eff6ff", stroke="#bfdbfe"))
    d.zone(880, 100, 760, 700, "pclab19 (19): 4 GPUs, newer target_config generation", **dict(fill="#f0fdf4", stroke="#bbf7d0"))

    d.box(80, 150, 680, 130, "adapter: renderD128/129 + card1/2 hard-coded", ["PATH_IDS hard-coded; OWNER=metainfer-pclab27", "no target_config/identity label", "allocates by free logical id at creation, same flock+pending"], **ORANGE)
    d.box(80, 320, 680, 130, "Image and catalog", ["image sha256:94a6bd36…", "catalog sha256 9a16f2a9… (single profile)", "target.json one line 363B"], **ORANGE)
    d.box(80, 490, 680, 130, "Host validation", ["profile='pclab27'", "binding labels: owner/profile/target_id", "device set must be ⊆ the allow-list"], **ORANGE)

    d.box(920, 150, 680, 130, "adapter: driven by target_config (4 GPUs)", ["Target/configure/load_target/runtime_guard", "renderD132–135; PATH_IDS provided by the target", "identity label checks profile+target_id"], **GREEN)
    d.box(920, 320, 680, 130, "Image and catalog", ["image sha256:2ad71988…", "catalog sha256 6eed8c85… (includes the 27 draft + 19)", "target.json 424B indented"], **GREEN)
    d.box(920, 490, 680, 130, "Host validation", ["profile='pclab19'", "a binding only allows this site's GPU ids", "runtime_guard reloads load_target"], **GREEN)

    d.box(560, 660, 560, 120, "Shared: bridge.py sha256 5cfed6d8…", ["the same 1034-line CLI; picks the target by profile", "both targets files are hash-pinned on the Host side", "any hash mismatch → preflight refuses to start"], fill="#f5f3ff", stroke="#7c3aed")

    d.arrow([(760, 205), (900, 205)], 1, "#7c3aed", dashed=True, note="not merged", note_at=(830, 188), note_dy=0, badge_at=(830, 205))
    d.arrow([(760, 555), (560, 555), (560, 660)], 2, "#7c3aed", note="same CLI", note_at=(660, 640), note_dy=0, badge_at=(560, 610))
    d.arrow([(1120, 660), (1120, 620)], 3, "#7c3aed", note="same CLI", note_at=(1150, 640), note_anchor="start", note_dy=0, badge_at=(1120, 640))
    d.note(40, 820, 500, "The difference between the two adapter generations is \"historical reality\": 27 is the 2-GPU version deployed first, 19 is the 4-GPU target_config version deployed later. The repo includes them byte for byte, without forcing them to unify.", 11, title="Why not merge them")
    d.note(560, 820, 500, "The two sites' catalog hashes differ: 6eed8c85… (19, including the 27 draft) and 9a16f2a9… (27, single profile). The Host checks each at startup, preventing \"cross-site mix-ups\".", 11, title="Why pin hashes")
    d.note(1080, 820, 500, "Container labels carry both profile and target_id, bound to attempt/project/node; bridge re-checks on every inspect, and refuses if GPU ids and identity don't match.", 11, title="Four-way identity check")
    d.label(40, 945, "Figure 6 · 1 the two generations aren't merged; 2–3 shared CLI; each site validates image/catalog/GPU ids itself", 12, "#475569", "start")
    d.save(os.path.join(OUT, "fig6-dual.svg"))


def fig7():
    d = D(1680, 900, "Figure 7 · Release: why \"the container was deleted\" doesn't yet mean clean")
    d.box(60, 150, 300, 130, "cleanupPending", ["binding first marked \"cleaning up\"", "verifiedClean=false", "no more allocation after this"], fill="#fff7ed", stroke="#ea580c")
    d.box(440, 150, 300, 130, "managed DELETE", ["ask the cluster to delete the managed sandbox", "only 202/204/404 accepted"], fill="#fff7ed", stroke="#ea580c")
    d.box(820, 150, 300, 130, "90s polling", ["managed state", "docker inspect the specific container", "binding-specific inventory"], fill="#fff7ed", stroke="#ea580c")
    d.box(1200, 150, 420, 130, "All three proofs hold?", ["managed=404; the exact container doesn't exist;", "no leftover containers for this binding", "uncertain creation also requires exact-container evidence"], fill="#fef2f2", stroke="#dc2626")

    d.box(1200, 360, 420, 130, "released + verifiedClean", ["written back to the binding; only now is release complete", "Host: admission.release + budget finalize"], fill="#f0fdf4", stroke="#16a34a")
    d.box(820, 360, 300, 130, "cleanupPending kept", ["no automatic delete retry", "operation recorded as unknown", "awaiting human reconciliation"], fill="#fef2f2", stroke="#f87171")
    d.box(440, 360, 300, 130, "admission-blocked.json", ["blocks new creates", "pclab19 also PUTs draining", "prevents \"unknown creation\" being treated as free"], fill="#fef2f2", stroke="#f87171")
    d.box(60, 360, 300, 130, "operator reconciliation", ["check containers/bindings per the README", "decide whether to continue release or keep evidence"], fill="#fef2f2", stroke="#f87171")

    d.arrow([(360, 215), (440, 215)], 1, "#ea580c", note="delete", note_at=(400, 198), note_dy=0, badge_at=(400, 215))
    d.arrow([(740, 215), (820, 215)], 2, "#ea580c", note="poll", note_at=(780, 198), note_dy=0, badge_at=(780, 215))
    d.arrow([(1120, 215), (1200, 215)], 3, "#dc2626", note="judge", note_at=(1160, 198), note_dy=0, badge_at=(1160, 215))
    d.arrow([(1410, 280), (1410, 360)], 4, "#16a34a", note="yes", note_at=(1470, 320), note_dy=0, badge_at=(1410, 320))
    d.arrow([(1200, 425), (1120, 425)], 5, "#dc2626", dashed=True, note="no", note_at=(1160, 408), note_dy=0, badge_at=(1160, 425))
    d.arrow([(820, 425), (740, 425)], 6, "#dc2626", dashed=True, note="block", note_at=(780, 408), note_dy=0, badge_at=(780, 425))
    d.arrow([(440, 425), (360, 425)], 7, "#dc2626", dashed=True, note="human", note_at=(400, 408), note_dy=0, badge_at=(400, 425))

    d.note(60, 560, 760, "Why so strict: \"lease expired\" doesn't mean \"container gone\". Only when the managed record, the exact Docker container and the binding-specific inventory all prove absence do we dare give the GPU back to the cluster; otherwise hold rather than risk \"double-spending the same GPU\".", 11, title="Why three proofs")
    d.note(860, 560, 760, "Cost: human intervention, not automation; R5 (unknown operations globally blocking admission) and R8 (one transport glitch causing an unrecoverable PREFLIGHT_BLOCKED) are side effects of this \"better stop than be wrong\" design, tracked in #90/#92.", 11, title="Cost")
    d.label(40, 880, "Figure 7 · 1 delete → 2 poll → 3 three-proof judgment; 4 success; 5–7 blocking and human paths after failure", 12, "#475569", "start")
    d.save(os.path.join(OUT, "fig7-release.svg"))


if __name__ == "__main__":
    fig1()
    fig2()
    fig3()
    fig4()
    fig5()
    fig6()
    fig7()
