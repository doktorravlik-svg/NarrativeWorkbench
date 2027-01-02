import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs/promises';
import os from 'node:os';
import path from 'node:path';
import { createWorldInfoPolicyLoader, createWorldInfoPolicyWriter, createWorldInfoPolicyFence, inspectWorldInfoPolicyLock, recoverWorldInfoPolicyLock } from '../sillytavern-server-plugin/world-info-policy-registry.mjs';
import { createWorldInfoLockOwnerRecord, writeWorldInfoLockOwner, parseWorldInfoLockOwner } from '../sillytavern-server-plugin/world-info-lock-owner.mjs';
import { dispatchAuthorizedWorldInfo as dispatchRaw } from '../sillytavern-server-plugin/world-info-dispatch.mjs';
const stableState=async g=>({mapping:{branch_uid:g.branchUid,character_avatar:g.characterAvatar,pov_uid:'p',revision:1},
    snapshots:g.books.map(b=>({name:b.name,host_revision:'a'.repeat(64)}))});
const dispatchAuthorizedWorldInfo = args => dispatchRaw({withPolicyFence:async cb=>cb(),readDispatchState:stableState,...args});
const generationInput=(books=[])=>({generationId:'g',branchUid:'b',characterAvatar:'a',books});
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
    const generation=generationInput([{name:'lore',entries:[{content:'SECRET SENTINEL'}]}]);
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
    const generation=generationInput();let calls=0;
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
    assert.equal(result.reason,'invalid_generation_input');assert.equal(calls,0);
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

test('retirement survives restart, prevents ABA and preserves typed identities',async t=>{
    const dir=await fs.mkdtemp(path.join(os.tmpdir(),'wi-retired-'));t.after(()=>fs.rm(dir,{recursive:true,force:true}));
    const file=path.join(dir,'registry.json');
    const stringPolicy={...policy,source_uid:'1',policy_revision:3};
    await fs.writeFile(file,JSON.stringify({version:1,policies:[policy,stringPolicy]}));
    let load=createWorldInfoPolicyLoader(file), write=createWorldInfoPolicyWriter(file);
    const first=(await load('b')).revision;
    const removed=await write(first,[stringPolicy]);
    const disk=JSON.parse(await fs.readFile(file,'utf8'));
    assert.equal(disk.retired.length,1);assert.equal(disk.retired[0].source_uid,1);
    load=createWorldInfoPolicyLoader(file);write=createWorldInfoPolicyWriter(file);
    for(const revision of [1,0]) await assert.rejects(write(removed.revision,[stringPolicy,{...policy,policy_revision:revision}]));
    assert.equal((await load('b')).revision,removed.revision);
    const restored=await write(removed.revision,[stringPolicy,{...policy,policy_revision:2}]);
    assert.equal((await load('b')).policies.length,2);
    assert.equal(JSON.parse(await fs.readFile(file,'utf8')).retired.length,0);
    await assert.rejects(write(removed.revision,[policy]));
    assert.notEqual(restored.revision,removed.revision);
});
test('same revision accepts equivalent property and known_by order, rejects semantic changes',async t=>{
    const dir=await fs.mkdtemp(path.join(os.tmpdir(),'wi-semantic-'));t.after(()=>fs.rm(dir,{recursive:true,force:true}));
    const file=path.join(dir,'registry.json');
    const original={...policy,known_by:['a','b']};
    await fs.writeFile(file,JSON.stringify({version:1,policies:[original]}));
    const load=createWorldInfoPolicyLoader(file), write=createWorldInfoPolicyWriter(file);
    const first=(await load('b')).revision;
    const reordered={known_by:['b','a'],epistemic_role:'world_fact',visibility:'character',policy_revision:1,host_revision:1,source_hash:'a'.repeat(64),source_uid:1,book:'lore',branch_uid:'b'};
    const result=await write(first,[reordered]);
    await assert.rejects(write(result.revision,[{...reordered,source_hash:'b'.repeat(64)}]));
    assert.equal((await load('b')).revision,result.revision);
});
test('malformed or conflicting persisted tombstones fail closed',async t=>{
    const dir=await fs.mkdtemp(path.join(os.tmpdir(),'wi-bad-retired-'));t.after(()=>fs.rm(dir,{recursive:true,force:true}));
    const file=path.join(dir,'registry.json');const load=createWorldInfoPolicyLoader(file);
    const retired={branch_uid:'b',book:'lore',source_uid:1,policy_revision:1};
    for(const doc of [{version:1,policies:[],retired:[retired,retired]},
        {version:1,policies:[policy],retired:[retired]},
        {version:1,policies:[],retired:[{...retired,policy_revision:0}]},
        {version:1,policies:[],retired:{}}]){
        await fs.writeFile(file,JSON.stringify(doc));await assert.rejects(load('b'));
    }
});

