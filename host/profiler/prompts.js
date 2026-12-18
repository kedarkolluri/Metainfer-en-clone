/**
 * Agent-facing text for the profiling trace viewer (issue #94).
 *
 * The viewer never invents an analysis: every option in the side panel turns the
 * selected kernel into a short, self-contained prompt that is dispatched to the
 * project Copilot (analysis) or materialised as a DAG node (fusion / targeted
 * optimisation). Prompts stay under the project-chat limit so the same text can
 * be posted through `project.chat`.
 */

/** Keep a hard ceiling under `CHAT_LIMIT` (8000) in host/lab-service.js. */
export const PROMPT_LIMIT = 7600;
export const NODE_PROMPT_LIMIT = 7600;

const ACTION_DEFS = Object.freeze([
  { id: 'bound', kind: 'chat', labelZh: '是否 compute bound / memory bound', labelEn: 'Compute or memory bound?' },
  { id: 'implementation', kind: 'chat', labelZh: '解释这个 kernel 的执行实现', labelEn: 'Explain the kernel implementation' },
  { id: 'code-path', kind: 'chat', labelZh: '为什么选中了这个 kernel（分支条件）', labelEn: 'Why was this kernel selected?' },
  { id: 'call-context', kind: 'chat', labelZh: '展示完整代码调用上下文', labelEn: 'Show the full call context' },
  { id: 'shapes', kind: 'chat', labelZh: '解释本次调用的输入输出形状', labelEn: 'Explain input/output shapes' },
  { id: 'fusion', kind: 'node', labelZh: '分析与相邻 kernel 的 fusion 可能性并建节点', labelEn: 'Fusion analysis + create a DAG node' },
  { id: 'optimize', kind: 'node', labelZh: '为该 kernel 创建定向优化任务节点', labelEn: 'Create a targeted optimisation node' },
  { id: 'explain', kind: 'chat', labelZh: '解释这个 kernel 在干什么', labelEn: 'What does this kernel do?' },
  { id: 'ask', kind: 'chat', labelZh: '针对该 kernel 自由提问', labelEn: 'Ask about this kernel' },
]);

export const PROFILE_ACTIONS = Object.freeze(ACTION_DEFS.map((entry) => Object.freeze({ ...entry })));

function fmtUs(value) {
  const number = Number(value);
  if (!Number.isFinite(number)) return 'n/a';
  if (number >= 1_000_000) return `${(number / 1_000_000).toFixed(3)} s`;
  if (number >= 1000) return `${(number / 1000).toFixed(3)} ms`;
  return `${number.toFixed(1)} us`;
}

function fmtShape(dims) {
  if (!Array.isArray(dims) || dims.length === 0) return 'n/a';
  const rows = dims.map((dims_) => (Array.isArray(dims_) ? `[${dims_.join('x')}]` : String(dims_)));
  return `[${rows.join(', ')}]`;
}

function stackLines(stack) {
  if (!Array.isArray(stack) || stack.length === 0) return ['(no CPU stack was captured; enable with_stack=True when exporting the trace)'];
  const rows = stack.slice(-10).reverse();
  return rows.map((entry, index) => {
    const where = entry.source ? ` @ ${entry.source}` : '';
    return `${index === 0 ? '  ← launch chain:' : '            '} ${entry.name}${where}`;
  });
}

/**
 * Compact, deterministic kernel context. Every action embeds this block, so the
 * agent never has to guess which span the user double-clicked.
 */
