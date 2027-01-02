'use strict';
// Workspace-owned, finite delivery of explicit outcome events to existing owners.
const fs = require('node:fs');
const path = require('node:path');
const { createHash, randomUUID } = require('node:crypto');
const MAX_HORIZON_MS = 2 * 60 * 60 * 1000;
const idPattern = /^[A-Za-z0-9][A-Za-z0-9_.-]{0,95}$/;
const isId = value => typeof value === 'string' && idPattern.test(value);
const idle = session => session && session.isProcessing === false && !session.isArchived && !session.archived && !session.isDeleted && !/^(done|completed|retired|cancelled|archived)$/i.test(session.sessionStatus || '') && !(session.labels || []).some(label => /^delete[- ]?me$/i.test(label));

const matchesOwner = (owner, binding, workspaceId) => owner?.workspaceId === workspaceId && idle(owner) && owner.id === binding.sessionId && (owner.parentSessionId ?? null) === (binding.parentId ?? null) && owner.model === binding.model && owner.llmConnection === binding.connection;

function validate(manifest) {
  const start = Date.parse(manifest.startsAt), end = Date.parse(manifest.expiresAt);
  if (manifest.version !== 1 || !isId(manifest.missionId) || !isId(manifest.workspaceId) || !Number.isFinite(start) || !Number.isFinite(end) || end <= start || end - start > MAX_HORIZON_MS || !Number.isInteger(manifest.maxDispatches) || manifest.maxDispatches < 1 || manifest.maxDispatches > 6 || !manifest.owners || !Array.isArray(manifest.actions) || manifest.actions.length > 6) throw Error('invalid finite mission');
  const ids = new Set();
  for (const [role, owner] of Object.entries(manifest.owners)) {
    if (!isId(role) || !isId(owner.sessionId) || !isId(owner.model) || !isId(owner.connection) || (owner.parentId != null && (!isId(owner.parentId) || owner.parentId === owner.sessionId))) throw Error('invalid owner binding');
  }
  for (const action of manifest.actions) {
    if (!isId(action.id) || ids.has(action.id) || !Object.hasOwn(manifest.owners, action.role) || typeof action.outcome !== 'string' || !action.outcome.trim() || action.outcome.length > 1500) throw Error('invalid action');
    ids.add(action.id);
    const event = action.event;
    if (!event || !['ready', 'child-final', 'review-file'].includes(event.kind)) throw Error('invalid outcome event');
    if (event.kind === 'ready') continue;
    if (!isId(event.sessionId) || event.parentId !== manifest.owners[action.role].sessionId) throw Error('invalid outcome event');
    if (event.kind === 'child-final' && (!Number.isFinite(event.afterMessageAt) || (event.previousFinalMessageId !== null && !isId(event.previousFinalMessageId)))) throw Error('invalid outcome event');
    if (event.kind === 'review-file' && !validReview(event)) throw Error('invalid review assignment');
  }
}

// The assigned reviewer writes a Markdown verdict named for the PR and commit.
function validReview(event) {
  if (typeof event.head !== 'string' || typeof event.artifact !== 'string') return false;
  const match = /^review-[1-9][0-9]*-([0-9a-f]{8,40})\.md$/.exec(event.artifact);
  return !!match && /^[0-9a-f]{40}$/.test(event.head) && event.head.startsWith(match[1]);
}

// The same revision can appear in several finite windows or after parent renewal.
function receiptKey(event) {
  const identity = JSON.stringify(event.kind === 'child-final'
    ? [event.parentId, event.sessionId, event.finalMessageId]
    : [event.sessionId, event.head, event.artifact]);
  return createHash('sha256').update(identity).digest('hex');
}

