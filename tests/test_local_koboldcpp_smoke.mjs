import { test } from 'node:test';
import assert from 'node:assert/strict';
import { spawn } from 'node:child_process';
import { createServer } from 'node:http';
import fs from 'node:fs/promises';
import os from 'node:os';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { localEndpoint } from '../tools/test_local_koboldcpp.mjs';

const script = fileURLToPath(new URL('../tools/test_local_koboldcpp.mjs', import.meta.url));
test('loopback URL policy', () => {
    for (const u of ['http://127.0.0.1:5001', 'http://localhost:5001', 'http://[::1]:5001']) assert.ok(localEndpoint(u));
    for (const u of ['http://example.com', 'http://user@localhost', 'http://localhost/api', 'http://localhost/?x=1', 'https://localhost']) assert.throws(() => localEndpoint(u));
});
async function fixture(t, handler) {
    const dir = await fs.mkdtemp(path.join(os.tmpdir(), 'nf-kobold-'));
    t.after(() => fs.rm(dir, { recursive:true, force:true }));
    const server = createServer(handler);
    await new Promise(resolve => server.listen(0, '127.0.0.1', resolve));
    t.after(() => new Promise(resolve => server.close(resolve)));
    const url = 'http://127.0.0.1:' + server.address().port;
    const run = () => new Promise((resolve,reject) => {
        const p = spawn(process.execPath,[script],{env:{...process.env,NF_KOBOLD_URL:url,NF_SMOKE_LOG_DIR:dir}});
        let stderr=''; p.stderr.on('data', x => stderr+=x);
        p.on('error',reject); p.on('close',code=>resolve({code,stderr}));
    });
    return {dir,run};
}
async function report(dir) {
    const names = await fs.readdir(dir);
    assert.equal(names.length,1);
    return JSON.parse(await fs.readFile(path.join(dir,names[0]),'utf8'));
}
test('successful smoke checks model and generation without persisting content', async t => {
    const requests=[];
    const f=await fixture(t, async (req,res)=>{
        requests.push(req.url);
        if(req.url==='/api/v1/model') {res.end(JSON.stringify({result:'private-model-name'}));return;}
        let body=''; for await(const chunk of req) body+=chunk;
        assert.equal(JSON.parse(body).prompt,'Reply with one word: OK.');
        res.end(JSON.stringify({results:[{text:'private-output'}]}));
    });
    assert.equal((await f.run()).code,0);
    assert.deepEqual(requests,['/api/v1/model','/api/v1/generate']);
    const r=await report(f.dir);
    assert.equal(r.ok,true); assert.equal(r.model_present,true);
    assert.deepEqual(r.checks.map(x=>x.name),['model','generate']);
    assert.doesNotMatch(JSON.stringify(r),/private-model-name|private-output/);
});
test('HTTP failure stops before generation and produces failed report', async t => {
    let count=0;
    const f=await fixture(t,(_req,res)=>{count++;res.writeHead(503);res.end();});
    assert.equal((await f.run()).code,1);
    assert.equal(count,1);
    const r=await report(f.dir);
    assert.equal(r.ok,false); assert.equal(r.checks[0].status,503);
});
test('empty generation fails after model check', async t => {
    const f=await fixture(t,(req,res)=>res.end(JSON.stringify(req.url.endsWith('model')?{result:'model'}:{results:[{text:''}]})));
    assert.equal((await f.run()).code,1);
    const r=await report(f.dir);
    assert.equal(r.ok,false); assert.equal(r.checks[1].ok,false);
});