export function kernelContextBlock(detail) {
  if (!detail?.kernel) return '';
  const kernel = detail.kernel;
  const aggregate = detail.aggregate ?? {};
  const inputs = detail.inputs ?? null;
  const neighbours = detail.neighbours ?? { prev: [], next: [] };
  const lines = [
    '### Profiling span context (torch.profiler chrome trace)',
    `- kernel: ${kernel.name}`,
    `- family: ${kernel.family}`,
    `- device/stream: GPU ${kernel.device} / stream ${kernel.stream}`,
    `- this launch: ${fmtUs(kernel.dur)} at ts=${Math.round(kernel.ts)}`,
    `- aggregate: count=${aggregate.count ?? 'n/a'}, total=${fmtUs(aggregate.sumUs)}, avg=${fmtUs(aggregate.avgUs)}, p50=${fmtUs(aggregate.p50Us)}, p99=${fmtUs(aggregate.p99Us)}, max=${fmtUs(aggregate.maxUs)}, share=${aggregate.shareOfKernelTime === undefined ? 'n/a' : `${(aggregate.shareOfKernelTime * 100).toFixed(2)}%`}`,
    `- launch config: grid=${kernel.grid ? `[${kernel.grid.join('x')}]` : 'n/a'}, block=${kernel.block ? `[${kernel.block.join('x')}]` : 'n/a'}, registers/thread=${kernel.registers ?? 'n/a'}, shared memory=${kernel.sharedMemory ?? 'n/a'} B, occupancy=${kernel.occupancy ?? 'n/a'}%`,
    `- inputs: ${fmtShape(inputs?.dims)}`,
    `- input dtypes: ${Array.isArray(detail.dtypes) && detail.dtypes.length > 0 ? detail.dtypes.join(', ') : 'n/a'}`,
    `- launch op: ${detail.launchOp?.name ?? 'n/a'}${detail.source ? ` (source: ${detail.source})` : ''}`,
    ...stackLines(detail.stack),
    `- previous kernels on this stream: ${neighbours.prev?.length ? neighbours.prev.map((row) => `${row.shortName} (${fmtUs(row.dur)}, gap ${fmtUs(row.gapUs)})`).join(' | ') : 'none'}`,
    `- next kernels on this stream: ${neighbours.next?.length ? neighbours.next.map((row) => `${row.shortName} (${fmtUs(row.dur)}, gap ${fmtUs(row.gapUs)})`).join(' | ') : 'none'}`,
  ];
  return lines.join('\n');
}

const INSTRUCTIONS = Object.freeze({
  bound: [
    'Decide whether this torch kernel is closer to compute bound or memory bound in this configuration, and explain the basis for the judgment.',
    'Requirements:',
    '1) Estimate arithmetic intensity (FLOPs/Byte) from grid/block, registers/thread, shared memory, occupancy and input shapes;',
    '2) Identify the key bottleneck (memory bandwidth, instruction throughput, warp parallelism, synchronization, bank conflicts, etc.);',
    '3) Give a verifiable way to check the judgment (e.g. specific nsight/ncu sections, or a controlled experiment);',
    '4) If the conclusion depends on missing information, list the profiling metrics needed explicitly; do not invent numbers.',
  ].join('\n'),
  implementation: [
    'Explain how this kernel is implemented: meaning of template parameters/specializations, tiling and vectorization, memory access path, synchronization and scheduling strategy.',
    'If this is a built-in PyTorch kernel (e.g. vectorized_elementwise_kernel, ampere_sgemm_*, a Triton-generated kernel), state where its source lives and its main implementation logic, citing the corresponding ATen/cuBLAS/Triton implementation location.',
  ].join('\n'),
  'code-path': [
    'Analyze why this call selected this kernel: the full path from the Python entry point to dispatch, and the conditions that decide the branch.',
    'Focus: dispatch keys triggered by dtype/shape/device/layout, whether a fallback was taken, whether contiguous/stride conditions selected this specialized kernel. Give code locations that can be re-checked (ATen dispatch code or operator implementation).',
  ].join('\n'),
  'call-context': [
    'Reconstruct from the stack and show the full call context of this kernel: every layer from user Python code to the kernel launch (Python → ATen/autograd → CUDA launcher → kernel).',
    'Output an indented call chain and annotate the role of each layer; if the stack is insufficient, say which layer is missing and how to collect it (with_stack=True / with_modules=True).',
  ].join('\n'),
  shapes: [
    'Explain the input and output shapes of this call: for each argument give shape, dtype, and the derived element count and byte size;',
    'Determine whether tensors are contiguous and whether implicit copies/broadcasts occur, and estimate this kernel\'s global memory reads/writes. If output shapes were not recorded, derive them from operator semantics and mark them as inferred.',
  ].join('\n'),
  explain: [
    'Explain concisely what this kernel does: its math semantics, its typical position in the model, and the meaning of its inputs and outputs.',
    'Then add 2-3 implementation details worth noticing when reading this kernel.',
  ].join('\n'),
  fusion: [
    'Analyze the feasibility of fusing this kernel with an adjacent kernel, with the goal of forming a new research direction worth starting.',
    'Requirements:',
    '1) Assess fusion opportunities with each preceding/following adjacent kernel one by one (data dependencies, whether shapes align, whether they are adjacent elementwise ops, whether a global memory round trip can be saved);',
    '2) Estimate the benefit (bandwidth/launch overhead saved) and the risks (register pressure, occupancy, numerical differences);',
    '3) Give a minimal verifiable experiment (skeleton of a fused kernel in Triton or CUDA + an outline of the validation script);',
    '4) Conclude whether it is worth starting as a new research direction.',
  ].join('\n'),
  optimize: [
    'Draft a targeted optimization task for this kernel and output a directly executable experiment plan.',
    'Requirements:',
    '1) Give 2-3 ranked candidate optimization directions (tiling/vectorization/shared memory/async copy/occupancy tuning/switching to a cuBLAS or Triton implementation, etc.);',
    '2) For each direction give the expected benefit, risks and validation metrics (throughput, bandwidth utilization, occupancy, end-to-end latency);',
    '3) Give the concrete change locations and a minimal benchmark plan (input shapes, measurement method, repetition count).',
  ].join('\n'),
});

