import { spawn } from 'node:child_process';
import { writeWorkerRequest } from './worker-transport.mjs';
import { attachWorkerLifecycle } from './worker-lifecycle.mjs';
import { createInterface } from 'node:readline';
import path from 'node:path';
import fs from 'node:fs';
import { fileURLToPath } from 'node:url';
import { createWorldInfoPolicyLoader, createWorldInfoPolicyFence, inspectWorldInfoPolicyLock } from './world-info-policy-registry.mjs';
import { dispatchAuthorizedWorldInfo } from './world-info-dispatch.mjs';
import { createDispatchStateReader } from './world-info-dispatch-state.mjs';
import { prepareWorldInfoForHost } from './world-info-bridge.mjs';
import { MemoryQueueRunner } from './memory-runner.mjs';
import { readAuthoritativeWorldInfoSnapshot, readAuthoritativeWorldInfoSnapshots } from './world-info-host.mjs';
import { createWorldInfoAuthorizationHandler } from './world-info-authorization-route.mjs';
import { createWorldInfoProviderRequestGuard } from './world-info-provider-guard.mjs';

const pluginDir = path.dirname(fileURLToPath(import.meta.url));
const repoRoot = path.resolve(process.env.NOVELFORGE_REPO_ROOT || path.join(pluginDir, '..'));
const workerPath = path.join(pluginDir, 'worker.py');
const pythonCommand = process.env.NOVELFORGE_PYTHON || (process.platform === 'win32' ? 'python' : 'python3');
const dataRoot = globalThis.DATA_ROOT || process.cwd();
const databasePath = process.env.NOVELFORGE_DB_PATH || path.join(dataRoot, 'novelforge', 'novelforge.sqlite3');
const fieldRegistryPath = path.resolve(process.env.NOVELFORGE_REGISTRY_PATH || path.join(repoRoot, 'novelforge_fields.registry.json'));
// Canonicalize through the nearest existing ancestor so aliases/junctions do
// not create separate lock namespaces. The leaf may not exist on first boot.
export function canonicalWorldInfoRegistryPath(value) {
    if (typeof value !== 'string' || !value || !path.isAbsolute(value)) {
        throw new Error('World Info policy registry path must be absolute');
    }
    const absolute = path.normalize(value);
    let ancestor = absolute;
    const suffix = [];
    while (true) {
        try {
            const canonical = fs.realpathSync.native(ancestor);
            return path.join(canonical, ...suffix);
        } catch (error) {
            if (error.code !== 'ENOENT') throw error;
            // ENOENT also means a dangling symlink. Never treat an existing
            // unresolved entry as a future path: it could later redirect the lock.
            try {
                fs.lstatSync(ancestor);
                throw error;
            } catch (entryError) {
                if (entryError !== error && entryError.code !== 'ENOENT') throw entryError;
                if (entryError === error) throw error;
            }
            const parent = path.dirname(ancestor);
            if (parent === ancestor) throw error;
            suffix.unshift(path.basename(ancestor));
            ancestor = parent;
        }
    }
}
const configuredWorldInfoRegistryPath = process.env.NOVELFORGE_WORLD_INFO_POLICY_REGISTRY_PATH;
const worldInfoPolicyRegistryPath = canonicalWorldInfoRegistryPath(
    configuredWorldInfoRegistryPath === undefined
        ? path.resolve(dataRoot, 'novelforge', 'world-info-policy-registry.json')
        : configuredWorldInfoRegistryPath
);
if (fieldRegistryPath === worldInfoPolicyRegistryPath) {
    throw new Error('Adapter Field Registry and World Info Policy Registry must be separate files');
}
const allowedOperations = new Set([
    'health', 'ensure_branch', 'get_state_version', 'validate_output_contract', 'orchestrate_strict',
    'list_writing_targets', 'list_drafts', 'review_draft', 'reject_draft', 'accept_draft',
    'create_freeform_document', 'create_candidate_from_raw', 'list_freeform_drafts',
    'create_freeform_draft', 'review_freeform_draft', 'reject_freeform_draft',
    'accept_freeform_draft', 'on_swipe', 'on_swipe_delete', 'on_edit', 'on_delete',
    'enqueue_memory_extraction', 'claim_memory_task', 'heartbeat_memory_task',
    'retry_memory_task', 'quarantine_memory_task', 'complete_memory_task',
    'cancel_stale_memory_tasks', 'replay_quarantined_memory_task',
    'put_summary_projection', 'get_summary_projection', 'link_summary_lineage',
    'get_chapter_synopsis_dispatch', 'set_chapter_synopsis_dispatch',
    'record_memory_task_observation',
]);

export const info = {
    id: 'novelforge',
    name: 'NovelForge Adapter Bridge',
    description: 'Local-only bridge from SillyTavern to the NovelForge SQLite Adapter.',
};

