import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs/promises';
import os from 'node:os';
import path from 'node:path';
import { EventEmitter } from 'node:events';
import { createWorldInfoProviderRequestGuard } from '../sillytavern-server-plugin/world-info-provider-guard.mjs';

async function fixture(t) {
    const root = await fs.mkdtemp(path.join(os.tmpdir(), 'nf-wi-provider-'));
    const worlds = path.join(root, 'worlds');
    await fs.mkdir(worlds);
    const registry = path.join(root, 'policy.json');
    await fs.writeFile(registry, JSON.stringify({ version: 1, policies: [] }));
    const books = [{ name: 'Lore', entries: [
        { uid: 1, content: 'Allowed fact from the lorebook.' },
        { uid: 2, content: 'DENIED_SENTINEL_7f92 must never reach provider.' },
    ] }];
    await fs.writeFile(path.join(worlds, 'Lore.json'), JSON.stringify({
        entries: {
            '1': books[0].entries[0],
            '2': books[0].entries[1],
        },
    }));
    let mappingRevision = 1;
    const workerCall = async (op, args) => {
        assert.equal(op, 'authorize_host_world_info_internal');
        return {
            generation_id: args.generation_id, allowed: true, reason: null, pov_uid: 'pov-1',
            _mapping: { branch_uid: 'branch-1', character_avatar: 'alice.png', pov_uid: 'pov-1', revision: mappingRevision },
            books: args.books.map(book => ({
                name: book.name,
                host_revision: args.host_snapshots.find(snapshot => snapshot.name === book.name)?.host_revision,
                entries: book.entries.filter(entry => entry.uid === 1),
            })),
        };
    };
    const guard = createWorldInfoProviderRequestGuard({ registryPath: registry, workerCall });
    t.after(() => fs.rm(root, { recursive: true, force: true }));
    return { root, worlds, registry, books, guard, workerCall, setMappingRevision: value => { mappingRevision = value; } };
}

function generation(id = 'gen-1') {
    return { generationId: id, branchUid: 'branch-1', characterAvatar: 'alice.png',
        books: [{ name: 'Lore', entries: [
            { uid: 1, content: 'Allowed fact from the lorebook.' },
            { uid: 2, content: 'DENIED_SENTINEL_7f92 must never reach provider.' },
        ] }] };
}

async function authorize(fx, id = 'gen-1') {
    const g = generation(id);
    const result = await (async () => {
        const { prepareWorldInfoForHost } = await import('../sillytavern-server-plugin/world-info-bridge.mjs');
        const { createWorldInfoPolicyLoader } = await import('../sillytavern-server-plugin/world-info-policy-registry.mjs');
        const { readAuthoritativeWorldInfoSnapshots } = await import('../sillytavern-server-plugin/world-info-host.mjs');
        return prepareWorldInfoForHost({
            ...g, loadPolicies: createWorldInfoPolicyLoader(fx.registry), workerCall: fx.workerCall,
            readSnapshots: names => readAuthoritativeWorldInfoSnapshots(fx.worlds, names),
        });
    })();
    assert.equal(result.allowed, true);
    fx.guard.rememberAuthorization({
        ...g, result, books: fx.books, worldsDirectory: fx.worlds,
    });
}

function providerRequest(fx, id = 'gen-1', messages = [{ role: 'user', content: 'Allowed fact from the lorebook.' }]) {
    const request = new EventEmitter();
    request.user = { directories: { worlds: fx.worlds } };
    request.body = {
        messages,
        novelforge_world_info: {
            generation_id: id, branch_uid: 'branch-1', character_avatar: 'alice.png',
        },
    };
    return request;
}

async function waitForNoLock(registry) {
    for (let i = 0; i < 50; i++) {
        if (!await fs.stat(registry + '.lock').then(() => true, () => false)) return;
        await new Promise(resolve => setTimeout(resolve, 2));
    }
    assert.fail('policy lock was not released');
}

