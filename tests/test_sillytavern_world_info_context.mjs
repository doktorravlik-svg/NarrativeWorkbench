import test from 'node:test';
import assert from 'node:assert/strict';
import { extractSillyTavernWorldInfoContext, applyWorldInfoAuthorizationDecision } from '../sillytavern-extension/world-info-context.mjs';

test('extracts ST 1.20 active character name, avatar, tag IDs and persona avatar', () => {
    const context = {
        characterId: 1,
        groupId: null,
        characters: [{ name: 'Other', avatar: 'other.png' }, { name: 'Alice', avatar: 'alice.png' }],
        tagMap: { 'alice.png': ['tag-mages', 'tag-north', 'tag-mages'] },
    };
    assert.deepEqual(extractSillyTavernWorldInfoContext(context, 'persona-violet.png'), {
        complete: true,
        character: 'Alice',
        characterAvatar: 'alice.png',
        tags: ['tag-mages', 'tag-north'],
        persona: 'persona-violet.png',
        groupId: '',
        reason: null,
    });
});

test('does not guess an active member for group chats', () => {
    const context = {
        characterId: 1, groupId: 'group-1',
        characters: [{ name: 'Alice', avatar: 'alice.png' }],
        tagMap: { 'alice.png': [] },
    };
    assert.deepEqual(extractSillyTavernWorldInfoContext(context, 'persona.png'), {
        complete: false, reason: 'group_context_requires_explicit_member',
    });
});

test('fails closed when the active character or tag identifiers are unavailable', () => {
    assert.equal(extractSillyTavernWorldInfoContext({}, 'persona.png').complete, false);
    const malformed = {
        characterId: 0, characters: [{ name: 'Alice', avatar: 'alice.png' }],
        tagMap: { 'alice.png': ['valid', 42] },
    };
    assert.deepEqual(extractSillyTavernWorldInfoContext(malformed, 'persona.png'), {
        complete: false, reason: 'character_tag_ids_invalid',
    });
    const missingMap = {
        characterId: 0, characters: [{ name: 'Alice', avatar: 'alice.png' }],
    };
    assert.deepEqual(extractSillyTavernWorldInfoContext(missingMap, 'persona.png'), {
        complete: false, reason: 'character_tag_map_unavailable',
    });
});

test('does not treat an absent persona as an unknown identifier', () => {
    const context = {
        characterId: 0, characters: [{ name: 'Alice', avatar: 'alice.png' }],
        tagMap: {},
    };
    const result = extractSillyTavernWorldInfoContext(context, '');
    assert.equal(result.complete, true);
    assert.equal(result.persona, '');
});


test('pre-injection decision admits only server-authorized activated entry keys', () => {
    const decision = {
        required: true, authorized: false, generationId: 'gen-1',
        entries: [
            { world: 'Lore', uid: 1 },
            { world: 'Lore', uid: '2' },
            { world: 'Other', uid: 3 },
        ],
    };
    const result = {
        allowed: true, generation_id: 'gen-1',
        books: [{ name: 'Lore', entries: [{ uid: 1 }] }, { name: 'Other', entries: [] }],
    };
    assert.equal(applyWorldInfoAuthorizationDecision(decision, result), true);
    assert.equal(decision.authorized, true);
    assert.deepEqual(decision.allowedEntryKeys, ['Lore.1']);
});

test('pre-injection decision stays denied for mismatched, malformed or incomplete authorization', () => {
    const base = () => ({
        required: true, authorized: false, generationId: 'gen-2',
        entries: [{ world: 'Lore', uid: 1 }],
    });
    for (const result of [
        { allowed: true, generation_id: 'other', books: [] },
        { allowed: false, generation_id: 'gen-2', books: [] },
        { allowed: true, generation_id: 'gen-2', books: [{ name: 'Lore', entries: [{ uid: {} }] }] },
        { allowed: true, generation_id: 'gen-2', books: [] },
        { allowed: true, generation_id: 'gen-2', books: [{ name: 'Lore', entries: [] }, { name: 'Lore', entries: [] }] },
        { allowed: true, generation_id: 'gen-2', books: [{ name: 'Lore', entries: [{ uid: 1 }, { uid: 1 }] }] },
    ]) {
        const decision = base();
        assert.equal(applyWorldInfoAuthorizationDecision(decision, result), false);
        assert.equal(decision.authorized, false);
    }
});