test('real shared fence blocks policy revocation until provider completes',async t=>{
    const dir=await fs.mkdtemp(path.join(os.tmpdir(),'wi-fence-'));t.after(()=>fs.rm(dir,{recursive:true,force:true}));
    const file=path.join(dir,'registry.json');await fs.writeFile(file,JSON.stringify({version:1,policies:[policy]}));
    const load=createWorldInfoPolicyLoader(file),write=createWorldInfoPolicyWriter(file),fence=createWorldInfoPolicyFence(file);
    const revision=(await load('b')).revision;let release,entered;
    const ready=new Promise(r=>entered=r),gate=new Promise(r=>release=r);let calls=0;
    const dispatch=dispatchRaw({withPolicyFence:fence,readDispatchState:stableState,generation:generationInput(),
        prepare:async()=>({allowed:true,generation_id:'g',books:[]}),buildRequest:async()=>({messages:[]}),
        provider:async()=>{calls++;entered();await gate;return 'ok';}});
    await ready;
    await assert.rejects(write(revision,[]));
    const blocked=await dispatchRaw({withPolicyFence:fence,readDispatchState:stableState,generation:generationInput(),
        prepare:async()=>{throw Error('must not run');},buildRequest:async()=>({}),provider:async()=>{calls++;}});
    assert.equal(blocked.reason,'policy_fence_unavailable');assert.equal(calls,1);
    release();assert.equal((await dispatch).dispatched,true);
    await write(revision,[]);assert.equal((await load('b')).policies.length,0);
});
test('provider error propagates as uncertain and fence is released',async t=>{
    const dir=await fs.mkdtemp(path.join(os.tmpdir(),'wi-error-'));t.after(()=>fs.rm(dir,{recursive:true,force:true}));
    const file=path.join(dir,'registry.json');await fs.writeFile(file,JSON.stringify({version:1,policies:[policy]}));
    const fence=createWorldInfoPolicyFence(file);let calls=0;
    await assert.rejects(dispatchRaw({withPolicyFence:fence,readDispatchState:stableState,generation:generationInput(),
        prepare:async()=>({allowed:true,generation_id:'g',books:[]}),buildRequest:async()=>({}),
        provider:async()=>{calls++;throw Error('provider failed');}}),/provider failed/);
    assert.equal(calls,1);await fence(async()=>{});
    assert.deepEqual(await fs.readdir(dir),['registry.json']);
});

test('final revision vector rejects mapping and host changes during request build',async()=>{
    for(const field of ['mapping','snapshots']){
        let reads=0,calls=0;
        const readDispatchState=async g=>{
            const s=await stableState(g);reads++;
            if(reads===2){if(field==='mapping')s.mapping.revision=2;else s.snapshots[0].host_revision='b'.repeat(64);}
            return s;
        };
        const result=await dispatchAuthorizedWorldInfo({generation:generationInput([{name:'lore'}]),readDispatchState,
            prepare:async()=>({allowed:true,generation_id:'g',books:[]}),buildRequest:async()=>({messages:[]}),
            provider:async()=>{calls++;}});
        assert.equal(result.reason,'dispatch_state_changed');assert.equal(calls,0);assert.equal(reads,2);
    }
});
test('missing mapping, malformed snapshot and reader failures deny before provider',async()=>{
    let calls=0;
    for(const reader of [async()=>null,async()=>{throw Error('secret');},
        async g=>({...await stableState(g),mapping:null}),
        async g=>({...await stableState(g),snapshots:[{name:'wrong',host_revision:'a'.repeat(64)}]})]){
        const result=await dispatchAuthorizedWorldInfo({generation:generationInput([{name:'lore'}]),readDispatchState:reader,
            prepare:async()=>({allowed:true,generation_id:'g',books:[]}),buildRequest:async()=>({}),
            provider:async()=>{calls++;}});
        assert.equal(result.reason,'dispatch_state_unavailable');assert.equal(JSON.stringify(result).includes('secret'),false);
    }
    assert.equal(calls,0);
});
test('final state reader failure after building request still blocks provider',async()=>{
    let reads=0,calls=0;
    const result=await dispatchAuthorizedWorldInfo({generation:generationInput(),readDispatchState:async g=>{
        if(++reads===2)throw Error('unavailable');return stableState(g);
    },prepare:async()=>({allowed:true,generation_id:'g',books:[]}),buildRequest:async()=>({}),
    provider:async()=>{calls++;}});
    assert.equal(result.reason,'dispatch_state_unavailable');assert.equal(calls,0);
});

