import { randomBytes } from 'node:crypto';
import path from 'node:path';

const FIELDS = { name: 'Project name', repoPath: 'Absolute path of an existing Git repo', brief: 'Research goal', initialPrompt: 'Root node task' };
const USAGE = 'Please give the project name, the absolute path of an existing Git repo on this server, the research goal and the root node task. I will send a draft first; the project and project room are created only after you confirm, and no node is started.';
const DRAFT_TTL_MS = 15 * 60_000;

async function extractDraft(text, previous) {
  const apiKey = process.env.DEEPSEEK_API_KEY;
  if (!apiKey) throw new Error('The server has not configured the official DeepSeek API.');
  let response;
  try {
    response = await fetch('https://api.deepseek.com/chat/completions', {
      method: 'POST',
      headers: { Authorization: `Bearer ${apiKey}`, 'Content-Type': 'application/json' },
      body: JSON.stringify({
        model: 'deepseek-flash', thinking: { type: 'disabled' }, max_tokens: 1800,
        response_format: { type: 'json_object' },
        messages: [{
          role: 'system',
          content: 'Extract a proposal for one MetaInfer project. Return a JSON object with name, repoPath, brief, initialPrompt (strings, or null if missing), or {} for unrelated requests. Merge corrections into the previous draft. Preserve the exact absolute path and never invent it. Do not execute or confirm any action. A human will separately review and confirm all four fields.',
        }, { role: 'user', content: JSON.stringify({ previous, text }) }],
      }),
      signal: AbortSignal.timeout(40_000),
    });
  } catch {
    throw new Error('The official DeepSeek API is temporarily unreachable.');
  }
  if (!response.ok) throw new Error(`Official DeepSeek API request failed (HTTP ${response.status}).`);
  try {
    return JSON.parse((await response.json()).choices[0].message.content);
  } catch {
    throw new Error('The official DeepSeek API returned no valid draft; please retry with the four fields.');
  }
}

// Use inbox metadata from WeBots, never a user name or signature in the body.
export function assertServerSender(binding, item) {
  const sender = item?.message?.sender_id;
  if (item?.room_id !== binding.roomId || item?.recipient_id !== binding.actorId
    || item?.message?.sender_kind !== 'human' || !binding.operatorIds.includes(sender)) {
    throw new Error('This Bridge only accepts requests from authorized human accounts in the bound room.');
  }
  return sender;
}

export function createServerIntake({ service, provision, extract = extractDraft }) {
  const drafts = new Map();
  return async (binding, item, text) => {
    const sender = assertServerSender(binding, item);
    const key = `${binding.actorId}:${binding.roomId}:${sender}`;
    const now = Date.now();
    for (const [id, draft] of drafts) if (draft.expiresAt <= now) drafts.delete(id);
    const draft = drafts.get(key);
    const confirmation = text.match(/^(?:确认创建|confirm)\s+([a-f0-9]{8})$/i);
    if (confirmation) {
      if (draft?.code !== confirmation[1].toLowerCase()) return 'The confirmation code does not exist or has expired; submit a project draft first.';
      if (draft.reply) return draft.reply;
      if (!draft.projectId) {
        try {
          const { project } = await service.createProject(draft.fields);
          draft.projectId = project.id;
        } catch {
          return 'Could not confirm that the project was created. Check the local repo, default branch and project list; if there is no new project, resend the original confirmation code.';
        }
      }
      try {
        const { actorId, roomId } = await provision(draft.projectId, draft.fields.name);
        draft.reply = `Created MetaInfer project "${draft.fields.name}" (${draft.projectId}) on this machine; the root node has not started.\nProject agent: ${actorId}\nProject room: ${roomId}\nPreset contacts were added to the project room.`;
        return draft.reply;
      } catch {
        return `Project ${draft.projectId} was created, but the project room is not fully configured. Resend "confirm ${draft.code}" to finish the configuration only; the project will not be recreated.`;
      }
    }
    if (text === '取消创建' || /^cancel$/i.test(text.trim())) {
      if (draft?.projectId) return `Project ${draft.projectId} was already created; cancelling the draft does not undo it.`;
      drafts.delete(key);
      return 'Project draft cancelled.';
    }
    if (text.startsWith('确认创建') || /^confirm\b/i.test(text)) return 'Please use the full confirmation code from the draft.';
    if (text.length > 8000) return 'Request too long; keep the project fields within 8000 characters.';
    if (draft?.projectId && !draft.reply) return `Project ${draft.projectId} was created; resend "confirm ${draft.code}" first to finish the project room.`;

    const previous = draft?.reply ? {} : draft?.fields ?? {};
    drafts.delete(key); // Never let an old approval code approve a revised draft.
    const result = await extract(text, previous);
    const fields = {};
    for (const name of Object.keys(FIELDS)) {
      const value = typeof result?.[name] === 'string' ? result[name].trim() : '';
      if (!value || value.length > (name === 'name' ? 120 : 4096)) continue;
      if (name === 'repoPath' && (!path.isAbsolute(value) || /[\r\n\0]/.test(value)
        || (previous.repoPath !== value && !text.includes(value)))) continue;
      if (name === 'initialPrompt' && value.length < 10) continue;
      fields[name] = value;
    }
    if (!Object.keys(fields).length) return USAGE;
    const missing = Object.keys(FIELDS).filter((name) => !fields[name]);
    const code = missing.length ? null : randomBytes(4).toString('hex');
    drafts.set(key, { fields, code, expiresAt: Date.now() + DRAFT_TTL_MS });
    const preview = Object.entries(fields).map(([name, value]) => `${FIELDS[name]}: ${value}`).join('\n');
    return `Local project draft (not created yet):\n${preview}\n${missing.length
      ? `Still needed: ${missing.map((name) => FIELDS[name]).join(', ')}.`
      : `On confirmation I will create the project, project agent and project room and add the preset contacts; no node is started. Within 15 minutes send: confirm ${code}`}`;
  };
}
