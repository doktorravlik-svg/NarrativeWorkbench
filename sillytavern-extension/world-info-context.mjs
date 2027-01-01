/**
 * Extract the active SillyTavern 1.20.x filter state without guessing identifiers.
 * This is an observation of the live browser context, not an authorization decision.
 */
export function extractSillyTavernWorldInfoContext(context, personaAvatar) {
    if (!context || typeof context !== 'object') {
        return { complete: false, reason: 'runtime_context_unavailable' };
    }
    if (context.groupId !== undefined && context.groupId !== null && String(context.groupId) !== '') {
        return { complete: false, reason: 'group_context_requires_explicit_member' };
    }
    const rawId = context.characterId;
    const characterId = typeof rawId === 'number' ? rawId :
        (typeof rawId === 'string' && rawId.trim() !== '' ? Number(rawId) : NaN);
    if (!Number.isSafeInteger(characterId) || characterId < 0 || !Array.isArray(context.characters)) {
        return { complete: false, reason: 'active_character_unavailable' };
    }
    const character = context.characters[characterId];
    if (!character || typeof character.name !== 'string' || !character.name.trim() ||
        typeof character.avatar !== 'string' || !character.avatar.trim()) {
        return { complete: false, reason: 'active_character_identity_incomplete' };
    }
    if (!context.tagMap || typeof context.tagMap !== 'object' || Array.isArray(context.tagMap)) {
        return { complete: false, reason: 'character_tag_map_unavailable' };
    }
    const rawTags = context.tagMap[character.avatar] ?? [];
    if (!Array.isArray(rawTags) || rawTags.some(tag => typeof tag !== 'string' || !tag.trim())) {
        return { complete: false, reason: 'character_tag_ids_invalid' };
    }
    if (typeof personaAvatar !== 'string') {
        return { complete: false, reason: 'persona_avatar_unavailable' };
    }
    return {
        complete: true,
        character: character.name,
        characterAvatar: character.avatar,
        tags: [...new Set(rawTags)],
        persona: personaAvatar,
        groupId: '',
        reason: null,
    };
}


/**
 * Complete a host pre-injection decision only from a successful, matching
 * server authorization response. ST's activated-entry map key is world.uid.
 */
export function applyWorldInfoAuthorizationDecision(decision, result) {
    if (!decision || decision.required !== true ||
        result?.allowed !== true || result.generation_id !== decision.generationId ||
        !Array.isArray(result.books) || !Array.isArray(decision.entries) ||
        decision.entries.some(entry => !entry || typeof entry.world !== 'string' ||
            !entry.world.trim() || (typeof entry.uid !== 'string' && !Number.isSafeInteger(entry.uid)))) return false;

    const activatedWorlds = new Set(decision.entries.map(entry => entry.world));
    const returnedWorlds = new Set();
    const allowed = new Set();
    for (const book of result.books) {
        if (!book || typeof book.name !== 'string' || !book.name.trim() ||
            returnedWorlds.has(book.name) || !Array.isArray(book.entries)) return false;
        returnedWorlds.add(book.name);
        for (const entry of book.entries) {
            if (!entry || (typeof entry.uid !== 'string' && !Number.isSafeInteger(entry.uid))) return false;
            const key = `${book.name}.${entry.uid}`;
            if (allowed.has(key)) return false;
            allowed.add(key);
        }
    }
    // A successful response must account for every active book. Empty or partial
    // book sets are incomplete authorization, not an allow-all result.
    if (activatedWorlds.size !== returnedWorlds.size ||
        [...activatedWorlds].some(name => !returnedWorlds.has(name))) return false;

    decision.allowedEntryKeys = decision.entries
        .filter(entry => allowed.has(`${entry.world}.${entry.uid}`))
        .map(entry => `${entry.world}.${entry.uid}`);
    decision.authorized = true;
    return true;
}
