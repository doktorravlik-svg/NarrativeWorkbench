import test from 'node:test';
import assert from 'node:assert/strict';
import { prepareWorldInfoForHost } from '../sillytavern-server-plugin/world-info-bridge.mjs';

const base = () => ({ generationId:'g', branchUid:'b', characterAvatar:'a',
    books:[{name:'lore',entries:[{uid:1,content:'PUBLIC'}, {uid:2,content:'SECRET',
        source_policy:{visibility:'character',known_by:[]}}]}],
    readSnapshots:async()=>[{name:'lore',host_revision:'b'.repeat(64)}],
    loadPolicies:async()=>({revision:'a'.repeat(64),policies:[{book:'lore',source_uid:1,host_revision:'1',visibility:'character'},
        {book:'lore',source_uid:2,host_revision:'1',visibility:'author_only'}]}) });
const worker = async (_, args) => ({allowed:true,generation_id:args.generation_id,_mapping:{branch_uid:'b',character_avatar:'a',pov_uid:'pov-1',revision:1},books:args.books.map(b=>({
    name:b.name,host_revision:args.host_snapshots.find(s=>s.name===b.name).host_revision,
    entries:b.entries.filter(e=>e.source_policy?.visibility==='character')}))});
test('server policy replaces caller policy; denied sentinel never returned', async()=>{
    const result=await prepareWorldInfoForHost({...base(),workerCall:worker});
    assert.equal(result.allowed,true);
    assert.equal(result.mapping_revision,1);
    assert.equal(result.pov_uid,'pov-1');
    assert.equal(result.policy_revision,'a'.repeat(64));
    assert.equal(JSON.stringify(result).includes('SECRET'),false);
});
test('changed policy or host snapshot denies complete batch', async()=>{
    for(const field of ['loadPolicies','readSnapshots']){
        const input=base(), original=input[field]; let n=0;
        input[field]=async(...args)=> ++n===1 ? original(...args) : [];
        const result=await prepareWorldInfoForHost({...input,workerCall:worker});
        assert.equal(result.allowed,false); assert.deepEqual(result.books,[]);
    }
});
test('mapping change and worker failure deny',async()=>{
    let n=0;
    const result=await prepareWorldInfoForHost({...base(),workerCall:async()=>{
        const x={allowed:true,generation_id:'g',_mapping:{branch_uid:'b',character_avatar:'a',pov_uid:'pov-1',revision:++n},books:[]}; return x;
    }});
    assert.equal(result.allowed,false);
    assert.equal((await prepareWorldInfoForHost({...base(),workerCall:async()=>{throw Error('SECRET');}})).allowed,false);
});

test('worker must explicitly authorize the exact generation with a books array',async()=>{
    for(const response of [{allowed:1,generation_id:'g',books:[]},{allowed:true,generation_id:'wrong',books:[]},
        {allowed:true,generation_id:'g'},{allowed:true,books:[]}]){
        const result=await prepareWorldInfoForHost({...base(),workerCall:async()=>response});
        assert.equal(result.allowed,false);assert.deepEqual(result.books,[]);
    }
});
