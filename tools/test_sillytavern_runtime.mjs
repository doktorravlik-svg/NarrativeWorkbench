#!/usr/bin/env node
/**
 * Boots the pinned, patched SillyTavern server in an isolated data directory,
 * lets SillyTavern's own plugin-loader discover NovelForge, and probes the
 * live plugin routes. This is a loader/worker smoke test, not a provider-wire
 * or World Info authorization acceptance test.
 */
import fs from 'node:fs';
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
let server;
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
    const browserNextSection = config.indexOf('\\n# ', browserStart);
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
        NOVELFORGE_REGISTRY_PATH: path.join(tempRoot, 'data', 'novelforge', 'field-registry.json'),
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
    fs.rmSync(tempRoot, { recursive: true, force: true });
}
