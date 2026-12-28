import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs/promises';
import os from 'node:os';
import path from 'node:path';
import { createWorldInfoAuthorizationHandler } from '../sillytavern-server-plugin/world-info-authorization-route.mjs';

async function fixture() {
    const root = await fs.mkdtemp(path.join(os.tmpdir(), 'nf-wi-auth-route-'));
    const worlds = path.join(root, 'worlds');
    await fs.mkdir(worlds);
    const registry = path.join(root, 'registry.json');
    await fs.writeFile(registry, JSON.stringify({ version: 1, policies: [] }));
    await fs.writeFile(path.join(worlds, 'Lore.json'), JSON.stringify({
        entries: { '1': { uid: 1, content: 'A public fact.' } },
    }));
    return { root, worlds, registry, close: () => fs.rm(root, { recursive: true, force: true }) };
}

function response() {
    return {
        statusCode: 200, payload: null,
        status(code) { this.statusCode = code; return this; },
        json(payload) { this.payload = payload; return this; },
    };
}

const request = fx => ({
    user: { directories: { worlds: fx.worlds } },
    body: {
        generation_id: 'gen-1', branch_uid: 'branch-1', character_avatar: 'alice.png',
        books: [{ name: 'Lore', entries: [{ uid: 1, content: 'A public fact.' }] }],
    },
});

test('authorization route binds client candidate to server snapshot and shared writer fence', async t => {
    const fx = await fixture(); t.after(fx.close);
    let calls = 0;
    const handler = createWorldInfoAuthorizationHandler({
        registryPath: fx.registry,
        workerCall: async (op, args) => {
            calls++;
            assert.equal(op, 'authorize_host_world_info_internal');
            return { generation_id: args.generation_id, allowed: true, reason: null,
                pov_uid: 'pov-1', _mapping: { branch_uid: 'branch-1', character_avatar: 'alice.png', pov_uid: 'pov-1', revision: 1 }, books: args.books.map(book => ({ ...book, host_revision: args.host_snapshots.find(snapshot => snapshot.name === book.name)?.host_revision })) };
        },
    });
    const res = response();
    await handler(request(fx), res);
    assert.equal(res.statusCode, 200);
    assert.equal(res.payload.ok, true);
    assert.equal(res.payload.result.allowed, true);
    assert.equal(calls, 2);
    assert.equal(await fs.stat(fx.registry + '.lock').then(() => true, () => false), false);
});

test('authorization route rejects malformed requests before worker access', async t => {
    const fx = await fixture(); t.after(fx.close);
    let calls = 0;
    const handler = createWorldInfoAuthorizationHandler({
        registryPath: fx.registry, workerCall: async () => { calls++; throw Error('must not run'); },
    });
    const req = request(fx); req.body.books = [];
    const res = response();
    await handler(req, res);
    assert.equal(res.statusCode, 400);
    assert.equal(res.payload.ok, false);
    assert.equal(calls, 0);
});

test('authorization route denies when host World Info changes during revalidation', async t => {
    const fx = await fixture(); t.after(fx.close);
    let calls = 0;
    const handler = createWorldInfoAuthorizationHandler({
        registryPath: fx.registry,
        workerCall: async (op, args) => {
            calls++;
            if (calls === 1) {
                await fs.writeFile(path.join(fx.worlds, 'Lore.json'), JSON.stringify({
                    entries: { '1': { uid: 1, content: 'Changed during authorization.' } },
                }));
            }
            return { generation_id: args.generation_id, allowed: true, reason: null,
                pov_uid: 'pov-1', _mapping: { branch_uid: 'branch-1', character_avatar: 'alice.png', pov_uid: 'pov-1', revision: 1 }, books: args.books };
        },
    });
    const res = response();
    await handler(request(fx), res);
    assert.equal(res.statusCode, 200);
    assert.equal(res.payload.result.allowed, false);
    assert.equal(res.payload.result.reason, 'host_snapshot_changed');
    assert.equal(calls, 1);
});


test('authorization route fails closed when the shared writer fence is busy', async t => {
    const fx = await fixture(); t.after(fx.close);
    await fs.writeFile(fx.registry + '.lock', 'busy');
    let calls = 0;
    const handler = createWorldInfoAuthorizationHandler({
        registryPath: fx.registry, workerCall: async () => { calls++; throw Error('must not run'); },
    });
    const res = response();
    await handler(request(fx), res);
    assert.equal(res.statusCode, 503);
    assert.equal(res.payload.ok, false);
    assert.equal(calls, 0);
    assert.equal(await fs.readFile(fx.registry + '.lock', 'utf8'), 'busy');
});

test('authorization route requires authenticated user World Info directory', async t => {
    const fx = await fixture(); t.after(fx.close);
    let calls = 0;
    const handler = createWorldInfoAuthorizationHandler({
        registryPath: fx.registry, workerCall: async () => { calls++; },
    });
    const req = request(fx); req.user = null;
    const res = response();
    await handler(req, res);
    assert.equal(res.statusCode, 403);
    assert.equal(res.payload.ok, false);
    assert.equal(calls, 0);
});

test('authorization route registers a one-shot provider receipt only after allow', async t => {
    const fx = await fixture(); t.after(fx.close);
    const receipts = [];
    const handler = createWorldInfoAuthorizationHandler({
        registryPath: fx.registry,
        workerCall: async (op, args) => ({
            generation_id: args.generation_id, allowed: true, reason: null,
            pov_uid: 'pov-1', _mapping: { branch_uid: 'branch-1', character_avatar: 'alice.png', pov_uid: 'pov-1', revision: 1 }, books: args.books.map(book => ({ ...book, host_revision: args.host_snapshots.find(snapshot => snapshot.name === book.name)?.host_revision })),
        }),
        onAuthorized: async receipt => { receipts.push(receipt); },
    });
    const res = response();
    await handler(request(fx), res);
    assert.equal(res.statusCode, 200);
    assert.equal(receipts.length, 1);
    assert.equal(receipts[0].generationId, 'gen-1');
    assert.equal(receipts[0].branchUid, 'branch-1');
    assert.equal(receipts[0].worldsDirectory, fx.worlds);
});
