'use strict';
const test = require('node:test');
const assert = require('node:assert/strict');
const {tick, validate} = require('./mission-continuation.cjs');
const now = Date.parse('2026-12-26T15:40:00Z');
function setup() {
  const manifest = {version:1,missionId:'ei-test',workspaceId:'workspace',enabled:true,startsAt:new Date(now-1000).toISOString(),expiresAt:new Date(now+60000).toISOString(),maxDispatches:2,owners:{product:{sessionId:'root',model:'claude-sonnet-5-5',connection:'claude-max'}},actions:[{id:'review-ready',role:'product',outcome:'Review the exact returned PR and continue eligible board work.',event:{kind:'child-final',sessionId:'worker',parentId:'root',afterMessageAt:100,previousFinalMessageId:'old-final'}}]};
  const state={missionId:'ei-test',reservations:{}};
  const sessions={root:{id:'root',workspaceId:'workspace',isProcessing:false,model:'claude-sonnet-5-5',llmConnection:'claude-max'},worker:{id:'worker',workspaceId:'workspace',lastFinalMessageId:'new-final',parentSessionId:'root',isProcessing:false,lastMessageRole:'assistant',lastMessageAt:101}};
  const sent=[];const saved=[];
  const transport={reviews:{reserve:()=>({finish(){},release(){}})},metadata:async id=>sessions[id],send:async(id,msg)=>{assert.equal(state.reservations['review-ready'].status,'reserved');sent.push(id);return {accepted:true,messageId:'message-1'};}};
  return {manifest,state,sessions,sent,saved,transport,run:()=>tick(manifest,state,transport,x=>saved.push(JSON.parse(JSON.stringify(x))),()=>now)};
}
test('child completion sends the parent-criteria instruction once', async () => {
  const t = setup();
  t.manifest.actions[0].outcome = 'ZIP allocation passed; the parent also requires dated boundary assignments.';
  const messages = [];
  t.transport.send = async (owner, message) => {
    messages.push({owner, message});
    return {accepted:true, messageId:'pilot-return'};
  };
  t.sessions.root.isProcessing = true;
  assert.equal((await t.run()).status, 'no-ready-action');
  t.sessions.root.isProcessing = false;
  assert.equal((await t.run()).status, 'submitted');
  assert.equal((await t.run()).status, 'no-ready-action');
  assert.equal(messages.length, 1);
  assert.equal(messages[0].owner, 'root');
  assert.match(messages[0].message, /requires dated boundary assignments/);
  assert.match(messages[0].message, /parent acceptance criteria/);
  assert.match(messages[0].message, /verify pickup by its current owner/);
});

test('only explicit child completion wakes the idle existing root once',async()=>{const t=setup();assert.equal((await t.run()).status,'submitted');assert.equal((await t.run()).status,'no-ready-action');assert.deepEqual(t.sent,['root']);assert.equal(t.saved[0].reservations['review-ready'].status,'pre-send');});
test('busy owner, unfinished child, stale child, or wrong parent does not dispatch',async()=>{for(const change of [t=>t.sessions.root.isProcessing=true,t=>t.sessions.worker.isProcessing=true,t=>t.sessions.worker.lastMessageAt=99,t=>t.sessions.worker.parentSessionId='other']){const t=setup();change(t);assert.equal((await t.run()).status,'no-ready-action');assert.equal(t.sent.length,0);}});
test('binding transfer retains dedupe and does not send to old owner',async()=>{const t=setup();await t.run();t.manifest.owners.product.sessionId='new-root';t.sessions['new-root']={...t.sessions.root,id:'new-root'};t.manifest.actions[0].event.parentId='new-root';t.sessions.worker.parentSessionId='new-root';assert.equal((await t.run()).status,'no-ready-action');assert.deepEqual(t.sent,['root']);});
test('uncertain admission reserved and never replayed',async()=>{const t=setup();t.transport.send=async()=>{throw Error('timeout');};assert.equal((await t.run()).status,'admission-unknown');assert.equal((await t.run()).status,'no-ready-action');});
test('expiry and budget are enforced; model mismatch refuses dispatch',async()=>{const t=setup();t.manifest.expiresAt=new Date(now).toISOString();assert.equal((await t.run()).status,'inactive');const b=setup();b.state.reservations={a:{},b:{}};assert.equal((await b.run()).status,'budget-exhausted');const c=setup();c.sessions.root.model='other';assert.equal((await c.run()).status,'no-ready-action');});
test('wrong mission or unbounded window fails closed',async()=>{const t=setup();t.state.missionId='other';await assert.rejects(t.run(),/state mission mismatch/);t.manifest.expiresAt=new Date(now+3*60*60*1000).toISOString();assert.throws(()=>validate(t.manifest),/invalid finite mission/);});

