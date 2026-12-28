import { createWorldInfoPolicyLoader, createWorldInfoPolicyFence } from './world-info-policy-registry.mjs';
import { prepareWorldInfoForHost } from './world-info-bridge.mjs';
import { readAuthoritativeWorldInfoSnapshots } from './world-info-host.mjs';

/** Express-compatible handler factory kept separate for deterministic route tests. */
export function createWorldInfoAuthorizationHandler({ registryPath, workerCall, onAuthorized = null }) {
    if (typeof registryPath !== 'string' || !registryPath.trim() || typeof workerCall !== 'function') {
        throw new TypeError('World Info authorization dependencies required');
    }
    const loadPolicies = createWorldInfoPolicyLoader(registryPath);
    const withPolicyFence = createWorldInfoPolicyFence(registryPath);
    return async (request, response) => {
        const worldsDirectory = request.user?.directories?.worlds;
        if (typeof worldsDirectory !== 'string' || !worldsDirectory) {
            response.status(403).json({ ok: false, error: 'Authenticated SillyTavern user directory is unavailable' });
            return;
        }
        const body = request.body;
        if (!body || typeof body !== 'object' || Array.isArray(body) ||
            typeof body.generation_id !== 'string' || !body.generation_id.trim() || body.generation_id.length > 128 ||
            typeof body.branch_uid !== 'string' || !body.branch_uid.trim() || body.branch_uid.length > 200 ||
            typeof body.character_avatar !== 'string' || !body.character_avatar.trim() || body.character_avatar.length > 512 ||
            !Array.isArray(body.books) || body.books.length < 1 || body.books.length > 64 ||
            body.books.some(book => !book || typeof book !== 'object' ||
                typeof book.name !== 'string' || !Array.isArray(book.entries)) ||
            new Set(body.books.map(book => book.name)).size !== body.books.length ||
            body.books.reduce((total, book) => total + book.entries.length, 0) > 20000 ||
            Buffer.byteLength(JSON.stringify(body.books), 'utf8') > 8 * 1024 * 1024) {
            response.status(400).json({ ok: false, error: 'Invalid World Info authorization request' });
            return;
        }
        try {
            const result = await withPolicyFence(() => prepareWorldInfoForHost({
                generationId: body.generation_id,
                branchUid: body.branch_uid,
                characterAvatar: body.character_avatar,
                books: body.books,
                readSnapshots: names => readAuthoritativeWorldInfoSnapshots(worldsDirectory, names),
                loadPolicies,
                workerCall,
            }));
            if (result?.allowed === true && typeof onAuthorized === 'function') {\n                await onAuthorized({\n                    generationId: body.generation_id, branchUid: body.branch_uid,\n                    characterAvatar: body.character_avatar, books: body.books, result, worldsDirectory,\n                });\n            }\n            response.json({ ok: true, result });
        } catch {
            response.status(503).json({ ok: false, error: 'World Info authorization service unavailable' });
        }
    };
}