function reviewFiles(workspace, directory) {
  const receiptPath = event => path.join(directory, (event.kind === 'child-final' ? 'final-' : 'review-') + receiptKey(event) + '.json');
  return {
    present(event) {
      const filename = path.join(workspace, 'sessions', event.sessionId, 'data', event.artifact);
      try {
        if (fs.realpathSync(filename) !== filename) return false;
        const stat = fs.lstatSync(filename);
        return stat.isFile() && stat.nlink === 1 && stat.size > 0;
      } catch (error) {
        if (['ENOENT', 'ENOTDIR', 'ELOOP'].includes(error.code)) return false;
        throw error;
      }
    },
    hasReservation(event) {
      try {
        fs.lstatSync(receiptPath(event));
        return true;
      } catch (error) {
        if (error.code === 'ENOENT') return false;
        throw error;
      }
    },
    reserve(event, reservation) {
      const file = receiptPath(event);
      const identity = event.kind === 'child-final'
        ? {sessionId: event.sessionId, parentId: event.parentId, finalMessageId: event.finalMessageId}
        : {sessionId: event.sessionId, head: event.head, artifact: event.artifact};
      // Publish complete bytes without replacing a concurrent reservation.
      const temporary = file + '.' + randomUUID() + '.tmp';
      const fd = fs.openSync(temporary, 'wx', 0o600);
      try {
        try {
          fs.writeFileSync(fd, JSON.stringify({...reservation, ...identity}));
          fs.fsyncSync(fd);
        } finally {
          fs.closeSync(fd);
        }
        try {
          fs.linkSync(temporary, file);
        } catch (error) {
          if (error.code === 'EEXIST') return null;
          throw error;
        }
      } finally {
        fs.unlinkSync(temporary);
      }
      return {
        finish: receipt => atomic(file, {...receipt, ...identity}),
        release: () => fs.unlinkSync(file),
      };
    },
  };
}