test('rejects child event belonging to a different owner',async()=>{const t=setup();t.manifest.actions[0].event.parentId='other';await assert.rejects(t.run(),/invalid outcome event/);});
test('unrelated owner activity cannot consume a final and renewals deliver each exact result once', async t => {
  const f = reviewFixture(t);
  f.manifest.actions[0].event = setup().manifest.actions[0].event;
  f.sessions.worker.lastMessageAt = 100;
  const messages = [];
  f.transport.send = async (id, message) => {
    messages.push(message);
    return {accepted:true, messageId:'ack'};
  };
  assert.equal((await f.run()).status, 'submitted');
  const [receipt] = f.fs.readdirSync(f.receipts);
  const first = JSON.parse(f.fs.readFileSync(f.path.join(f.receipts, receipt)));
  assert.equal(first.finalMessageId, 'new-final');
  assert.equal(first.messageId, 'ack');
  f.manifest.missionId = f.state.missionId = 'renewed';
  f.state.reservations = {};
  assert.equal((await f.run()).status, 'no-ready-action');
  f.sessions.worker.lastFinalMessageId = 'next-final';
  assert.equal((await f.run()).status, 'submitted');
  assert.match(messages[0], /new-final/);
  assert.match(messages[1], /next-final/);
});
test('the first observed final may share its baseline timestamp', async () => {
  const f = setup();
  f.manifest.actions[0].event.previousFinalMessageId = null;
  f.sessions.worker.lastMessageAt = 100;
  assert.equal((await f.run()).status, 'submitted');
});
test('a changing final waits for a stable read', async () => {
  const f = setup();
  let reads = 0;
  f.transport.metadata = async id => id === 'worker' && ++reads === 2
    ? {...f.sessions.worker, lastFinalMessageId:'another'} : f.sessions[id];
  assert.equal((await f.run()).status, 'no-ready-action');
});
test('expiry during metadata check and owner becoming busy cannot dispatch',async()=>{const t=setup();let time=now;const transport={...t.transport,metadata:async(id)=>{if(id==='worker')time=now+60001;return t.sessions[id];}};assert.equal((await tick(t.manifest,t.state,transport,async()=>{},()=>time)).status,'inactive');const b=setup();let checks=0;b.transport.metadata=async id=>{if(id==='root'&&++checks>1)return {...b.sessions.root,isProcessing:true};return b.sessions[id];};assert.equal((await b.run()).status,'no-ready-action');});

test('cross-workspace metadata and stale final identity cannot dispatch',async()=>{for(const change of [t=>t.sessions.root.workspaceId='other',t=>t.sessions.worker.workspaceId='other',t=>t.sessions.worker.lastFinalMessageId='old-final']){const t=setup();change(t);assert.equal((await t.run()).status,'no-ready-action');}});
test('admission without acknowledgement identity is unknown and not replayed',async()=>{const t=setup();t.transport.send=async()=>({accepted:true});assert.equal((await t.run()).status,'admission-unknown');assert.equal((await t.run()).status,'no-ready-action');});