function clip(text, limit) {
  const value = typeof text === 'string' ? text : '';
  if (value.length <= limit) return value;
  return `${value.slice(0, limit - 20)}\n…[truncated for length]`;
}

/**
 * Build the prompt for one action. `question` is only used by `ask`; other
 * actions ignore it so a stale textarea cannot leak into a fixed prompt.
 */
export function buildActionPrompt(detail, actionId, options = {}) {
  const action = PROFILE_ACTIONS.find((entry) => entry.id === actionId);
  if (!action) {
    throw Object.assign(new Error(`unknown profiler action: ${actionId}`), { code: 'bad_request' });
  }
  const context = kernelContextBlock(detail);
  const question = typeof options.question === 'string' ? options.question.trim() : '';
  if (actionId === 'ask') {
    if (question === '') {
      throw Object.assign(new Error('a question is required for the ask action'), { code: 'bad_request' });
    }
    const prompt = [
      `The user asks about a kernel in this profiling run: ${question}`,
      '',
      'Answer using the kernel context below; if more profiling data is needed, state explicitly what to collect.',
      '',
      context,
    ].join('\n');
    return clip(prompt, PROMPT_LIMIT);
  }
  return clip([INSTRUCTIONS[actionId] ?? '', '', context].join('\n'), PROMPT_LIMIT);
}

/** Titles for the side-panel buttons (the Client renders labels from its locale). */
export function actionCatalog() {
  return PROFILE_ACTIONS.map((entry) => ({ id: entry.id, kind: entry.kind, labelZh: entry.labelZh, labelEn: entry.labelEn }));
}

const NODE_TITLES = Object.freeze({
  fusion: (detail) => `Kernel fusion study: ${detail.kernel.family}`,
  optimize: (detail) => `Targeted optimization: ${detail.kernel.family}`,
});

/**
 * A DAG node prompt: the action instruction plus the span context plus the
 * workspace expectations of this lab (repo worktree, measurable verification).
 */
export function buildNodeTask(detail, actionId) {
  if (actionId !== 'fusion' && actionId !== 'optimize') {
    throw Object.assign(new Error(`action ${actionId} does not create a node`), { code: 'bad_request' });
  }
  const instruction = INSTRUCTIONS[actionId];
  const context = kernelContextBlock(detail);
  const closing = [
    '',
    'How to work:',
    '- Create an experiment branch and scripts in the project repo and measure on a real GPU (if no GPU is available, simulate with CPU/torch profiler and note the limitations);',
    '- Conclusions must include reproducible commands and measured data; mark unverifiable hypotheses explicitly;',
    '- When done, give the conclusion, benefit data and whether you recommend moving to the next step.',
  ].join('\n');
  const prompt = clip([instruction, '', context, closing].join('\n'), NODE_PROMPT_LIMIT);
  const title = clip(NODE_TITLES[actionId](detail), 120);
  return { title, prompt };
}

/** Deterministic ordering for the UI; also asserted by the selftest. */
export function actionMatches(id) {
  return PROFILE_ACTIONS.some((entry) => entry.id === id);
}
