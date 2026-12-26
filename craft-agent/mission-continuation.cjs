'use strict';
// Workspace-owned, finite delivery of explicit outcome events to existing owners.
const fs = require('node:fs');
const path = require('node:path');
const { randomUUID } = require('node:crypto');
const MAX_HORIZON_MS = 2 * 60 * 60 * 1000;
const idPattern = /^[A-Za-z0-9][A-Za-z0-9_.-]{0,95}$/;
const isId = value => typeof value === 'string' && idPattern.test(value);
const idle = session => session && session.isProcessing === false && !session.isArchived && !session.archived && !session.isDeleted && !/^(done|completed|retired|cancelled|archived)$/i.test(session.sessionStatus || '') && !(session.labels || []).some(label => /^delete[- ]?me$/i.test(label));

const matchesOwner = (owner, binding, workspaceId) => owner?.workspaceId === workspaceId && idle(owner) && owner.id === binding.sessionId && !owner.parentSessionId && owner.model === binding.model && owner.llmConnection === binding.connection;

function validate(manifest) {
  const start = Date.parse(manifest.startsAt), end = Date.parse(manifest.expiresAt);
  if (manifest.version !== 1 || !isId(manifest.missionId) || !isId(manifest.workspaceId) || !Number.isFinite(start) || !Number.isFinite(end) || end <= start || end - start > MAX_HORIZON_MS || !Number.isInteger(manifest.maxDispatches) || manifest.maxDispatches < 1 || manifest.maxDispatches > 6 || !manifest.owners || !Array.isArray(manifest.actions) || manifest.actions.length > 6) throw Error('invalid finite mission');
  const ids = new Set();
  for (const [role, owner] of Object.entries(manifest.owners)) {
    if (!isId(role) || !isId(owner.sessionId) || !isId(owner.model) || !isId(owner.connection)) throw Error('invalid owner binding');
  }
  for (const action of manifest.actions) {
    if (!isId(action.id) || ids.has(action.id) || !Object.hasOwn(manifest.owners, action.role) || typeof action.outcome !== 'string' || !action.outcome.trim() || action.outcome.length > 1500) throw Error('invalid action');
    ids.add(action.id);
    const event = action.event;
    if (!event || !['ready', 'child-final'].includes(event.kind) || (event.kind === 'child-final' && (!isId(event.sessionId) || !isId(event.parentId) || event.parentId !== manifest.owners[action.role].sessionId || !Number.isFinite(event.afterMessageAt) || (event.previousFinalMessageId !== null && !isId(event.previousFinalMessageId))))) throw Error('invalid outcome event');
  }
}

async function tick(manifest, state, transport, persist, clock = Date.now) {
  const now = clock();
  validate(manifest);
  if (state.missionId !== manifest.missionId || !state.reservations || typeof state.reservations !== 'object' || Array.isArray(state.reservations)) throw Error('state mission mismatch or invalid reservations; use a new window');
  if (manifest.enabled !== true || now < Date.parse(manifest.startsAt) || now >= Date.parse(manifest.expiresAt)) return { status: 'inactive' };
  if (Object.keys(state.reservations).length >= manifest.maxDispatches) return { status: 'budget-exhausted' };
  for (const action of manifest.actions) {
    if (clock() - now > 12000) return { status: 'tick-budget-exhausted' };
    if (Object.hasOwn(state.reservations, action.id)) continue;
    const binding = manifest.owners[action.role];
    const owner = await transport.metadata(binding.sessionId);
    if (!matchesOwner(owner, binding, manifest.workspaceId)) continue;
    let child = null;
    if (action.event.kind === 'child-final') {
      child = await transport.metadata(action.event.sessionId);
      if (!child || child.workspaceId !== manifest.workspaceId || child.id !== action.event.sessionId || child.parentSessionId !== action.event.parentId || child.isProcessing !== false || child.lastMessageRole !== 'assistant' || !isId(child.lastFinalMessageId) || child.lastFinalMessageId === action.event.previousFinalMessageId || !(Number(child.lastMessageAt) > action.event.afterMessageAt)) continue;
    }
    const latestOwner = await transport.metadata(binding.sessionId);
    if (!matchesOwner(latestOwner, binding, manifest.workspaceId)) continue;
    if (child && Number(latestOwner.lastMessageAt || 0) >= Number(child.lastMessageAt)) continue;
    if (clock() - now > 18000 || clock() >= Date.parse(manifest.expiresAt)) return { status: 'inactive' };
    // Reserve before admission, so an ambiguous delivery cannot cause replay.
    const reservation = { owner: owner.id, at: new Date(clock()).toISOString(), status: 'reserved' };
    state.reservations[action.id] = reservation;
    await persist(state);
    try {
      const result = await transport.send(owner.id, `Automated continuation under existing operator authority; this is not new approval. Mission ${manifest.missionId}, explicit outcome event ${action.id}. ${action.outcome}\nContinue independently eligible board work; preserve existing scoped holds and report actual acceptance. This is a finite dispatch to the existing owner, not proof of completion.`);
      reservation.status = result?.accepted === true && isId(result.messageId) ? 'submitted' : result?.accepted === false ? 'refused' : 'admission-unknown';
      if (reservation.status === 'submitted') reservation.messageId = result.messageId;
      await persist(state);
      return { status: reservation.status, action: action.id, owner: owner.id };
    } catch (_) {
      reservation.status = 'admission-unknown';
      await persist(state);
      return { status: reservation.status, action: action.id, owner: owner.id };
    }
  }
  return { status: 'no-ready-action' };
}

