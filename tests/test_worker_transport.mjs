import test from 'node:test';
import assert from 'node:assert/strict';
import { Writable } from 'node:stream';
import { EventEmitter } from 'node:events';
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

test('asynchronous stream error rejects once without uncaught error', async () => {
    const stream = new EventEmitter();
    stream.writable = true;
    stream.destroyed = false;
    let calls = 0;
    stream.write = (payload, callback) => {
        calls++;
        setImmediate(() => { stream.emit('error', new Error('broken')); callback(new Error('broken')); });
        return false;
    };
    await assert.rejects(writeWorkerRequest(stream, {id:3}), /broken/);
    assert.equal(calls, 1);
    assert.equal(stream.listenerCount('error'), 0);
});


test('real Writable callback error remains handled through its later error event', async () => {
    const stream = new Writable({write(chunk, encoding, callback) { callback(new Error('writable failed')); }});
    await assert.rejects(writeWorkerRequest(stream, {id:4}), /writable failed/);
    await new Promise(resolve => setImmediate(resolve));
    assert.equal(stream.listenerCount('error'), 0);
});


test('stream close before write callback rejects instead of hanging', async () => {
    const stream = new EventEmitter();
    stream.writable = true;
    stream.destroyed = false;
    stream.write = () => { setImmediate(() => stream.emit('close')); return true; };
    await assert.rejects(writeWorkerRequest(stream, {id:5}), /closed before write callback/);
    assert.equal(stream.listenerCount('error'), 0);
    assert.equal(stream.listenerCount('close'), 0);
});