async function tick(manifest, state, transport, persist, clock = Date.now) {
  const now = clock();
  validate(manifest);
  if (state.missionId !== manifest.missionId || !state.reservations || typeof state.reservations !== 'object' || Array.isArray(state.reservations)) throw Error('state mission mismatch or invalid reservations; use a new window');
  if (manifest.enabled !== true || now < Date.parse(manifest.startsAt) || now >= Date.parse(manifest.expiresAt)) return { status: 'inactive' };
  const evidenceErrors = [];
  const recordEvidenceError = (action, error) => evidenceErrors.push({action: action.id, code: /^[A-Z0-9_]+$/.test(error.code || '') ? error.code : 'EVIDENCE_CHECK_FAILED'});
  const retainedReceipts = [];
  const report = result => ({
    ...result,
    ...(evidenceErrors.length && {evidenceErrors}),
    ...(retainedReceipts.length && {retainedReceipts}),
  });
  // A failed pre-send persist may have written the mission state before throwing.
  // Only a matching pre-send entry with its released review receipt
  // absent is retryable. Once send starts, the receipt is never released.
  let recovered = false;
  for (const action of manifest.actions) {
    const prior = state.reservations[action.id];
    if (prior?.status !== 'pre-send') continue;
    const event = action.event.kind === 'child-final' && isId(prior.finalMessageId)
      ? {...action.event, finalMessageId: prior.finalMessageId} : action.event;
    if ((event.kind === 'review-file' || isId(event.finalMessageId)) && prior.reviewKey === receiptKey(event)) {
      try {
        if (!transport.reviews.hasReservation(event)) {
          delete state.reservations[action.id];
          recovered = true;
          continue;
        }
      } catch (error) {
        recordEvidenceError(action, error);
      }
    }
    retainedReceipts.push({action: action.id, owner: prior.owner, key: prior.reviewKey, reason: 'pre-send-state'});
  }
  if (recovered) await persist(state);
  if (Object.keys(state.reservations).length >= manifest.maxDispatches) return report({ status: 'budget-exhausted' });
  for (const action of manifest.actions) {
    if (clock() - now > 12000) return report({ status: 'tick-budget-exhausted' });
    if (Object.hasOwn(state.reservations, action.id)) continue;
    const binding = manifest.owners[action.role];
    const owner = await transport.metadata(binding.sessionId);
    if (!matchesOwner(owner, binding, manifest.workspaceId)) continue;
    let child = null;
    const event = action.event;
    const review = event.kind === 'review-file';
    if (review || event.kind === 'child-final') {
      child = await transport.metadata(action.event.sessionId);
      if (!child || child.workspaceId !== manifest.workspaceId || child.id !== action.event.sessionId || child.parentSessionId !== action.event.parentId || child.isProcessing !== false) continue;
      if (review) {
        if (child.isArchived || child.archived || child.isDeleted || child.lastMessageRole !== 'assistant') continue;
        try {
          if (!transport.reviews.present(event)) continue;
        } catch (error) {
          recordEvidenceError(action, error);
          continue;
        }
      } else if (child.lastMessageRole !== 'assistant' || !isId(child.lastFinalMessageId) || child.lastFinalMessageId === event.previousFinalMessageId || !(Number.isFinite(child.lastMessageAt) && child.lastMessageAt >= event.afterMessageAt)) continue;
    }
    if (child) {
      const currentChild = await transport.metadata(event.sessionId);
      if (!currentChild || currentChild.id !== child.id || currentChild.workspaceId !== manifest.workspaceId || currentChild.parentSessionId !== event.parentId || currentChild.isProcessing !== false || currentChild.isArchived || currentChild.archived || currentChild.isDeleted || currentChild.lastMessageRole !== 'assistant' || (!review && currentChild.lastFinalMessageId !== child.lastFinalMessageId)) continue;
    }
    const latestOwner = await transport.metadata(binding.sessionId);
    if (!matchesOwner(latestOwner, binding, manifest.workspaceId)) continue;
    if (clock() - now > 18000 || clock() >= Date.parse(manifest.expiresAt)) return report({ status: 'inactive' });
    // Reserve before admission, so an ambiguous delivery cannot cause replay.
    const reservation = { owner: owner.id, at: new Date(clock()).toISOString(), status: 'reserved' };
    const receiptEvent = child && !review ? {...event, finalMessageId: child.lastFinalMessageId} : event;
    let deliveryReceipt;
    if (child) {
      try {
        deliveryReceipt = transport.reviews.reserve(receiptEvent, reservation);
      } catch (error) {
        recordEvidenceError(action, error);
        continue;
      }
      if (!deliveryReceipt) {
        retainedReceipts.push({action: action.id, owner: owner.id, key: receiptKey(receiptEvent), reason: 'existing-receipt'});
        continue;
      }
    }
    if (deliveryReceipt) {
      reservation.status = 'pre-send';
      reservation.reviewKey = receiptKey(receiptEvent);
      if (!review) reservation.finalMessageId = child.lastFinalMessageId;
    }
    state.reservations[action.id] = reservation;
    try {
      await persist(state);
    } catch (error) {
      if (deliveryReceipt) {
        // No RPC send has been attempted. Release only this receipt and undo
        // the local reservation, including a persist that wrote before throwing.
        delete state.reservations[action.id];
        deliveryReceipt.release();
        await persist(state);
      }
      throw error;
    }
    reservation.status = 'reserved';
    const reference = review ? ` Review sessions/${event.sessionId}/data/${event.artifact} at head ${event.head}. Check the verdict against the current PR head and record its disposition.`
      : child ? ` Read final ${child.lastFinalMessageId} from session ${child.id}.` : '';
    try {
      const result = await transport.send(owner.id, `Automated continuation under existing operator authority; this is not new approval. Mission ${manifest.missionId}, explicit outcome event ${action.id}. ${action.outcome}${reference}\nVerify which parent acceptance criteria the evidence satisfies. Start eligible unmet work within existing holds and budgets or verify pickup by its current owner. Reuse active assignments and verified returns. Record the decision and next action in the existing task. This is a finite dispatch to the existing owner, not proof of completion.`);
      reservation.status = result?.accepted === true && isId(result.messageId) ? 'submitted' : result?.accepted === false ? 'refused' : 'admission-unknown';
      if (reservation.status === 'submitted') reservation.messageId = result.messageId;
    } catch (_) {
      reservation.status = 'admission-unknown';
    }
    if (deliveryReceipt) deliveryReceipt.finish(reservation);
    await persist(state);
    return report({ status: reservation.status, action: action.id, owner: owner.id });
  }
  return report({ status: 'no-ready-action' });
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
    const result = await tick(manifest, state, {reviews: reviewFiles(fs.realpathSync(workspace), directory), metadata: id => rpc('sessions:getMetadata', [id]), send: (id, message) => rpc('sessions:sendMessage', [id, message])}, value => atomic(stateFile, value));
    console.log(JSON.stringify(result));
  } finally { fs.rmdirSync(lock); }
}
module.exports = {validate, tick, reviewFiles};
if (require.main === module) main().catch(error => { console.error(`mission-continuation: ${error.message}`); process.exitCode = 1; });
