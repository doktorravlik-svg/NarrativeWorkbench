import {
    extractSillyTavernWorldInfoContext,
    applyWorldInfoAuthorizationDecision,
} from './world-info-context.mjs';

/**
 * Build the awaited ST pre-injection listener with explicit runtime dependencies.
 * This keeps browser context changes and the authorization envelope testable
 * without importing the full SillyTavern UI runtime.
 */
export function createWorldInfoPreInjectionHandler({
    getContext,
    getUserAvatar,
    ensureChatBranch,
    getChatIdentity,
    loadWorldInfo,
    getRequestHeaders,
    fetchImpl = globalThis.fetch,
    onError = error => console.warn('[NovelForge] Native World Info authorization failed closed:', error),
}) {
    if (![getContext, getUserAvatar, ensureChatBranch, getChatIdentity, loadWorldInfo,
        getRequestHeaders, fetchImpl].every(value => typeof value === 'function')) {
        throw new TypeError('World Info pre-injection dependencies are required');
    }

    return async decision => {
        if (decision?.required !== true) return;
        try {
            const generationContext = getContext();
            const generationChatId = String(generationContext.chatId || generationContext.getCurrentChatId?.() || '');
            if (typeof decision.chatId !== 'string' || !decision.chatId || generationChatId !== decision.chatId) return;
            const runtimeContext = extractSillyTavernWorldInfoContext(generationContext, getUserAvatar());
            if (!runtimeContext.complete || runtimeContext.characterAvatar !== decision.characterAvatar) return;

            const identity = await ensureChatBranch();
            const contextAfterBranch = getContext();
            if (String(contextAfterBranch.chatId || contextAfterBranch.getCurrentChatId?.() || '') !== decision.chatId) return;
            const identityAfterBranch = getChatIdentity(contextAfterBranch);
            if (identityAfterBranch?.branch_uid !== identity.branch_uid) return;

            const activated = Array.isArray(decision.entries) ? decision.entries : [];
            const names = [...new Set(activated.map(entry => entry?.world))];
            if (!names.length || names.some(name => typeof name !== 'string' || !name.trim())) return;
            const books = [];
            for (const name of names) {
                const data = await loadWorldInfo(name);
                if (!data?.entries || typeof data.entries !== 'object' || Array.isArray(data.entries)) return;
                books.push({ name, entries: Object.values(data.entries) });
            }

            const latestContext = getContext();
            if (String(latestContext.chatId || latestContext.getCurrentChatId?.() || '') !== decision.chatId) return;
            const latestRuntimeContext = extractSillyTavernWorldInfoContext(latestContext, getUserAvatar());
            if (!latestRuntimeContext.complete || latestRuntimeContext.characterAvatar !== decision.characterAvatar) return;
            const latestIdentity = getChatIdentity(latestContext);
            if (latestIdentity?.branch_uid !== identity.branch_uid) return;

            const response = await fetchImpl('/api/plugins/novelforge/world-info/authorize', {
                method: 'POST',
                headers: { ...getRequestHeaders(), 'Content-Type': 'application/json' },
                body: JSON.stringify({
                    generation_id: decision.generationId,
                    branch_uid: identity.branch_uid,
                    character_avatar: runtimeContext.characterAvatar,
                    books,
                }),
            });
            if (!response.ok) return;
            const payload = await response.json();
            if (payload?.ok !== true) return;
            if (applyWorldInfoAuthorizationDecision(decision, payload.result)) {
                decision.branchUid = identity.branch_uid;
                decision.characterAvatar = runtimeContext.characterAvatar;
            }
        } catch (error) {
            onError(error);
        }
    };
}
