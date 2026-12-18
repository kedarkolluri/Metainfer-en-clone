/**
 * DSH's subagent interface has a different shape in two distributions:
 * - Desktop (0.2.1 series) reads parent/cwd/prompt/agentPreset/… from `spec.request`.
 * - CLI (from 0.2.2-rc.5) flattens the same fields onto the top level of spec; `spec.request` is no longer read.
 * We send the same fields both ways (flattened and verbatim under request); each side ignores the half it doesn't know,
 * so one code tree runs on either side without branching on version.
 */
export function activationSpec({ request, ...rest }) {
  return { ...rest, ...request, request };
}

/** Dual-shape version of `ctx.subagents.startActivation`; same arguments as the old call. */
export function startActivation(ctx, spec) {
  return ctx.subagents.startActivation(activationSpec(spec));
}