test('caller mutation during authorization cannot change generation identity or book set',async()=>{
    const generation=generationInput([{name:'lore',entries:[]}]);let calls=0,reads=0;
    const result=await dispatchAuthorizedWorldInfo({generation,readDispatchState:async g=>{
        if(++reads===1){generation.generationId='other';generation.books[0].name='other';}
        return stableState(g);
    },prepare:async g=>{assert.equal(g.generationId,'g');assert.equal(g.books[0].name,'lore');return {allowed:true,generation_id:'g',books:[]};},
    buildRequest:async()=>({}),provider:async()=>{calls++;}});
    assert.equal(result.dispatched,true);assert.equal(calls,1);
});
test('shared mutable state object cannot erase revision changes',async()=>{
    const generation=generationInput([{name:'lore'}]);const state=await stableState(generation);let reads=0,calls=0;
    const result=await dispatchAuthorizedWorldInfo({generation,readDispatchState:async()=>{
        if(++reads===2)state.mapping.revision=2;return state;
    },prepare:async()=>({allowed:true,generation_id:'g',books:[]}),buildRequest:async()=>({}),provider:async()=>{calls++;}});
    assert.equal(result.reason,'dispatch_state_changed');assert.equal(calls,0);
});


test('overlapping generation identities cannot cross the real fence or reach provider',async t=>{
    const dir=await fs.mkdtemp(path.join(os.tmpdir(),'wi-concurrent-'));
    t.after(()=>fs.rm(dir,{recursive:true,force:true}));
    const file=path.join(dir,'registry.json');
    await fs.writeFile(file,JSON.stringify({version:1,policies:[policy]}));
    const fence=createWorldInfoPolicyFence(file);
    let entered,release;
    const ready=new Promise(r=>entered=r), gate=new Promise(r=>release=r);
    const delivered=[];
    const run=id=>dispatchRaw({withPolicyFence:fence,readDispatchState:stableState,
        generation:{...generationInput(),generationId:id},
        prepare:async g=>({allowed:true,generation_id:g.generationId,books:[]}),
        buildRequest:async ({generationId})=>({generationId}),
        provider:async request=>{delivered.push(request.generationId);if(request.generationId==='first'){entered();await gate;}return request.generationId;}});
    const first=run('first');await ready;
    try {
        const second=await run('second');
        assert.deepEqual(second,{dispatched:false,reason:'policy_fence_unavailable'});
        assert.deepEqual(delivered,['first']);
    } finally {release();}
    assert.equal((await first).result,'first');
    assert.equal((await run('second')).result,'second');
    assert.deepEqual(delivered,['first','second']);
    assert.deepEqual(await fs.readdir(dir),['registry.json']);
});