function reviewFixture(t) {
  const fs = require('node:fs');
  const path = require('node:path');
  const {tmpdir} = require('node:os');
  const {reviewFiles} = require('./mission-continuation.cjs');
  const workspace = fs.realpathSync(fs.mkdtempSync(path.join(tmpdir(), 'mission-review-')));
  t.after(() => fs.rmSync(workspace, {recursive:true, force:true}));
  const data = path.join(workspace, 'sessions/worker/data');
  const receipts = path.join(workspace, 'mission-continuation');
  fs.mkdirSync(data, {recursive:true});
  fs.mkdirSync(receipts);
  const fixture = setup();
  const event = {kind:'review-file', sessionId:'worker', parentId:'root',
    head:'0123456789abcdef0123456789abcdef01234567', artifact:'review-123-01234567.md'};
  fixture.manifest.actions[0].event = event;
  fixture.sessions.root.lastMessageAt = 800;
  fixture.transport.reviews = reviewFiles(workspace, receipts);
  return {...fixture, fs, path, data, receipts, event, file:path.join(data, event.artifact)};
}

test('later unrelated parent activity cannot consume an exact review receipt', async t => {
  const f = reviewFixture(t);
  f.fs.writeFileSync(f.file, 'Changes required.');
  let message;
  f.transport.send = async (id, body) => { message = body; return {accepted:true,messageId:'admitted'}; };
  assert.equal((await f.run()).status, 'submitted');
  assert.ok(message.includes('sessions/worker/data/' + f.event.artifact));
  assert.ok(message.includes(f.event.head));
  assert.match(message, /parent acceptance criteria/);
  assert.match(message, /Record the decision and next action/);
  const [receipt] = f.fs.readdirSync(f.receipts);
  assert.equal(JSON.parse(f.fs.readFileSync(f.path.join(f.receipts, receipt))).messageId, 'admitted');
  f.manifest.missionId = f.state.missionId = 'next-window';
  f.state.reservations = {};
  assert.equal((await f.run()).status, 'no-ready-action');
});

test('review waits for the requested physical file from the bound idle reader', async t => {
  const f = reviewFixture(t);
  const other = f.path.join(f.data, 'review-222-abcdef01.md');
  f.fs.writeFileSync(other, 'A different assignment');
  assert.equal((await f.run()).status, 'no-ready-action');
  f.fs.symlinkSync(other, f.file);
  assert.equal((await f.run()).status, 'no-ready-action');
  f.fs.unlinkSync(f.file);
  f.fs.writeFileSync(f.file, '');
  assert.equal((await f.run()).status, 'no-ready-action');
  f.fs.writeFileSync(f.file, 'Review result');
  for (const change of [{parentSessionId:'retired'}, {workspaceId:'other'}, {isArchived:true}, {isProcessing:true}]) {
    const old = f.sessions.worker;
    f.sessions.worker = {...old,...change};
    assert.equal((await f.run()).status,'no-ready-action');
    f.sessions.worker = old;
  }
  assert.equal(f.fs.readdirSync(f.receipts).length, 0);
});

test('review validation rejects traversal, invalid PR number and mismatched head', async t => {
  const f = reviewFixture(t);
  for (const artifact of ['../review-123-01234567.md','review-0-01234567.md','review-123-76543210.md']) {
    f.event.artifact = artifact;
    assert.throws(() => validate(f.manifest), /invalid review/);
  }
});

test('uncertain review admission remains reserved when the mission and owner change', async t => {
  const f = reviewFixture(t);
  f.fs.writeFileSync(f.file, 'Review result');
  f.transport.send = async () => { throw Error('lost response'); };
  assert.equal((await f.run()).status,'admission-unknown');
  f.manifest.missionId = f.state.missionId = 'successor-mission';
  f.manifest.owners.product.sessionId = f.event.parentId = f.sessions.worker.parentSessionId = 'new-root';
  f.sessions['new-root'] = {...f.sessions.root,id:'new-root'};
  f.state.reservations = {};
  assert.equal((await f.run()).status,'no-ready-action');
});