test('provider guard holds policy fence until response finish and consumes receipt once', async t => {
    const fx = await fixture(t);
    await authorize(fx);
    const request = providerRequest(fx);
    const response = new EventEmitter();
    const result = await fx.guard.acquire(request, response);
    assert.equal(result.required, true);
    assert.equal(request.body.novelforge_world_info, undefined);
    assert.equal(await fs.stat(fx.registry + '.lock').then(() => true, () => false), true);
    await assert.rejects(() => fx.guard.acquire(providerRequest(fx), new EventEmitter()), /receipt unavailable/);
    response.emit('finish');
    await waitForNoLock(fx.registry);
    assert.equal(fx.guard.pending(), 0);
});

test('provider guard rejects denied sentinel in any provider message channel', async t => {
    const fx = await fixture(t);
    await authorize(fx);
    const request = providerRequest(fx, 'gen-1', [
        { role: 'system', content: 'System prompt.' },
        { role: 'user', content: 'DENIED_SENTINEL_7f92 must never reach provider.' },
    ]);
    await assert.rejects(() => fx.guard.acquire(request, new EventEmitter()), /Denied World Info content/);
    await waitForNoLock(fx.registry);
});

test('provider guard revalidates host snapshots before acquiring dispatch lease', async t => {
    const fx = await fixture(t);
    await authorize(fx);
    await fs.writeFile(path.join(fx.worlds, 'Lore.json'), JSON.stringify({
        entries: { '1': { uid: 1, content: 'Changed allowed content.' } },
    }));
    await assert.rejects(() => fx.guard.acquire(providerRequest(fx), new EventEmitter()));
    await waitForNoLock(fx.registry);
});

test('provider guard releases fence on response close as well as finish', async t => {
    const fx = await fixture(t);
    await authorize(fx);
    const response = new EventEmitter();
    await fx.guard.acquire(providerRequest(fx), response);
    response.emit('close');
    await waitForNoLock(fx.registry);
});

test('provider guard releases fence when request is already aborted', async t => {
    const fx = await fixture(t);
    await authorize(fx);
    const request = providerRequest(fx);
    request.aborted = true;
    await assert.rejects(() => fx.guard.acquire(request, new EventEmitter()), /disconnected before dispatch/);
    await waitForNoLock(fx.registry);
});

test('provider guard rejects a changed POV mapping revision before dispatch', async t => {
    const fx = await fixture(t);
    await authorize(fx);
    fx.setMappingRevision(2);
    await assert.rejects(() => fx.guard.acquire(providerRequest(fx), new EventEmitter()));
    await waitForNoLock(fx.registry);
});

test('provider guard validates the final serialized Text Completion payload', async t => {
    const fx = await fixture(t);
    await authorize(fx);
    const request = providerRequest(fx);
    const response = new EventEmitter();
    await fx.guard.acquire(request, response);
    assert.throws(() => request.novelforgeWorldInfoValidate(JSON.stringify({
        prompt: 'DENIED_SENTINEL_7f92 must never reach provider.',
    })), /final provider payload/);
    response.emit('finish');
    await waitForNoLock(fx.registry);
});

test('provider guard validates the final serialized Chat Completion wire body', async t => {
    const fx = await fixture(t);
    await authorize(fx);
    const request = providerRequest(fx);
    const response = new EventEmitter();
    await fx.guard.acquire(request, response);
    const serializedProviderBody = JSON.stringify({
        model: 'local-test-model',
        messages: [
            { role: 'system', content: 'Allowed fact from the lorebook.' },
            { role: 'user', content: 'DENIED_SENTINEL_7f92 must never reach provider.' },
        ],
        stream: true,
    });
    assert.throws(() => request.novelforgeWorldInfoValidate(serializedProviderBody), /final provider payload/);
    response.emit('finish');
    await waitForNoLock(fx.registry);
});

test('provider guard rejects a changed policy-registry revision before dispatch', async t => {
    const fx = await fixture(t);
    await authorize(fx);
    await fs.writeFile(fx.registry, JSON.stringify({ version: 1, policies: [], retired: [] }));
    await assert.rejects(() => fx.guard.acquire(providerRequest(fx), new EventEmitter()));
    await waitForNoLock(fx.registry);
});
