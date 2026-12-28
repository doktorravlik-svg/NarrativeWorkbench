import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs/promises';
import os from 'node:os';
import path from 'node:path';
import { createWorldInfoPolicyLoader, createWorldInfoPolicyWriter } from '../sillytavern-server-plugin/world-info-policy-registry.mjs';
import { dispatchAuthorizedWorldInfo } from '../sillytavern-server-plugin/world-info-dispatch.mjs';
const policy = {branch_uid:'b',book:'lore',source_uid:1,source_hash:'a'.repeat(64),
    host_revision:1,policy_revision:1,visibility:'character',epistemic_role:'world_fact',known_by:[]};
test('registry scopes by branch and detects duplicate identities',async t=>{
    const dir=await fs.mkdtemp(path.join(os.tmpdir(),'wi-policy-'));t.after(()=>fs.rm(dir,{recursive:true,force:true}));
    const file=path.join(dir,'registry.json');
    await fs.writeFile(file,JSON.stringify({version:1,policies:[policy,{...policy,branch_uid:'other'}]}));
    const load=createWorldInfoPolicyLoader(file);
    const first=await load('b');assert.equal(first.policies.length,1);
    assert.equal(first.policies[0].host_revision,'1');assert.match(first.revision,/^[a-f0-9]{64}$/);
    await fs.writeFile(file,JSON.stringify({version:1,policies:[policy,policy]}));
    await assert.rejects(load('b'));
    await fs.writeFile(file,'{}');await assert.rejects(load('b'));
});
test('provider receives only authorized books and never original sentinel',async()=>{
    const generation={generationId:'g',books:[{entries:[{content:'SECRET SENTINEL'}]}]};
    let called=0;
    const provider=async request=>{called++;assert.equal(JSON.stringify(request).includes('SECRET'),false);return 'ok';};
    const buildRequest=async ({books})=>({messages:books.flatMap(b=>b.entries)});
    const prepare=async()=>({allowed:true,generation_id:'g',books:[{entries:[{content:'PUBLIC'}]}]});
    assert.deepEqual(await dispatchAuthorizedWorldInfo({prepare,generation,buildRequest,provider}),{dispatched:true,result:'ok'});
    assert.equal(called,1);
    const denied=await dispatchAuthorizedWorldInfo({prepare:async()=>({allowed:false}),generation,buildRequest,provider});
    assert.equal(denied.dispatched,false);assert.equal(called,1);
    const wrong=await dispatchAuthorizedWorldInfo({prepare:async()=>({allowed:true,generation_id:'other'}),generation,buildRequest,provider});
    assert.equal(wrong.dispatched,false);assert.equal(called,1);
});

test('provider is not called on malformed authorization, preparation or request failure',async()=>{
    const generation={generationId:'g'};let calls=0;
    const provider=async()=>{calls++;};
    const buildRequest=async()=>({messages:[]});
    for(const prepare of [async()=>{throw Error('SECRET');},async()=>({allowed:true,generation_id:'g'}),
        async()=>({allowed:1,generation_id:'g',books:[]}),async()=>({allowed:true,generation_id:'g',books:[]})]){
        const result=await dispatchAuthorizedWorldInfo({prepare,generation,
            buildRequest:calls===0?async()=>{throw Error('SECRET');}:buildRequest,provider});
        assert.equal(result.dispatched,false);assert.equal(JSON.stringify(result).includes('SECRET'),false);
    }
    assert.equal(calls,0);
    const result=await dispatchAuthorizedWorldInfo({prepare:async()=>({allowed:true,generation_id:'g',books:[]}),
        generation:{},buildRequest,provider});
    assert.equal(result.reason,'invalid_generation_id');assert.equal(calls,0);
});