test('a looping review symlink leaves an independent ready action eligible', async t => {
  const f = reviewFixture(t);
  f.fs.symlinkSync(f.file, f.file);
  f.manifest.actions.push({...f.manifest.actions[0], id:'independent', event:{kind:'ready'}});
  f.transport.send = async () => ({accepted:true,messageId:'independent-message'});
  assert.equal((await f.run()).action, 'independent');
  assert.deepEqual(Object.keys(f.state.reservations), ['independent']);
  assert.deepEqual(f.fs.readdirSync(f.receipts), []);
});

test('an unexpected evidence stat failure is reported without blocking later actions', async t => {
  const f = reviewFixture(t);
  f.transport.reviews.present = () => { throw Object.assign(Error('stat denied'), {code:'EACCES'}); };
  f.manifest.actions.push({...f.manifest.actions[0], id:'independent', event:{kind:'ready'}});
  f.transport.send = async () => ({accepted:true,messageId:'independent-message'});
  const result = await f.run();
  assert.equal(result.action, 'independent');
  assert.deepEqual(result.evidenceErrors, [{action:'review-ready',code:'EACCES'}]);
  assert.deepEqual(Object.keys(f.state.reservations), ['independent']);
});

test('a failed pre-send persist releases the never-sent review reservation', async t => {
  const f = reviewFixture(t);
  f.fs.writeFileSync(f.file, 'Review result');
  for (const writeBeforeError of [false, true]) {
    let writes = 0;
    let saved;
    const persist = value => {
      if (++writes === 1) {
        if (writeBeforeError) saved = JSON.parse(JSON.stringify(value));
        throw Error('pre-send persist failed');
      }
      saved = JSON.parse(JSON.stringify(value));
    };
    await assert.rejects(tick(f.manifest, f.state, f.transport, persist, () => now), /pre-send persist failed/);
    assert.equal(f.sent.length, 0);
    assert.deepEqual(f.fs.readdirSync(f.receipts), []);
    assert.deepEqual(f.state.reservations, {});
    assert.deepEqual(saved.reservations, {});
  }
  assert.equal((await f.run()).status, 'submitted');
  assert.deepEqual(f.sent, ['root']);
});

test('a stale pre-send state entry recovers after rollback persistence also failed', async t => {
  const f = reviewFixture(t);
  f.fs.writeFileSync(f.file, 'Review result');
  let saved;
  let writes = 0;
  const persist = value => {
    if (++writes === 1) saved = JSON.parse(JSON.stringify(value));
    throw Error('storage unavailable');
  };
  await assert.rejects(tick(f.manifest, f.state, f.transport, persist, () => now), /storage unavailable/);
  assert.equal(f.sent.length, 0);
  assert.equal(saved.reservations['review-ready'].status, 'pre-send');
  assert.deepEqual(f.fs.readdirSync(f.receipts), []);
  f.state.reservations = saved.reservations;
  const originalHead = f.event.head;
  f.event.head = '01234567' + 'f'.repeat(32);
  assert.equal((await f.run()).status, 'no-ready-action');
  assert.equal(f.sent.length, 0);
  f.event.head = originalHead;
  f.manifest.maxDispatches = 1;
  assert.equal((await f.run()).status, 'submitted');
  assert.deepEqual(f.sent, ['root']);
  assert.equal((await f.run()).status, 'budget-exhausted');
});