const MAX_PENDING_WORKER_REQUESTS = 256;
let worker = null;
let workerInputFailed = false;
let shuttingDown = false;
let lineReader = null;
let nextRequestId = 1;
const pending = new Map();
let workerReady = null;
let memoryQueueRunner = null;
let installedProviderGuard = null;

function failPending(error) {
    for (const [, entry] of pending) entry.reject(error);
    pending.clear();
}

function startWorker() {
    if (shuttingDown) throw new Error('NovelForge plugin is shutting down');
    if (worker && worker.exitCode === null) {
        if (workerInputFailed) throw new Error('NovelForge worker input failed; waiting for process exit');
        return workerReady;
    }
    fs.mkdirSync(path.dirname(databasePath), { recursive: true });
    workerInputFailed = false;
    worker = spawn(pythonCommand, [workerPath], {
        cwd: repoRoot,
        stdio: ['pipe', 'pipe', 'pipe'],
        env: { ...process.env, NOVELFORGE_DB_PATH: databasePath, NOVELFORGE_REGISTRY_PATH: fieldRegistryPath, NOVELFORGE_WORLD_INFO_POLICY_REGISTRY_PATH: worldInfoPolicyRegistryPath },
        windowsHide: true,
    });
    const spawnedWorker = worker;
    // Keep a lifecycle-level listener: stdin can fail between writes, when no per-write listener exists.
    spawnedWorker.stdin.on('error', (error) => {
        // A late stdio event from an exited child must never affect its replacement.
        if (worker !== spawnedWorker) return;
        workerInputFailed = true;
        failPending(error);
        // A worker with a broken input pipe cannot serve later RPCs; terminate it
        // so the next request can start a fresh process (never replay this request).
        if (spawnedWorker.exitCode === null) spawnedWorker.kill();
    });
    const spawnedLineReader = createInterface({ input: spawnedWorker.stdout });
    lineReader = spawnedLineReader;
    spawnedLineReader.on('line', (line) => {
        let message;
        try { message = JSON.parse(line); }
        catch (error) { console.error('[NovelForge] Invalid worker response:', error); return; }
        const entry = pending.get(message.id);
        if (!entry) return;
        pending.delete(message.id);
        if (message.ok) entry.resolve(message.result);
        else {
            const error = new Error(message.error?.message || 'NovelForge worker error');
            error.name = message.error?.type || 'NovelForgeWorkerError';
            entry.reject(error);
        }
    });
    spawnedWorker.stderr.on('data', (chunk) => console.error(`[NovelForge worker] ${chunk.toString().trimEnd()}`));
    attachWorkerLifecycle({
        child: spawnedWorker,
        isCurrent: () => worker === spawnedWorker,
        onError: error => {
            workerInputFailed = true;
            failPending(error);
        },
        onExit: (code, signal) => {
            const error = new Error(`NovelForge worker exited (code=${code}, signal=${signal})`);
            failPending(error);
            worker = null;
            workerInputFailed = false;
            if (lineReader === spawnedLineReader) lineReader = null;
            spawnedLineReader.close();
        },
        closeReader: () => spawnedLineReader.close(),
    });
    workerReady = new Promise((resolve, reject) => {
        const id = nextRequestId++;
        pending.set(id, { resolve, reject });
        writeWorkerRequest(worker.stdin, { id, op: 'health', args: {} }).catch(error => {
            const entry = pending.get(id);
            if (entry) { pending.delete(id); entry.reject(error); }
        });
    });
    return workerReady;
}

async function callWorker(op, args = {}) {
    await startWorker();
    // Shutdown may begin while an existing startup-health promise is awaited.
    if (shuttingDown) throw new Error('NovelForge plugin is shutting down');
    if (!worker || worker.exitCode !== null) throw new Error('NovelForge worker is not running');
    if (pending.size >= MAX_PENDING_WORKER_REQUESTS) throw new Error('NovelForge worker request limit reached');
    const id = nextRequestId++;
    return new Promise((resolve, reject) => {
        pending.set(id, { resolve, reject });
        writeWorkerRequest(worker.stdin, { id, op, args }).catch(error => {
            const entry = pending.get(id);
            if (entry) { pending.delete(id); entry.reject(error); }
        });
    });
}

// Trusted host integration may call this only with a server-owned policy loader.
// Deliberately not registered as an HTTP endpoint until host provenance exists.
export function createTrustedWorldInfoPreparer(worldsDirectory, policyRegistryPath = worldInfoPolicyRegistryPath) {
    const loadPolicies = createWorldInfoPolicyLoader(policyRegistryPath);
    return input => prepareWorldInfoForHost({ ...input, loadPolicies, workerCall: callWorker,
        readSnapshots: names => readAuthoritativeWorldInfoSnapshots(worldsDirectory, names) });
}