test('registry CAS serializes writers, rejects stale and nonmonotonic updates',async t=>{
    const dir=await fs.mkdtemp(path.join(os.tmpdir(),'wi-cas-'));t.after(()=>fs.rm(dir,{recursive:true,force:true}));
    const file=path.join(dir,'registry.json');
    await fs.writeFile(file,JSON.stringify({version:1,policies:[policy]}));
    const load=createWorldInfoPolicyLoader(file), write=createWorldInfoPolicyWriter(file);
    const initial=(await load('b')).revision;
    const updated={...policy,policy_revision:2,known_by:['a']};
    const outcomes=await Promise.allSettled([write(initial,[updated]),write(initial,[updated])]);
    assert.equal(outcomes.filter(x=>x.status==='fulfilled').length,1);
    const next=(await load('b')).revision;assert.notEqual(next,initial);
    await assert.rejects(write(initial,[policy]));
    await assert.rejects(write(next,[{...updated,known_by:['b']}]));
    await assert.rejects(write(next,[policy]));
    assert.equal((await load('b')).revision,next);
    assert.deepEqual((await fs.readdir(dir)).sort(),['registry.json']);
});


### P0 — World Info policy retirement and ABA protection (28.12.2026)

- [x] Registry v1 remains readable without retired records; first cooperative write adds durable retirement records.
- [x] Full replacement automatically records removed typed identities and their last policy revision; re-creation requires a strictly higher revision.
- [x] Tombstones survive loader/writer recreation, preserve branch/book/typed UID identity, and are never supplied by callers.
- [x] Equal policy revisions compare normalized authorization semantics, independent of property order and known_by ordering.
- [x] Added regression tests for legacy migration, removal/restart/rebinding, stale CAS, typed UID distinction, malformed tombstones and semantic equality.
- [ ] No automatic tombstone compaction, external-writer protection, stale-lock recovery, native interception or real provider capture is claimed. All writers must cooperate; registry replacement/rollback outside the writer can bypass history. Exact CI pending.

- [x] Corrected CI-discovered test assembly error: restored executable Node test source from parent and retained new retirement regressions.

### P0 — Cooperative World Info dispatch fence (28.12.2026)

- [x] Added shared exclusive policy fence using the same lock as the cooperative CAS writer.
- [x] Dispatch requires a fence; lock acquisition failure denies before preparation/provider invocation.
- [x] Fence spans preparation, request construction and provider completion; concurrent cooperative writes fail while held.
- [x] Worker authorization requires exact boolean true, generation identity and books array on both reads.
- [x] Added real filesystem concurrency and provider error/cleanup regression tests.
- [ ] CI pending for this commit. Native ST interception, host snapshot write synchronization, external writers, stale lock recovery, mapping synchronization and actual provider integration remain open. Fence is conservative and holds through provider completion; all policy writers must use the same path and protocol. Provider exceptions after invocation remain uncertain and propagate.

### P0 — Dispatch revision vector and final revalidation (28.12.2026)

- [x] Added server-owned dispatch state reader and strict mapping/host snapshot revision vector.
- [x] Dispatch captures mapping and host revisions before authorization and rechecks after request construction, immediately before provider invocation.
- [x] Added private worker mapping resolver; public RPC allowlist remains unchanged.
- [x] Added trusted server-side dispatcher factory wiring policy fence, worker mapping and authoritative host snapshots.
- [x] Added tests for mapping changes, host revision changes, missing mapping, malformed snapshots and final reader failures; provider must remain uncalled.
- [ ] Exact CI pending. This is optimistic revalidation, not atomic synchronization with SQLite mapping writers or SillyTavern world-file writers. External edits may occur after final read. Native ST generation and production provider routing are not enabled by this factory. No schema migration.


### P0 — Persistent worker transport backpressure (28.12.2026)

- [x] Treat Node Writable false return as accepted buffered write, not rejection.
- [x] Preserve pending request until actual worker response or stream failure; no automatic replay of ambiguous writes.
- [x] Apply same transport to startup health and regular RPC.
- [x] Bound pending RPC requests to 256; fail before enqueue when capacity is exhausted.
- [x] Add focused Node tests and explicit backend CI step.
- [x] Prior dispatch revision-vector CI 52276489586 passed.
- [ ] Exact CI for this package pending. Native ST interception, real provider routing, stale policy lock recovery and cross-writer mapping synchronization remain open. No timeout/retry policy or automatic stale-lock takeover added.

- [x] Corrected workflow YAML assembly defect detected by GitHub before job scheduling (literal newline escapes in added step).
