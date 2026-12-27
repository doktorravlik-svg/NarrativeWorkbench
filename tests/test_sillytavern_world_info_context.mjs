import test from 'node:test';
import assert from 'node:assert/strict';
import { extractSillyTavernWorldInfoContext } from '../sillytavern-extension/world-info-context.mjs';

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
