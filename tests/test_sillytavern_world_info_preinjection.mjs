import test from 'node:test';
import assert from 'node:assert/strict';
import { createWorldInfoPreInjectionHandler } from '../sillytavern-extension/world-info-preinjection.mjs';

function fixture(overrides = {}) {
    const context = {
        chatId: 'chat-1',
        characterId: 0,
        characters: [{ name: 'Alice', avatar: 'alice.png' }],
        tagMap: { 'alice.png': ['tag-one'] },
        chatMetadata: { novelforge: { chat_id: 'chat-1', branch_uid: 'branch-1' } },
    };
    const calls = { fetch: [], loads: [], errors: [] };
    const identity = { branch_uid: 'branch-1' };
    const dependencies = {
        getContext: () => context,
        getUserAvatar: () => 'persona.png',
        ensureChatBranch: async () => identity,
        getChatIdentity: ctx => ctx.chatMetadata?.novelforge,
        loadWorldInfo: async name => {
            calls.loads.push(name);
            return { entries: {
                one: { uid: 1, content: 'Allowed lore fact.' },
                two: { uid: 2, content: 'Denied lore secret.' },
            } };
        },
        getRequestHeaders: () => ({ 'X-ST-Test': 'yes' }),
        fetchImpl: async (url, options) => {
            calls.fetch.push({ url, options, body: JSON.parse(options.body) });
            return {
                ok: true,
                async json() {
                    return {
                        ok: true,
                        result: {
                            allowed: true,
                            generation_id: 'generation-1',
                            books: [{ name: 'Lore', entries: [{ uid: 1 }] }],
                        },
                    };
                },
            };
        },
        onError: error => calls.errors.push(error),
        ...overrides,
    };
    const decision = {
        required: true,
        generationId: 'generation-1',
        chatId: 'chat-1',
        characterAvatar: 'alice.png',
        entries: [{ world: 'Lore', uid: 1 }, { world: 'Lore', uid: 2 }],
    };
    return { context, calls, identity, dependencies, decision };
}

test('pre-injection handler sends exact generation, branch, avatar and active books then applies allow set', async () => {
    const fx = fixture();
    const handler = createWorldInfoPreInjectionHandler(fx.dependencies);
    await handler(fx.decision);
    assert.equal(fx.calls.fetch.length, 1);
    const call = fx.calls.fetch[0];
    assert.equal(call.url, '/api/plugins/novelforge/world-info/authorize');
    assert.equal(call.options.method, 'POST');
    assert.equal(call.options.headers['X-ST-Test'], 'yes');
    assert.deepEqual(call.body, {
        generation_id: 'generation-1',
        branch_uid: 'branch-1',
        character_avatar: 'alice.png',
        books: [{
            name: 'Lore',
            entries: [
                { uid: 1, content: 'Allowed lore fact.' },
                { uid: 2, content: 'Denied lore secret.' },
            ],
        }],
    });
    assert.equal(fx.decision.authorized, true);
    assert.deepEqual(fx.decision.allowedEntryKeys, ['Lore.1']);
    assert.equal(fx.decision.branchUid, 'branch-1');
    assert.equal(fx.decision.characterAvatar, 'alice.png');
});

test('pre-injection handler fails closed if chat changes during branch setup', async () => {
    const fx = fixture({
        ensureChatBranch: async () => {
            fx.context.chatId = 'chat-2';
            return { branch_uid: 'branch-1' };
        },
    });
    await createWorldInfoPreInjectionHandler(fx.dependencies)(fx.decision);
    assert.equal(fx.calls.fetch.length, 0);
    assert.notEqual(fx.decision.authorized, true);
});

test('pre-injection handler fails closed if chat changes while books are loading', async () => {
    const fx = fixture({
        loadWorldInfo: async () => {
            fx.context.chatId = 'chat-2';
            return { entries: { one: { uid: 1, content: 'Allowed lore fact.' } } };
        },
    });
    await createWorldInfoPreInjectionHandler(fx.dependencies)(fx.decision);
    assert.equal(fx.calls.fetch.length, 0);
    assert.notEqual(fx.decision.authorized, true);
});

test('pre-injection handler fails closed on incomplete character identity', async () => {
    const fx = fixture();
    fx.context.characters[0].avatar = '';
    await createWorldInfoPreInjectionHandler(fx.dependencies)(fx.decision);
    assert.equal(fx.calls.fetch.length, 0);
    assert.notEqual(fx.decision.authorized, true);
});

test('pre-injection handler fails closed on non-ok or partial authorization response', async t => {
    for (const response of [
        { ok: false, async json() { return { ok: true, result: {} }; } },
        { ok: true, async json() { return { ok: false, result: {} }; } },
        { ok: true, async json() { return { ok: true, result: {
            allowed: true, generation_id: 'generation-1', books: [],
        } }; } },
    ]) {
        const fx = fixture({ fetchImpl: async () => response });
        await createWorldInfoPreInjectionHandler(fx.dependencies)(fx.decision);
        assert.notEqual(fx.decision.authorized, true);
    }
});

test('pre-injection handler contains fetch failures and reports them', async () => {
    const fx = fixture({ fetchImpl: async () => { throw new Error('offline'); } });
    await createWorldInfoPreInjectionHandler(fx.dependencies)(fx.decision);
    assert.equal(fx.decision.authorized, undefined);
    assert.equal(fx.calls.errors.length, 1);
    assert.match(fx.calls.errors[0].message, /offline/);
});

test('pre-injection handler ignores non-required events and malformed activated book names', async () => {
    const fx = fixture();
    const handler = createWorldInfoPreInjectionHandler(fx.dependencies);
    await handler({ required: false });
    fx.decision.entries = [{ world: '', uid: 1 }];
    await handler(fx.decision);
    assert.equal(fx.calls.fetch.length, 0);
});
