import test from 'node:test';
import assert from 'node:assert/strict';
import { Writable } from 'node:stream';
import { writeWorkerRequest } from '../sillytavern-server-plugin/worker-transport.mjs';

test('false write return remains accepted and is delivered exactly once', async () => {
    const chunks=[];
    const stream=new Writable({highWaterMark:1,write(chunk,encoding,callback){
        chunks.push(chunk.toString()); setImmediate(callback);
    }});
    let calls=0;
    const original=stream.write.bind(stream);
    stream.write=(...args)=>{calls++;const accepted=original(...args);assert.equal(accepted,false);return accepted;};
    await writeWorkerRequest(stream,{id:7,op:'health'});
    assert.equal(calls,1);
    assert.deepEqual(chunks,['{"id":7,"op":"health"}\n']);
    stream.end();
});
test('write callback failure and unavailable stream reject without retry',async()=>{
    let calls=0;
    const stream={writable:true,destroyed:false,write(payload,callback){calls++;callback(new Error('broken'));return false;}};
    await assert.rejects(writeWorkerRequest(stream,{id:1}),/broken/);
    assert.equal(calls,1);
    await assert.rejects(writeWorkerRequest({writable:false},{id:2}),/unavailable/);
    const cyclic={};cyclic.self=cyclic;
    await assert.rejects(writeWorkerRequest(stream,cyclic));
    assert.equal(calls,1);
});