/** Server-owned adapter dispatch factory. Not a native ST hook or public endpoint. */
/** Trusted server-to-server POV mapping mutation. Never exposed through /rpc or HTTP. */
export async function updateTrustedWorldInfoPovMapping(input) {
    if (!input || typeof input !== 'object' || Array.isArray(input)) {
        throw new TypeError('POV mapping input required');
    }
    return callWorker('set_world_info_pov_mapping_internal', input);
}

export function createTrustedWorldInfoDispatcher(worldsDirectory, policyRegistryPath, buildRequest, provider) {
    // The worker's SQLite mapping writer and patched ST native writers share
    // this dedicated policy registry lock, not the Adapter field-registry path.
    if (canonicalWorldInfoRegistryPath(policyRegistryPath) !== canonicalWorldInfoRegistryPath(worldInfoPolicyRegistryPath)) {
        throw new Error('World Info policy registry must match NOVELFORGE_WORLD_INFO_POLICY_REGISTRY_PATH');
    }
    // Use the worker's canonical path, never the caller's lexical alias.
    policyRegistryPath = worldInfoPolicyRegistryPath;
    const prepare=createTrustedWorldInfoPreparer(worldsDirectory,policyRegistryPath);
    const readDispatchState=createDispatchStateReader({
        readMapping:(branchUid,characterAvatar)=>callWorker('resolve_world_info_pov_mapping_internal',
            {branch_uid:branchUid,character_avatar:characterAvatar}),
        readSnapshots:names=>readAuthoritativeWorldInfoSnapshots(worldsDirectory,names),
    });
    const withPolicyFence=createWorldInfoPolicyFence(policyRegistryPath);
    const dispatch = generation => dispatchAuthorizedWorldInfo({
        prepare, generation, buildRequest, provider, readDispatchState, withPolicyFence,
    });
    // Trusted host integrations get a mutation method guarded by the exact same
    // registry lock used by dispatch and policy updates. Keep it off HTTP RPC.
    dispatch.updatePovMapping = updateTrustedWorldInfoPovMapping;
    return dispatch;
}