// Authenticated native Craft RPC, as used by the existing workspace pump.
function rpc(channel, args) {
  const credential = process.env.CRAFT_SERVER_TOKEN || process.env.CRAFT_AUTH_TOKEN;
  const workspaceId = process.env.CRAFT_WORKSPACE_ID;
  if (!credential || !workspaceId) return Promise.reject(Error('native workspace authentication unavailable'));
  return new Promise((resolve, reject) => {
    const ws = new WebSocket(`ws://${process.env.CRAFT_RPC_HOST_CLIENT || '127.0.0.1'}:${process.env.CRAFT_RPC_PORT || '9100'}`);
    const handshake = randomUUID(), request = randomUUID();
    let settled = false, requestSent = false;
    const finish = (error, value) => { if (settled) return; settled = true; clearTimeout(timer); ws.close(); error ? reject(error) : resolve(value); };
    const timer = setTimeout(() => finish(Error('native RPC timeout')), 3000);
    ws.onopen = () => ws.send(JSON.stringify({id: handshake, type: 'handshake', protocolVersion: '1.0', token: credential, workspaceId}));
    ws.onmessage = ({data}) => { let message; try { message = JSON.parse(String(data)); } catch (_) { return; } if (message.type === 'handshake_ack' && !requestSent) { requestSent = true; ws.send(JSON.stringify({id: request, type: 'request', channel, args})); } else if (message.type === 'error' || (message.id === request && message.error)) finish(Error('native RPC rejected')); else if (message.id === request && message.type === 'response') finish(null, message.result); };
    ws.onerror = () => finish(Error('native RPC connection failed'));
    ws.onclose = () => finish(Error('native RPC closed'));
  });
}
function atomic(file, value) {
  const temporary = `${file}.${randomUUID()}.tmp`;
  fs.writeFileSync(temporary, JSON.stringify(value, null, 2) + '\n', {mode: 0o600, flag: 'wx'});
  fs.renameSync(temporary, file);
}
async function main() {
  const workspace = process.env.CRAFT_WORKSPACE_PATH;
  if (!workspace || !path.isAbsolute(workspace)) throw Error('actual workspace path required');
  const directory = fs.realpathSync(path.join(workspace, 'mission-continuation'));
  if (directory !== path.join(fs.realpathSync(workspace), 'mission-continuation')) throw Error('mission directory must be workspace-owned');
  const manifest = JSON.parse(fs.readFileSync(path.join(directory, 'active.json'), 'utf8'));
  validate(manifest);
  if (manifest.workspaceId !== process.env.CRAFT_WORKSPACE_ID) throw Error('workspace binding mismatch');
  const stateFile = path.join(directory, `${manifest.missionId}.state.json`);
  const lock = path.join(directory, 'dispatch.lock');
  try { fs.mkdirSync(lock, {mode: 0o700}); } catch (error) { if (error.code === 'EEXIST') { const ageSeconds = Math.floor((Date.now() - fs.statSync(lock).mtimeMs) / 1000); console.log(JSON.stringify({status: 'singleflight-held', ageSeconds})); return; } throw error; }
  try {
    const state = fs.existsSync(stateFile) ? JSON.parse(fs.readFileSync(stateFile, 'utf8')) : {missionId: manifest.missionId, reservations: {}};
    const result = await tick(manifest, state, {metadata: id => rpc('sessions:getMetadata', [id]), send: (id, message) => rpc('sessions:sendMessage', [id, message])}, value => atomic(stateFile, value));
    console.log(JSON.stringify(result));
  } finally { fs.rmdirSync(lock); }
}
module.exports = {validate, tick};
if (require.main === module) main().catch(error => { console.error(`mission-continuation: ${error.message}`); process.exitCode = 1; });