test('dispatch fence attempts unlink after actual handle close reports failure',async t=>{
    const dir=await fs.mkdtemp(path.join(os.tmpdir(),'wi-close-fault-'));
    t.after(()=>fs.rm(dir,{recursive:true,force:true}));
    const file=path.join(dir,'registry.json');
    await fs.writeFile(file,JSON.stringify({version:1,policies:[policy]}));
    let unlinks=0, callbacks=0;
    const io={
        open:async (...args)=>{
            const handle=await fs.open(...args);
            return {stat:()=>handle.stat(),writeFile:(...args)=>handle.writeFile(...args),sync:()=>handle.sync(),close:async()=>{await handle.close();throw Error('injected close failure');}};
        },
        lstat:p=>fs.lstat(p),
        unlink:async p=>{unlinks++;return fs.unlink(p);}
    };
    const fence=createWorldInfoPolicyFence(file,io);
    await assert.rejects(fence(async()=>{callbacks++;return 'completed';}),/injected close failure/);
    assert.equal(callbacks,1);assert.equal(unlinks,1);
    assert.deepEqual(await fs.readdir(dir),['registry.json']);
    await createWorldInfoPolicyFence(file)(async()=>{});
});
test('unlink failure is visible and retained lock denies subsequent dispatch',async t=>{
    const dir=await fs.mkdtemp(path.join(os.tmpdir(),'wi-unlink-fault-'));
    t.after(()=>fs.rm(dir,{recursive:true,force:true}));
    const file=path.join(dir,'registry.json');
    await fs.writeFile(file,JSON.stringify({version:1,policies:[policy]}));
    const io={open:(...args)=>fs.open(...args),lstat:p=>fs.lstat(p),unlink:async()=>{throw Error('injected unlink failure');}};
    await assert.rejects(createWorldInfoPolicyFence(file,io)(async()=>{}),/injected unlink failure/);
    let calls=0;
    const result=await dispatchRaw({withPolicyFence:createWorldInfoPolicyFence(file),
        readDispatchState:stableState,generation:generationInput(),
        prepare:async()=>({allowed:true,generation_id:'g',books:[]}),
        buildRequest:async()=>({}),provider:async()=>{calls++;}});
    assert.equal(result.reason,'policy_fence_unavailable');assert.equal(calls,0);
    await fs.unlink(file+'.lock');
    await createWorldInfoPolicyFence(file)(async()=>{});
});

test('policy writer never unlinks a replaced lock path', async t => {
    const dir = await fs.mkdtemp(path.join(os.tmpdir(),'wi-writer-replace-'));
    t.after(()=>fs.rm(dir,{recursive:true,force:true}));
    const file = path.join(dir,'registry.json');
    const lockPath = file + '.lock';
    await fs.writeFile(file,JSON.stringify({version:1,policies:[policy]}));
    const revision = (await createWorldInfoPolicyLoader(file)('b')).revision;
    const io = {
        ...fs,
        rename: async (from, to) => {
            await fs.unlink(lockPath);
            await fs.writeFile(lockPath, 'replacement owner');
            return fs.rename(from, to);
        },
    };
    await assert.rejects(createWorldInfoPolicyWriter(file,io)(revision,[policy]), /lock identity changed/);
    assert.equal(await fs.readFile(lockPath,'utf8'), 'replacement owner');
});

test('writer retains primary CAS error and both lock cleanup failures', async t => {
    const dir = await fs.mkdtemp(path.join(os.tmpdir(),'wi-writer-fault-'));
    t.after(()=>fs.rm(dir,{recursive:true,force:true}));
    const file = path.join(dir,'registry.json');
    await fs.writeFile(file,JSON.stringify({version:1,policies:[policy]}));
    const closeError = new Error('injected close failure');
    const unlinkError = new Error('injected unlink failure');
    let unlinkAttempts = 0;
    const io = {
        ...fs,
        open: async (...args) => {
            const handle = await fs.open(...args);
            if (args[0] !== file+'.lock') return handle;
            return {stat:()=>handle.stat(),writeFile:(...args)=>handle.writeFile(...args),sync:()=>handle.sync(),close:async()=>{await handle.close();throw closeError;}};
        },
        unlink:async()=>{unlinkAttempts++;throw unlinkError;}
    };
    const writer = createWorldInfoPolicyWriter(file,io);
    let failure;
    try { await writer('0'.repeat(64),[policy]); } catch (error) { failure=error; }
    assert.ok(failure instanceof AggregateError);
    assert.match(failure.cause.message,/revision conflict/);
    assert.deepEqual(failure.errors,[failure.cause,closeError,unlinkError]);
    assert.equal(unlinkAttempts,1);
    assert.equal((await fs.stat(file+'.lock')).isFile(),true);
    await fs.unlink(file+'.lock');
    const revision=(await createWorldInfoPolicyLoader(file)('b')).revision;
    await createWorldInfoPolicyWriter(file)(revision,[policy]);
});

