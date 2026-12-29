#!/usr/bin/env node
// Opt-in local smoke. Does not start or reconfigure KoboldCPP.
import fs from 'node:fs';
import net from 'node:net';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

export function localEndpoint(value) {
    const u = new URL(value);
    if (u.protocol !== 'http:' || u.username || u.password || u.search || u.hash) throw new Error('Expected credential-free local HTTP URL');
    const host = u.hostname.replace(/^\[|\]$/g, '');
    const v4 = net.isIP(host) === 4 && host.split('.')[0] === '127';
    if (!(v4 || host === '::1' || host === 'localhost')) throw new Error('KoboldCPP smoke requires loopback');
    if (u.pathname !== '/') throw new Error('Expected origin URL without path');
    return u;
}
async function main() {
    const base = localEndpoint(process.env.NF_KOBOLD_URL || 'http://127.0.0.1:5001');
    const timeout = Number(process.env.NF_KOBOLD_TIMEOUT_MS || 120000);
    if (!Number.isInteger(timeout) || timeout < 1000 || timeout > 600000) throw new Error('Invalid timeout');
    const dir = path.resolve(process.env.NF_SMOKE_LOG_DIR || 'logs/local-smoke');
    fs.mkdirSync(dir, { recursive: true });
    const stamp = new Date().toISOString().replace(/[:.]/g, '-');
    const file = path.join(dir, 'koboldcpp-' + stamp + '.json');
    const report = { started_at: new Date().toISOString(), endpoint: base.origin, checks: [] };
    const save = () => fs.writeFileSync(file, JSON.stringify(report, null, 2) + '\n', { mode: 0o600 });
    async function check(name, pathname, options, validate) {
        const start = Date.now();
        const entry = { name }; report.checks.push(entry);
        try {
            const res = await fetch(new URL(pathname, base), { ...options, signal: AbortSignal.timeout(timeout), redirect: 'error' });
            entry.status = res.status;
            if (!res.ok) throw new Error('HTTP ' + res.status);
            const body = await res.json();
            validate(body);
            entry.ok = true;
        } catch (e) { entry.ok = false; entry.error = e.name; throw e; }
        finally { entry.duration_ms = Date.now() - start; save(); }
    }
    try {
        await check('model', '/api/v1/model', {}, x => {
            if (typeof x.result !== 'string' || !x.result.trim()) throw new Error('Missing model');
            report.model_present = true;
        });
        await check('generate', '/api/v1/generate', { method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify({prompt:'Reply with one word: OK.', max_length:8, temperature:0, quiet:true}) }, x => {
            if (typeof x.results?.[0]?.text !== 'string' || !x.results[0].text.trim()) throw new Error('Empty generation');
        });
        report.ok = true;
    } catch (e) { report.ok = false; console.error('KoboldCPP smoke failed; see ' + file); process.exitCode = 1; }
    finally { report.finished_at = new Date().toISOString(); save(); console.log('Log: ' + file); }
}
if (process.argv[1] && path.resolve(process.argv[1]) === fileURLToPath(import.meta.url)) await main();
