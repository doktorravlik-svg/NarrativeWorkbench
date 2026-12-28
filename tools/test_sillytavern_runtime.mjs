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
import { spawn } from 'node:child_process';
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
    console.log('Verified actual local mock-provider HTTP captures for Chat/Text Completion, streaming and non-streaming; denied payloads were stopped before provider receipt.');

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