test('operator lock inspection is read-only and never claims stale ownership', async t => {
    const dir=await fs.mkdtemp(path.join(os.tmpdir(),'wi-inspect-'));
    t.after(()=>fs.rm(dir,{recursive:true,force:true}));
    const file=path.join(dir,'registry.json');
    const lock=file+'.lock';
    assert.deepEqual(await inspectWorldInfoPolicyLock(file),{state:'absent',recoverable:false});
    await fs.writeFile(lock,'unknown legacy owner');
    const before=await fs.readFile(lock,'utf8');
    const state=await inspectWorldInfoPolicyLock(file);
    assert.equal(state.state,'held_or_stale_unknown');
    assert.equal(state.recoverable,false);
    assert.equal(await fs.readFile(lock,'utf8'),before);
    await fs.unlink(lock);
    await fs.mkdir(lock);
    assert.deepEqual(await inspectWorldInfoPolicyLock(file),{state:'unsafe_type',recoverable:false});
});


test('Node policy fence writes the shared versioned lock owner record', async t => {
    const dir = await fs.mkdtemp(path.join(os.tmpdir(), 'wi-owner-format-'));
    t.after(() => fs.rm(dir, { recursive: true, force: true }));
    const file = path.join(dir, 'registry.json');
    await fs.writeFile(file, JSON.stringify({ version: 1, policies: [policy] }));
    await createWorldInfoPolicyFence(file)(async () => {
        const owner = parseWorldInfoLockOwner(await fs.readFile(file + '.lock'));
        assert.ok(owner);
        assert.equal(owner.pid, process.pid);
        assert.equal(owner.host, os.hostname());
        assert.match(owner.nonce, /^[a-f0-9]{32}$/);
        assert.equal(owner.version, 1);
    });
    await assert.rejects(fs.stat(file + '.lock'), { code: 'ENOENT' });
});

test('explicit recovery removes only a dead-owner lock matching device inode and nonce', async t => {
    const dir = await fs.mkdtemp(path.join(os.tmpdir(), 'wi-recover-stale-'));
    t.after(() => fs.rm(dir, { recursive: true, force: true }));
    const file = path.join(dir, 'registry.json');
    const lock = file + '.lock';
    const handle = await fs.open(lock, 'wx', 0o600);
    const owner = createWorldInfoLockOwnerRecord({ pid: 2147483647, host: os.hostname() });
    await writeWorldInfoLockOwner(handle, owner);
    const identity = await handle.stat({ bigint: true });
    await handle.close();
    const expectedIdentity = { dev: identity.dev.toString(), ino: identity.ino.toString() };

    const options = { host: os.hostname(), isProcessAlive: () => 'dead' };
    const inspection = await inspectWorldInfoPolicyLock(file, options);
    assert.equal(inspection.state, 'stale_candidate');
    assert.equal(inspection.recoverable, true);
    assert.equal(inspection.owner.nonce, owner.nonce);
    assert.deepEqual(inspection.identity, expectedIdentity);
    await assert.rejects(recoverWorldInfoPolicyLock(file, {
        dev: expectedIdentity.dev, ino: expectedIdentity.ino, nonce: '0'.repeat(32),
    }, options), /owner identity is unknown|does not match/i);
    assert.equal((await fs.stat(lock)).isFile(), true);

    const recovered = await recoverWorldInfoPolicyLock(file, {
        dev: expectedIdentity.dev, ino: expectedIdentity.ino, nonce: owner.nonce,
    }, options);
    assert.equal(recovered.recovered, true);
    assert.equal(recovered.owner.nonce, owner.nonce);
    assert.deepEqual(recovered.identity, expectedIdentity);
    await assert.rejects(fs.stat(lock), { code: 'ENOENT' });
    await assert.rejects(fs.stat(lock + '.recovery'), { code: 'ENOENT' });
    const auditLines = (await fs.readFile(lock + '.recovery-audit.jsonl', 'utf8')).trim().split('\n');
    const lastAudit = JSON.parse(auditLines[auditLines.length - 1]);
    assert.equal(lastAudit.outcome, 'recovered');
    assert.equal(lastAudit.recovered, true);
    assert.deepEqual(lastAudit.expected, { ...expectedIdentity, nonce: owner.nonce });
    assert.equal(lastAudit.owner.nonce, owner.nonce);
});

