#!/usr/bin/env node
/**
 * Boots the pinned, patched SillyTavern server in an isolated data directory,
 * lets SillyTavern's own plugin-loader discover NovelForge, and probes the
 * live plugin routes, then captures actual outbound Chat/Text Completion
 * provider requests. Authorization in the wire fixture is synthetic and does
 * not replace browser-to-Adapter ACL acceptance.
 */
import fs from 'node:fs';
import http from 'node:http';
import os from 'node:os';
import path from 'node:path';
import { spawn, spawnSync } from 'node:child_process';
import { fileURLToPath } from 'node:url';

const repoRoot = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const stRoot = path.resolve(process.argv[2] || '');
if (!process.argv[2] || !fs.existsSync(path.join(stRoot, 'server.js'))) {
    throw new Error('Usage: node tools/test_sillytavern_runtime.mjs <pinned-SillyTavern-checkout>');
}

const tempRoot = fs.mkdtempSync(path.join(os.tmpdir(), 'narrativeworkbench-st-runtime-'));
const port = Number(process.env.NF_ST_TEST_PORT || 18120);
const pluginTarget = path.join(stRoot, 'plugins', 'novelforge');
const configPath = path.join(stRoot, 'config.yaml');
const wireFixtureSource = path.join(repoRoot, 'tests', 'fixtures', 'sillytavern-provider-wire-test');
const wireFixtureTarget = path.join(stRoot, 'plugins', 'novelforge-provider-wire-test');
let server;
let providerServer;
let providerPort;
const providerCaptures = [];
let logs = '';
let stopping = false;

function log(chunk) {
    const value = chunk.toString();
    logs = (logs + value).slice(-30000);
    process.stdout.write(value);
}

async function stopServer() {
    if (!server || server.exitCode !== null) return;
    stopping = true;
    server.kill('SIGTERM');
    await Promise.race([
        new Promise(resolve => server.once('exit', resolve)),
        new Promise(resolve => setTimeout(resolve, 10000)),
    ]);
    if (server.exitCode === null) server.kill('SIGKILL');
}

