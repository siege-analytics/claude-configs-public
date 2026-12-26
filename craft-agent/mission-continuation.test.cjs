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
  const transport={metadata:async id=>sessions[id],send:async(id,msg)=>{assert.equal(state.reservations['review-ready'].status,'reserved');sent.push(id);return {accepted:true,messageId:'message-1'};}};
  return {manifest,state,sessions,sent,saved,transport,run:()=>tick(manifest,state,transport,x=>saved.push(JSON.parse(JSON.stringify(x))),()=>now)};
}
test('only explicit child completion wakes the idle existing root once',async()=>{const t=setup();assert.equal((await t.run()).status,'submitted');assert.equal((await t.run()).status,'no-ready-action');assert.deepEqual(t.sent,['root']);assert.equal(t.saved[0].reservations['review-ready'].status,'reserved');});
test('busy owner, unfinished child, stale child, or wrong parent does not dispatch',async()=>{for(const change of [t=>t.sessions.root.isProcessing=true,t=>t.sessions.worker.isProcessing=true,t=>t.sessions.worker.lastMessageAt=100,t=>t.sessions.worker.parentSessionId='other']){const t=setup();change(t);assert.equal((await t.run()).status,'no-ready-action');assert.equal(t.sent.length,0);}});
test('binding transfer retains dedupe and does not send to old owner',async()=>{const t=setup();await t.run();t.manifest.owners.product.sessionId='new-root';t.sessions['new-root']={...t.sessions.root,id:'new-root'};t.manifest.actions[0].event.parentId='new-root';t.sessions.worker.parentSessionId='new-root';assert.equal((await t.run()).status,'no-ready-action');assert.deepEqual(t.sent,['root']);});
test('uncertain admission reserved and never replayed',async()=>{const t=setup();t.transport.send=async()=>{throw Error('timeout');};assert.equal((await t.run()).status,'admission-unknown');assert.equal((await t.run()).status,'no-ready-action');});
test('expiry and budget are enforced; model mismatch refuses dispatch',async()=>{const t=setup();t.manifest.expiresAt=new Date(now).toISOString();assert.equal((await t.run()).status,'inactive');const b=setup();b.state.reservations={a:{},b:{}};assert.equal((await b.run()).status,'budget-exhausted');const c=setup();c.sessions.root.model='other';assert.equal((await c.run()).status,'no-ready-action');});
test('wrong mission or unbounded window fails closed',async()=>{const t=setup();t.state.missionId='other';await assert.rejects(t.run(),/state mission mismatch/);t.manifest.expiresAt=new Date(now+3*60*60*1000).toISOString();assert.throws(()=>validate(t.manifest),/invalid finite mission/);});

test('rejects child event belonging to a different owner',async()=>{const t=setup();t.manifest.actions[0].event.parentId='other';await assert.rejects(t.run(),/invalid outcome event/);});
test('native return already followed by owner activity suppresses redundant wake',async()=>{const t=setup();t.sessions.root.lastMessageAt=102;assert.equal((await t.run()).status,'no-ready-action');});
test('expiry during metadata check and owner becoming busy cannot dispatch',async()=>{const t=setup();let time=now;const transport={...t.transport,metadata:async(id)=>{if(id==='worker')time=now+60001;return t.sessions[id];}};assert.equal((await tick(t.manifest,t.state,transport,async()=>{},()=>time)).status,'inactive');const b=setup();let checks=0;b.transport.metadata=async id=>{if(id==='root'&&++checks>1)return {...b.sessions.root,isProcessing:true};return b.sessions[id];};assert.equal((await b.run()).status,'no-ready-action');});

test('cross-workspace metadata and stale final identity cannot dispatch',async()=>{for(const change of [t=>t.sessions.root.workspaceId='other',t=>t.sessions.worker.workspaceId='other',t=>t.sessions.worker.lastFinalMessageId='old-final']){const t=setup();change(t);assert.equal((await t.run()).status,'no-ready-action');}});
test('admission without acknowledgement identity is unknown and not replayed',async()=>{const t=setup();t.transport.send=async()=>({accepted:true});assert.equal((await t.run()).status,'admission-unknown');assert.equal((await t.run()).status,'no-ready-action');});