test('persistence failure after send cannot replay a durable review receipt', async t => {
  const f = reviewFixture(t);
  f.fs.writeFileSync(f.file, 'Review result');
  let saved;
  const persist = value => {
    if (saved) throw Error('storage unavailable after send');
    saved = JSON.parse(JSON.stringify(value));
  };
  await assert.rejects(tick(f.manifest, f.state, f.transport, persist, () => now), /storage unavailable after send/);
  assert.deepEqual(f.sent, ['root']);
  assert.equal(saved.reservations['review-ready'].status, 'pre-send');
  assert.equal(f.fs.readdirSync(f.receipts).length, 1);
  f.state.reservations = saved.reservations;
  f.manifest.maxDispatches = 1;
  const retained = await f.run();
  assert.equal(retained.status, 'budget-exhausted');
  assert.deepEqual(retained.retainedReceipts, [{action:'review-ready', owner:'root',
    key:saved.reservations['review-ready'].reviewKey, reason:'pre-send-state'}]);
  f.manifest.missionId = f.state.missionId = 'next-window';
  f.state.reservations = {};
  assert.equal((await f.run()).status, 'no-ready-action');
  assert.deepEqual(f.sent, ['root']);
});

test('an unreadable pre-send receipt stays reserved without blocking an independent action', async t => {
  const f = reviewFixture(t);
  f.fs.writeFileSync(f.file, 'Review result');
  let saved;
  const persist = value => {
    if (saved) throw Error('storage unavailable after send');
    saved = JSON.parse(JSON.stringify(value));
  };
  await assert.rejects(tick(f.manifest, f.state, f.transport, persist, () => now), /storage unavailable after send/);
  f.state.reservations = saved.reservations;
  const prior = f.state.reservations['review-ready'];
  f.transport.reviews.hasReservation = () => { throw Object.assign(Error('receipt stat failed'), {code:'EIO'}); };
  f.manifest.actions.push({...f.manifest.actions[0], id:'independent', event:{kind:'ready'}});
  f.transport.send = async () => ({accepted:true,messageId:'independent-message'});
  const result = await f.run();
  assert.equal(result.action, 'independent');
  assert.deepEqual(result.evidenceErrors, [{action:'review-ready',code:'EIO'}]);
  assert.deepEqual(f.state.reservations['review-ready'], prior);
  assert.equal(f.fs.readdirSync(f.receipts).length, 1);
  assert.equal((await f.run()).status, 'budget-exhausted');
});

test('a nested manager must match its bound parent on both reads', async () => {
  const f = setup();
  f.sessions.root.parentSessionId = 'foreman';
  assert.equal((await f.run()).status, 'no-ready-action');
  f.manifest.owners.product.parentId = 'another-manager';
  assert.equal((await f.run()).status, 'no-ready-action');
  f.manifest.owners.product.parentId = 'foreman';
  assert.equal((await f.run()).status, 'submitted');
});

test('partial storage write cannot claim an unsent result or prevent independent work', async t => {
  for (const kind of ['child-final', 'review-file']) {
    const f = reviewFixture(t);
    if (kind === 'child-final') f.manifest.actions[0].event = setup().manifest.actions[0].event;
    else f.fs.writeFileSync(f.file, 'Review verdict');
    f.manifest.actions.push({...f.manifest.actions[0], id:'independent', event:{kind:'ready'}});
    f.transport.send = async (id, message) => {
      f.sent.push(message);
      return {accepted:true, messageId:'ack'};
    };
    const write = f.fs.writeFileSync;
    const fault = t.mock.method(f.fs, 'writeFileSync', (fd, bytes, options) => {
      if (typeof fd !== 'number') return write(fd, bytes, options);
      write(fd, bytes.slice(0, 9));
      throw Object.assign(Error('storage full'), {code:'ENOSPC'});
    });
    const result = await f.run();
    fault.mock.restore();
    assert.deepEqual(result.evidenceErrors, [{action:'review-ready', code:'ENOSPC'}]);
    assert.equal(result.action, 'independent');
    assert.deepEqual(f.fs.readdirSync(f.receipts), []);
    assert.equal((await f.run()).action, 'review-ready');
    assert.equal(f.sent.length, 2);
  }
});