try {
    fs.mkdirSync(path.dirname(pluginTarget), { recursive: true });
    fs.cpSync(path.join(repoRoot, 'sillytavern-server-plugin'), pluginTarget, { recursive: true });
    fs.cpSync(wireFixtureSource, wireFixtureTarget, { recursive: true });

    providerServer = http.createServer(async (request, response) => {
        const chunks = [];
        for await (const chunk of request) chunks.push(chunk);
        const raw = Buffer.concat(chunks).toString('utf8');
        let body;
        try { body = JSON.parse(raw); } catch { body = null; }
        providerCaptures.push({ url: request.url, body, raw });
        if (body?.model === 'wire-delay-model') {
            await new Promise(resolve => {
                const timer = setTimeout(resolve, 1500);
                response.once('close', () => { clearTimeout(timer); resolve(); });
            });
            if (response.destroyed || response.writableEnded) return;
        }
        response.setHeader('Content-Type', body?.stream ? 'text/event-stream' : 'application/json');
        response.setHeader('Cache-Control', 'no-cache');
        if (body?.stream) {
            response.writeHead(200);
            response.write('data: {"id":"wire-test","choices":[{"index":0,"delta":{"content":"ok"}}]}\n\n');
            response.end('data: [DONE]\n\n');
        } else if (String(request.url).includes('/chat/completions')) {
            response.writeHead(200);
            response.end(JSON.stringify({ id: 'wire-test', choices: [{ index: 0, message: { role: 'assistant', content: 'ok' }, finish_reason: 'stop' }] }));
        } else {
            response.writeHead(200);
            response.end(JSON.stringify({ id: 'wire-test', choices: [{ index: 0, text: 'ok', finish_reason: 'stop' }] }));
        }
    });
    await new Promise((resolve, reject) => {
        providerServer.once('error', reject);
        providerServer.listen(0, '127.0.0.1', resolve);
    });
    providerPort = providerServer.address().port;

    let config = fs.readFileSync(path.join(stRoot, 'default', 'config.yaml'), 'utf8');
    const replaceOnce = (source, pattern, replacement, label) => {
        if (!pattern.test(source)) throw new Error(`SillyTavern default config no longer contains expected ${label}`);
        return source.replace(pattern, replacement);
    };
    config = replaceOnce(config, /^dataRoot: .*$/m, `dataRoot: ${path.join(tempRoot, 'data')}`, 'dataRoot');
    config = replaceOnce(config, /^port: 8000$/m, `port: ${port}`, 'default port');
    config = replaceOnce(config, /^enableServerPlugins: false$/m, 'enableServerPlugins: true', 'server plugin toggle');
    config = replaceOnce(config, /^enableServerPluginsAutoUpdate: true$/m, 'enableServerPluginsAutoUpdate: false', 'plugin auto-update toggle');
    const browserStart = config.indexOf('browserLaunch:');
    if (browserStart < 0) throw new Error('SillyTavern default config has no browserLaunch section');
    const browserNextSection = config.indexOf('\n# ', browserStart);
    const browserEnd = browserNextSection < 0 ? config.length : browserNextSection;
    const browserBlock = config.slice(browserStart, browserEnd);
    if (!browserBlock.includes('  enabled: true')) throw new Error('SillyTavern default config no longer contains expected browser launch toggle');
    config = config.slice(0, browserStart) + browserBlock.replace('  enabled: true', '  enabled: false') + config.slice(browserEnd);
    fs.writeFileSync(configPath, config);

    const env = {
        ...process.env,
        NODE_ENV: 'production',
        NOVELFORGE_REPO_ROOT: repoRoot,
        NOVELFORGE_PYTHON: process.env.NOVELFORGE_PYTHON || 'python',
        NOVELFORGE_DB_PATH: path.join(tempRoot, 'data', 'novelforge', 'runtime-smoke.sqlite3'),
        NOVELFORGE_REGISTRY_PATH: path.join(repoRoot, 'novelforge_fields.registry.json'),
        NOVELFORGE_WORLD_INFO_POLICY_REGISTRY_PATH: path.join(tempRoot, 'data', 'novelforge', 'world-info-policy-registry.json'),
    };
    server = spawn(process.execPath, ['server.js', '--disableCsrf'], {
        cwd: stRoot,
        env,
        stdio: ['ignore', 'pipe', 'pipe'],
        windowsHide: true,
    });
    server.stdout.on('data', log);
    server.stderr.on('data', log);

    const baseUrl = `http://127.0.0.1:${port}`;
    const deadline = Date.now() + 90000;
    let health = null;
    let lastFailure = 'server did not answer';
    while (Date.now() < deadline) {
        if (server.exitCode !== null) throw new Error(`SillyTavern exited early with code ${server.exitCode}`);
        try {
            const response = await fetch(`${baseUrl}/api/plugins/novelforge/health`, {
                signal: AbortSignal.timeout(2500),
            });
            const body = await response.json();
            if (response.ok && body.ok === true && body.service === 'novelforge') {
                health = body;
                break;
            }
            lastFailure = `HTTP ${response.status}: ${JSON.stringify(body)}`;
        } catch (error) {
            lastFailure = error.message;
        }
        await new Promise(resolve => setTimeout(resolve, 1000));
    }
    if (!health) throw new Error(`SillyTavern plugin health route never became ready: ${lastFailure}`);
    if (typeof health.schema_version !== 'string' || typeof health.adapter_release !== 'string') {
        throw new Error(`Plugin worker returned incomplete health metadata: ${JSON.stringify(health)}`);
    }
    if (health.world_info_policy_registry_path !==
        fs.realpathSync.native(env.NOVELFORGE_WORLD_INFO_POLICY_REGISTRY_PATH)) {
        throw new Error(`Plugin/worker World Info policy registry path mismatch: ${JSON.stringify(health)}`);
    }

    const lockResponse = await fetch(`${baseUrl}/api/plugins/novelforge/world-info/policy-lock`, {
        signal: AbortSignal.timeout(5000),
    });
    const lockBody = await lockResponse.json();
    if (!lockResponse.ok || lockBody.ok !== true || lockBody.recovery !== 'operator_only') {
        throw new Error(`World Info policy-lock route failed: HTTP ${lockResponse.status} ${JSON.stringify(lockBody)}`);
    }

    const postJson = async (url, body) => {
        const response = await fetch(url, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(body),
            signal: AbortSignal.timeout(15000),
        });
        const raw = await response.text();
        let parsed;
        try { parsed = JSON.parse(raw); } catch { parsed = raw; }
        return { status: response.status, ok: response.ok, body: parsed, raw };
    };
    const providerUrl = 'http://127.0.0.1:' + providerPort + '/v1';
    const chatRoute = '/api/backends/chat-completions/generate';
    const textRoute = '/api/backends/text-completions/generate';
    const sleep = ms => new Promise(resolve => setTimeout(resolve, ms));
    const waitForCapture = async (target, timeoutMs = 5000) => {
        const deadline = Date.now() + timeoutMs;
        while (providerCaptures.length < target) {
            if (Date.now() > deadline) throw new Error('provider request was not observed');
            await sleep(25);
        }
    };
    const chatPayload = (envelope, content, stream = false, model = 'wire-test-model') => ({
        ...(envelope ? { novelforge_world_info: envelope } : {}),
        chat_completion_source: 'openai',
        reverse_proxy: providerUrl,
        proxy_password: 'wire-test-key',
        model,
        messages: [{ role: 'system', content },
            { role: 'user', content: 'Write one sentence.' }],
        stream,
        max_tokens: 16,
    });

    // Real production plugin route + real Adapter worker: provision a branch,
    // explicit POV mapping and policy registry, then authorize and dispatch.
    const ensureLiveBranch = await postJson(baseUrl + '/api/plugins/novelforge/rpc', {
        op: 'ensure_branch',
        args: { branch_uid: 'live-wi-branch', story_uid: 'live-wi-story', chat_uid: 'live-wi-chat' },
    });
    if (!ensureLiveBranch.ok || ensureLiveBranch.body?.ok !== true) {
        throw new Error('Live branch setup failed: ' + JSON.stringify(ensureLiveBranch));
    }
    const liveBookName = 'NovelForgeLiveAuthorize';
    const liveAllowed = 'LIVE_ALLOWED_WORLD_FACT';
    const liveDenied = 'LIVE_DENIED_WORLD_SENTINEL';
    const liveEntries = [
        { uid: 1, content: liveAllowed },
        { uid: 2, content: liveDenied },
    ];
    const writeLiveBook = async entries => {
        const written = await postJson(
            baseUrl + '/api/plugins/novelforge-provider-wire-test/worlds-book',
            { name: liveBookName, entries });
        if (!written.ok || written.body?.ok !== true) {
            throw new Error('Live book write failed: ' + JSON.stringify(written));
        }
    };
    await writeLiveBook(liveEntries);
    const pythonCommand = process.env.NOVELFORGE_PYTHON || 'python';
    const provision = spawnSync(pythonCommand, [
        path.join(repoRoot, 'tools', 'st_world_info_live_fixture.py'),
        env.NOVELFORGE_DB_PATH, env.NOVELFORGE_REGISTRY_PATH,
        env.NOVELFORGE_WORLD_INFO_POLICY_REGISTRY_PATH,
        'live-wi-branch', 'live-wi.png', 'live-pov', liveBookName, '1', liveAllowed,
    ], { cwd: repoRoot, env: { ...process.env, PYTHONPATH: repoRoot }, encoding: 'utf8' });
    if (provision.status !== 0) {
        throw new Error('Live World Info fixture provisioning failed: ' +
            (provision.stderr || provision.stdout || provision.error?.message));
    }
    const authorizeLive = async generationId => {
        const authorized = await postJson(baseUrl + '/api/plugins/novelforge/world-info/authorize', {
            generation_id: generationId,
            branch_uid: 'live-wi-branch',
            character_avatar: 'live-wi.png',
            books: [{ name: liveBookName, entries: liveEntries }],
        });
        if (!authorized.ok || authorized.body?.ok !== true ||
            authorized.body?.result?.allowed !== true) {
            throw new Error('Live authorize route denied: ' + JSON.stringify(authorized));
        }
        const result = authorized.body.result;
        if (result.pov_uid !== 'live-pov' || !Array.isArray(result.books) ||
            result.books.length !== 1 || result.books[0].name !== liveBookName ||
            JSON.stringify(result.books[0].entries.map(entry => entry.uid)) !== '[1]') {
            throw new Error('Live authorize route returned unexpected entries: ' + JSON.stringify(result));
        }
        return {
            generation_id: generationId,
            branch_uid: 'live-wi-branch',
            character_avatar: 'live-wi.png',
        };
    };
    const liveEnvelope = await authorizeLive('live-authorize-1');
    const liveBefore = providerCaptures.length;
    const liveDispatch = await postJson(baseUrl + chatRoute,
        chatPayload(liveEnvelope, liveAllowed));
    if (!liveDispatch.ok || providerCaptures.length !== liveBefore + 1) {
        throw new Error('Live authorized provider dispatch failed: ' + JSON.stringify(liveDispatch));
    }
    const liveCapture = providerCaptures[providerCaptures.length - 1];
    if (!liveCapture.raw.includes(liveAllowed) ||
        liveCapture.raw.includes(liveDenied) ||
        liveCapture.raw.includes('novelforge_world_info')) {
        throw new Error('Live provider body failed content/envelope assertions: ' + liveCapture.raw);
    }
    const liveReplayBefore = providerCaptures.length;
    const liveReplay = await postJson(baseUrl + chatRoute, chatPayload(liveEnvelope, liveAllowed));
    if (liveReplay.status < 400 || providerCaptures.length !== liveReplayBefore) {
        throw new Error('Replayed live authorization receipt was not rejected: ' + JSON.stringify(liveReplay));
    }
    // TOCTOU: change the host World Info file after authorization, before the
    // provider call. The provider guard must fail closed on snapshot mismatch.
    const toctouEnvelope = await authorizeLive('live-authorize-toctou');
    await writeLiveBook([{ uid: 1, content: liveAllowed + '_CHANGED' },
        { uid: 2, content: liveDenied }]);
    const toctouBefore = providerCaptures.length;
    const toctouDispatch = await postJson(baseUrl + chatRoute,
        chatPayload(toctouEnvelope, liveAllowed + '_CHANGED'));
    if (toctouDispatch.status < 400 || providerCaptures.length !== toctouBefore) {
        throw new Error('TOCTOU host World Info change was not rejected: ' + JSON.stringify(toctouDispatch));
    }
    console.log('Verified real /world-info/authorize route, Adapter POV mapping/policy registry, one-shot receipt replay rejection and TOCTOU snapshot fail-closed.');

    const wireBooks = [{
        name: 'NovelForgeProviderWire',
        entries: [
            { uid: 1, content: 'ALLOWED_PROVIDER_WIRE_FACT' },
            { uid: 2, content: 'DENIED_PROVIDER_WIRE_SENTINEL' },
        ],
    }];
    const armWireReceipt = async generationId => {
        const armed = await postJson(baseUrl + '/api/plugins/novelforge-provider-wire-test/arm', {
            generation_id: generationId,
            branch_uid: 'provider-wire-test-branch',
            character_avatar: 'provider-wire-test.png',
            books: wireBooks,
        });
        if (!armed.ok || armed.body?.result?.allowed !== true) {
            throw new Error('Synthetic provider-wire authorization fixture failed: ' + JSON.stringify(armed));
        }
        return {
            generation_id: generationId,
            branch_uid: 'provider-wire-test-branch',
            character_avatar: 'provider-wire-test.png',
        };
    };
    const exerciseProviderWire = async (kind, stream, denied = false) => {
        const generationId = 'wire-' + kind + '-' + String(stream) + '-' + String(denied);
        const envelope = await armWireReceipt(generationId);
        const providerUrl = 'http://127.0.0.1:' + providerPort + '/v1';
        const payload = kind === 'chat' ? {
            novelforge_world_info: envelope,
            chat_completion_source: 'openai',
            reverse_proxy: providerUrl,
            proxy_password: 'wire-test-key',
            model: 'wire-test-model',
            messages: [{ role: 'system', content: 'ALLOWED_PROVIDER_WIRE_FACT' },
                { role: 'user', content: denied ? 'DENIED_PROVIDER_WIRE_SENTINEL' : 'Write one sentence.' }],
            stream,
            max_tokens: 16,
        } : {
            novelforge_world_info: envelope,
            api_type: 'generic',
            api_server: providerUrl,
            model: 'wire-test-model',
            prompt: denied ? 'DENIED_PROVIDER_WIRE_SENTINEL' : 'ALLOWED_PROVIDER_WIRE_FACT',
            stream,
            max_tokens: 16,
        };
        const route = kind === 'chat'
            ? '/api/backends/chat-completions/generate'
            : '/api/backends/text-completions/generate';
        const before = providerCaptures.length;
        const result = await postJson(baseUrl + route, payload);
        if (denied) {
            if (result.status < 400) throw new Error(kind + ' denied wire request unexpectedly succeeded');
            if (providerCaptures.length !== before) {
                throw new Error(kind + ' denied content reached the mock provider');
            }
            return;
        }
        if (!result.ok) throw new Error(kind + ' provider-wire request failed: ' + JSON.stringify(result));
        if (providerCaptures.length !== before + 1) {
            throw new Error(kind + ' provider did not receive exactly one request');
        }
        const captured = providerCaptures[providerCaptures.length - 1];
        if (!captured.body || typeof captured.body !== 'object' ||
            captured.body.stream !== stream ||
            captured.body.model !== 'wire-test-model') {
            throw new Error(kind + ' provider did not receive the expected parsed JSON request: ' + captured.raw);
        }
        if (kind === 'chat' && !/chat\/completions(?:\?|$)/.test(captured.url)) {
            throw new Error('Chat Completion used an unexpected provider route: ' + captured.url);
        }
        const serialized = captured.raw;
        if (!serialized.includes('ALLOWED_PROVIDER_WIRE_FACT') ||
            serialized.includes('DENIED_PROVIDER_WIRE_SENTINEL') ||
            serialized.includes('novelforge_world_info')) {
            throw new Error(kind + ' provider wire body failed content/envelope assertions: ' + captured.raw);
        }
        if (stream && !result.raw.includes('[DONE]')) {
            throw new Error(kind + ' streaming response was not relayed through SillyTavern');
        }
    };
    for (const kind of ['chat', 'text']) {
        for (const stream of [false, true]) {
            await exerciseProviderWire(kind, stream, false);
            await exerciseProviderWire(kind, stream, true);
        }
    }
    // One-shot receipt replay on the fixture guard: same envelope twice.
    const replayEnvelope = await armWireReceipt('wire-replay');
    const replayBefore = providerCaptures.length;
    const replayFirst = await postJson(baseUrl + chatRoute,
        chatPayload(replayEnvelope, 'ALLOWED_PROVIDER_WIRE_FACT'));
    if (!replayFirst.ok || providerCaptures.length !== replayBefore + 1) {
        throw new Error('Receipt first use failed: ' + JSON.stringify(replayFirst));
    }
    const replaySecond = await postJson(baseUrl + chatRoute,
        chatPayload(replayEnvelope, 'ALLOWED_PROVIDER_WIRE_FACT'));
    if (replaySecond.status < 400 || providerCaptures.length !== replayBefore + 1) {
        throw new Error('Receipt replay was not rejected: ' + JSON.stringify(replaySecond));
    }
    // Quiet/unenveloped generation passes through without an authorization envelope.
    const quietBefore = providerCaptures.length;
    const quiet = await postJson(baseUrl + chatRoute,
        chatPayload(null, 'QUIET_UNENVELOPED_PROMPT'));
    if (!quiet.ok || providerCaptures.length !== quietBefore + 1 ||
        !providerCaptures[providerCaptures.length - 1].raw.includes('QUIET_UNENVELOPED_PROMPT')) {
        throw new Error('Unenveloped provider request failed: ' + JSON.stringify(quiet));
    }
    // Overlapping generation: the first request holds the policy fence until the
    // delayed provider response finishes; the overlapping second request must
    // fail closed without reaching the provider, and the fence must release.
    const overlapFirstEnvelope = await armWireReceipt('wire-overlap-first');
    const overlapSecondEnvelope = await armWireReceipt('wire-overlap-second');
    const overlapBefore = providerCaptures.length;
    const overlapFirstPromise = postJson(baseUrl + chatRoute,
        chatPayload(overlapFirstEnvelope, 'ALLOWED_PROVIDER_WIRE_FACT', false, 'wire-delay-model'));
    await waitForCapture(overlapBefore + 1);
    const overlapSecond = await postJson(baseUrl + chatRoute,
        chatPayload(overlapSecondEnvelope, 'ALLOWED_PROVIDER_WIRE_FACT'));
    const overlapFirst = await overlapFirstPromise;
    if (!overlapFirst.ok) throw new Error('Overlapping first request failed: ' + JSON.stringify(overlapFirst));
    if (overlapSecond.status < 400) {
        throw new Error('Overlapping second request was not fenced: ' + JSON.stringify(overlapSecond));
    }
    if (providerCaptures.length !== overlapBefore + 1 ||
        providerCaptures[overlapBefore].raw.includes('DENIED_PROVIDER_WIRE_SENTINEL')) {
        throw new Error('Overlapping request leaked to the provider');
    }
    // Client abort / Express close: abort a delayed provider request and prove
    // the fence is released so a following generation can authorize/dispatch.
    const abortEnvelope = await armWireReceipt('wire-abort');
    const abortBefore = providerCaptures.length;
    const abortController = new AbortController();
    const abortPromise = fetch(baseUrl + chatRoute, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(chatPayload(abortEnvelope, 'ALLOWED_PROVIDER_WIRE_FACT', false, 'wire-delay-model')),
        signal: abortController.signal,
    }).then(response => ({ ok: response.ok, status: response.status }), () => ({ aborted: true }));
    await waitForCapture(abortBefore + 1);
    abortController.abort();
    await abortPromise;
    let lockState = null;
    const lockDeadline = Date.now() + 5000;
    while (Date.now() < lockDeadline) {
        const probe = await fetch(baseUrl + '/api/plugins/novelforge/world-info/policy-lock', {
            signal: AbortSignal.timeout(3000),
        });
        const body = await probe.json();
        lockState = body?.lock?.state;
        if (lockState === 'absent') break;
        await sleep(50);
    }
    if (lockState !== 'absent') {
        throw new Error('World Info policy lock was not released after client abort: ' + lockState);
    }
    const afterAbortEnvelope = await armWireReceipt('wire-after-abort');
    const afterAbortBefore = providerCaptures.length;
    const afterAbort = await postJson(baseUrl + chatRoute,
        chatPayload(afterAbortEnvelope, 'ALLOWED_PROVIDER_WIRE_FACT'));
    if (!afterAbort.ok || providerCaptures.length !== afterAbortBefore + 1) {
        throw new Error('Generation after client abort failed: ' + JSON.stringify(afterAbort));
    }
    console.log('Verified actual local mock-provider HTTP captures for Chat/Text Completion, streaming and non-streaming; denied payloads were stopped before provider receipt.');
    console.log('Verified one-shot receipt replay rejection, unenveloped/quiet pass-through, overlapping-generation fence and client-abort lock release.');

    if (!logs.includes('Initializing plugin from') || !logs.includes('server plugin(s) are currently loaded')) {
        throw new Error('SillyTavern did not report loading a server plugin through its native plugin-loader');
    }
    console.log(`\nRuntime smoke passed: SillyTavern ${JSON.parse(fs.readFileSync(path.join(stRoot, 'package.json'), 'utf8')).version}; Node ${process.versions.node}; Adapter ${health.adapter_release}; schema ${health.schema_version}`);
    console.log('Verified native plugin-loader discovery, plugin initialization, persistent Python worker health, and the mounted policy-lock route.');
} catch (error) {
    console.error(error);
    if (logs) console.error('\n--- SillyTavern log tail ---\n' + logs);
    process.exitCode = 1;
} finally {
    await stopServer();
    if (providerServer) await new Promise(resolve => providerServer.close(resolve));
    fs.rmSync(tempRoot, { recursive: true, force: true });
}