test('explicit recovery refuses live, unknown-host, malformed and replaced lock owners', async t => {
    const dir = await fs.mkdtemp(path.join(os.tmpdir(), 'wi-recover-refuse-'));
    t.after(() => fs.rm(dir, { recursive: true, force: true }));
    const file = path.join(dir, 'registry.json');
    const lock = file + '.lock';
    const handle = await fs.open(lock, 'wx', 0o600);
    const owner = createWorldInfoLockOwnerRecord({ pid: 2147483647, host: os.hostname() });
    await writeWorldInfoLockOwner(handle, owner);
    const identity = await handle.stat({ bigint: true });
    await handle.close();
    const expected = { dev: identity.dev.toString(), ino: identity.ino.toString(), nonce: owner.nonce };
    await assert.rejects(recoverWorldInfoPolicyLock(file, expected, {
        host: os.hostname(), isProcessAlive: () => 'alive',
    }), /alive or its state is unknown/);
    await assert.rejects(recoverWorldInfoPolicyLock(file, expected, {
        host: 'different-host', isProcessAlive: () => 'dead',
    }), /identity|owner/i);
    assert.equal((await fs.stat(lock)).isFile(), true);

    await fs.unlink(lock);
    await fs.writeFile(lock, 'legacy owner without verifiable identity');
    await assert.rejects(recoverWorldInfoPolicyLock(file, expected, {
        host: os.hostname(), isProcessAlive: () => 'dead',
    }), /identity|owner/i);
    assert.equal(await fs.readFile(lock, 'utf8'), 'legacy owner without verifiable identity');
});

test('explicit recovery refuses a replaced policy-lock inode', async t => {
    const dir = await fs.mkdtemp(path.join(os.tmpdir(), 'wi-recover-replaced-'));
    t.after(() => fs.rm(dir, { recursive: true, force: true }));
    const file = path.join(dir, 'registry.json');
    const lock = file + '.lock';
    const handle = await fs.open(lock, 'wx', 0o600);
    const owner = createWorldInfoLockOwnerRecord({ pid: 2147483647, host: os.hostname() });
    await writeWorldInfoLockOwner(handle, owner);
    const identity = await handle.stat({ bigint: true });
    await handle.close();
    await fs.rename(lock, lock + '.original');
    await fs.writeFile(lock, 'replacement lock');
    await assert.rejects(recoverWorldInfoPolicyLock(file, {
        dev: identity.dev.toString(), ino: identity.ino.toString(), nonce: owner.nonce,
    }, { host: os.hostname(), isProcessAlive: () => 'dead' }), /identity does not match/i);
    assert.equal(await fs.readFile(lock, 'utf8'), 'replacement lock');
    assert.equal((await fs.stat(lock + '.original', { bigint: true })).ino, identity.ino);
});

test('recovery lock contention refuses concurrent recovery without touching policy lock', async t => {
    const dir = await fs.mkdtemp(path.join(os.tmpdir(), 'wi-recover-busy-'));
    t.after(() => fs.rm(dir, { recursive: true, force: true }));
    const file = path.join(dir, 'registry.json');
    const lock = file + '.lock';
    const handle = await fs.open(lock, 'wx', 0o600);
    const owner = createWorldInfoLockOwnerRecord({ pid: 2147483647, host: os.hostname() });
    await writeWorldInfoLockOwner(handle, owner);
    const identity = await handle.stat({ bigint: true });
    await handle.close();
    await fs.writeFile(lock + '.recovery', 'recovery in progress');
    await assert.rejects(recoverWorldInfoPolicyLock(file, {
        dev: identity.dev.toString(), ino: identity.ino.toString(), nonce: owner.nonce,
    }, { host: os.hostname(), isProcessAlive: () => 'dead' }), { code: 'EEXIST' });
    assert.equal((await fs.stat(lock)).isFile(), true);
});

test('dispatch fence never unlinks a replaced lock path',async t=>{
    const dir=await fs.mkdtemp(path.join(os.tmpdir(),'wi-lock-replace-'));
    t.after(()=>fs.rm(dir,{recursive:true,force:true}));
    const file=path.join(dir,'registry.json');
    await fs.writeFile(file,JSON.stringify({version:1,policies:[policy]}));
    const fence=createWorldInfoPolicyFence(file);
    await assert.rejects(fence(async()=>{
        await fs.unlink(file+'.lock');
        await fs.writeFile(file+'.lock','replacement owner',{flag:'wx'});
    }),/identity changed/i);
    assert.equal(await fs.readFile(file+'.lock','utf8'),'replacement owner');
});