export async function init(router) {
    shuttingDown = false;
    // The patched ST core writer and Python Adapter use this dedicated path;
    // NOVELFORGE_REGISTRY_PATH remains reserved for the Adapter field registry.
    process.env.NOVELFORGE_WORLD_INFO_POLICY_REGISTRY_PATH = worldInfoPolicyRegistryPath;
    fs.mkdirSync(path.dirname(worldInfoPolicyRegistryPath), { recursive: true });
    try {
        fs.writeFileSync(worldInfoPolicyRegistryPath,
            JSON.stringify({ version: 1, policies: [] }, null, 2),
            { flag: 'wx', mode: 0o600 });
    } catch (error) {
        if (error.code !== 'EEXIST') throw error;
    }
    const workerHealth = await startWorker();
    if (!workerHealth ||
        workerHealth.world_info_policy_registry_path !== worldInfoPolicyRegistryPath) {
        throw new Error('World Info policy registry path mismatch between SillyTavern plugin and Adapter worker');
    }
    const providerGuard = createWorldInfoProviderRequestGuard({
        registryPath: worldInfoPolicyRegistryPath,
        workerCall: callWorker,
    });
    if (globalThis.__NOVELFORGE_WORLD_INFO_PROVIDER_GUARD__ &&
        globalThis.__NOVELFORGE_WORLD_INFO_PROVIDER_GUARD__ !== installedProviderGuard) {
        throw new Error('Another World Info provider guard is already installed');
    }
    installedProviderGuard = (request, response) => providerGuard.acquire(request, response);
    globalThis.__NOVELFORGE_WORLD_INFO_PROVIDER_GUARD__ = installedProviderGuard;
    router.post('/world-info/snapshot', async (request, response) => {
        try {
            const worldsDirectory = request.user?.directories?.worlds;
            if (typeof worldsDirectory !== 'string' || !worldsDirectory) {
                response.status(403).json({ ok: false, error: 'Authenticated SillyTavern user directory is unavailable' });
                return;
            }
            const snapshot = await readAuthoritativeWorldInfoSnapshot(
                worldsDirectory, request.body?.name);
            response.json({ ok: true, snapshot });
        } catch (error) {
            const status = error instanceof TypeError ? 400 :
                /ENOENT/.test(error.code || '') ? 404 : 422;
            response.status(status).json({ ok: false, error: error.message });
        }
    });
    router.post('/world-info/snapshots', async (request, response) => {
        const worldsDirectory = request.user?.directories?.worlds;
        if (typeof worldsDirectory !== 'string' || !worldsDirectory) {
            response.status(403).json({ ok: false, error: 'Authenticated SillyTavern user directory is unavailable' });
            return;
        }
        try {
            const snapshots = await readAuthoritativeWorldInfoSnapshots(worldsDirectory, request.body?.names);
            response.json({ ok: true, snapshots });
        } catch (error) {
            const status = error instanceof TypeError ? 400 : error.code === 'ENOENT' ? 404 : 422;
            response.status(status).json({ ok: false, error: 'Authoritative World Info snapshot set unavailable' });
        }
    });

    // Authenticated route used by the patched ST pre-injection consumer.
    router.post('/world-info/authorize', createWorldInfoAuthorizationHandler({
        registryPath: worldInfoPolicyRegistryPath,
        workerCall: callWorker,
        onAuthorized: receipt => providerGuard.rememberAuthorization(receipt),
    }));
    // Read-only operator visibility. A lock's age never authorizes takeover.
    router.get('/world-info/policy-lock', async (_request, response) => {
        try {
            const lock = await inspectWorldInfoPolicyLock(worldInfoPolicyRegistryPath);
            response.json({ ok: true, lock, recovery: 'operator_only' });
        } catch (error) {
            response.status(503).json({ ok: false, error: 'World Info policy lock state unavailable' });
        }
    });
    router.get('/health', async (_request, response) => {
        try {
            const health = await callWorker('health');
            if (health.world_info_policy_registry_path !== worldInfoPolicyRegistryPath) {
                response.status(503).json({ ok: false, error: 'World Info policy registry path mismatch' });
                return;
            }
            response.json({ ok: true, service: 'novelforge', ...health });
        } catch (error) {
            response.status(503).json({ ok: false, error: error.message });
        }
    });
    router.post('/rpc', async (request, response) => {
        const { op, args } = request.body || {};
        if (typeof op !== 'string' || !allowedOperations.has(op)) {
            response.status(400).json({ ok: false, error: 'Unsupported NovelForge operation' });
            return;
        }
        if (args !== undefined && (!args || typeof args !== 'object' || Array.isArray(args))) {
            response.status(400).json({ ok: false, error: 'args must be a JSON object' });
            return;
        }
        if (JSON.stringify(args || {}).length > 2_000_000) {
            response.status(413).json({ ok: false, error: 'NovelForge request is too large' });
            return;
        }
        try {
            const result = await callWorker(op, args || {});
            response.json({ ok: true, result });
        } catch (error) {
            const status = error.name === 'VersionConflict' ? 409 :
                error.name === 'StorageError' || error.name === 'ValidationError' ? 422 : 500;
            response.status(status).json({ ok: false, error: { type: error.name, message: error.message } });
        }
    });
    memoryQueueRunner = new MemoryQueueRunner({
        pythonCommand,
        workerCall: callWorker,
        cwd: repoRoot,
        scriptPath: path.join(pluginDir, 'memory_inference.py'),
        env: { ...process.env, NOVELFORGE_PROVIDERS_PATH: process.env.NOVELFORGE_PROVIDERS_PATH || path.join(repoRoot, 'data', 'providers.json') },
    });
    memoryQueueRunner.start();
    router.get('/memory-runner/status', (_request, response) => {
        response.json({ ok: true, result: memoryQueueRunner?.status() || { state: 'stopped', enabled: false } });
    });
    router.post('/memory-runner/enable', (_request, response) => {
        const ok = memoryQueueRunner?.enable() === true;
        response.status(ok ? 200 : 409).json({ ok, result: memoryQueueRunner?.status() });
    });
    router.post('/memory-runner/disable', (_request, response) => {
        const ok = memoryQueueRunner?.disable() === true;
        response.status(ok ? 200 : 409).json({ ok, result: memoryQueueRunner?.status() });
    });
    console.log(`[NovelForge] Local Adapter bridge ready; DB: ${databasePath}`);
}

export async function exit() {
    shuttingDown = true;
    if (globalThis.__NOVELFORGE_WORLD_INFO_PROVIDER_GUARD__ === installedProviderGuard) {
        delete globalThis.__NOVELFORGE_WORLD_INFO_PROVIDER_GUARD__;
    }
    installedProviderGuard = null;
    await memoryQueueRunner?.stop();
    memoryQueueRunner = null;
    if (!worker) {
        failPending(new Error('NovelForge plugin is shutting down'));
        return;
    }
    const current = worker;
    worker = null;
    lineReader?.close();
    lineReader = null;
    try { current.stdin.end(); } catch { /* worker may already have exited */ }
    await new Promise((resolve) => {
        let settled = false;
        const finish = () => {
            if (settled) return;
            settled = true;
            clearTimeout(forceKill);
            resolve();
        };
        if (current.exitCode !== null) return resolve();
        const forceKill = setTimeout(() => {
            try { current.kill(); } catch { /* process may already be gone */ }
        }, 3000);
        current.once('exit', finish);
        current.once('close', finish);
    });
    failPending(new Error('NovelForge plugin is shutting down'));
}