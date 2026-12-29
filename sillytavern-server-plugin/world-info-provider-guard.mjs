import { isDeepStrictEqual } from 'node:util';
import { createWorldInfoPolicyLoader, createWorldInfoPolicyFence } from './world-info-policy-registry.mjs';
import { prepareWorldInfoForHost } from './world-info-bridge.mjs';
import { readAuthoritativeWorldInfoSnapshots } from './world-info-host.mjs';

const nonblank = value => typeof value === 'string' && value.trim() === value && value.length > 0;
const entryKey = (book, uid) => JSON.stringify([book, typeof uid, uid]);

function containsDeniedContent(value, denied, depth = 0, seen = new WeakSet()) {
    if (depth > 32) throw new Error('Provider request nesting limit exceeded');
    if (typeof value === 'string') return denied.some(content => value.includes(content));
    if (!value || typeof value !== 'object') return false;
    if (seen.has(value)) throw new Error('Cyclic provider request body');
    seen.add(value);
    for (const [key, child] of Object.entries(value)) {
        if (key === 'novelforge_world_info') continue;
        if (containsDeniedContent(child, denied, depth + 1, seen)) return true;
    }
    seen.delete(value);
    return false;
}

/**
 * One-shot bridge from the awaited pre-injection authorization to the final
 * provider endpoint. A receipt is process-local and cannot be supplied or
 * reconstructed by the browser. The policy fence is held until the response
 * finishes or closes, including streaming responses.
 */
export function createWorldInfoProviderRequestGuard({
    registryPath, workerCall, now = Date.now, maxReceipts = 512, receiptTtlMs = 120_000,
}) {
    if (!nonblank(registryPath) || typeof workerCall !== 'function' ||
        typeof now !== 'function' || !Number.isSafeInteger(maxReceipts) || maxReceipts < 1 ||
        !Number.isSafeInteger(receiptTtlMs) || receiptTtlMs < 1) {
        throw new TypeError('Invalid World Info provider guard dependencies');
    }
    const loadPolicies = createWorldInfoPolicyLoader(registryPath);
    const withPolicyFence = createWorldInfoPolicyFence(registryPath);
    const receipts = new Map();

    function prune() {
        const time = now();
        for (const [id, receipt] of receipts) {
            if (receipt.expiresAt <= time) receipts.delete(id);
        }
        while (receipts.size >= maxReceipts) {
            const oldest = receipts.keys().next().value;
            if (oldest === undefined) break;
            receipts.delete(oldest);
        }
    }

    function rememberAuthorization({ generationId, branchUid, characterAvatar, books, result, worldsDirectory }) {
        if (!nonblank(generationId) || generationId.length > 128 ||
            !nonblank(branchUid) || branchUid.length > 200 ||
            !nonblank(characterAvatar) || characterAvatar.length > 512 ||
            typeof worldsDirectory !== 'string' || !worldsDirectory ||
            !Array.isArray(books) || !books.length || !Array.isArray(result?.books) ||
            result.allowed !== true || result.generation_id !== generationId ||
            !nonblank(result.pov_uid) || !Number.isSafeInteger(result.mapping_revision) || result.mapping_revision < 1 ||
            !/^[a-f0-9]{64}$/.test(result.policy_revision || '')) {
            throw new TypeError('Invalid authorized World Info receipt');
        }
        const names = books.map(book => book?.name);
        if (names.some(name => !nonblank(name)) || new Set(names).size !== names.length) {
            throw new TypeError('Invalid receipt book set');
        }
        const allowed = new Set();
        const requestedNames = new Set(names);
        const returnedNames = new Set();
        for (const book of result.books) {
            if (!book || !nonblank(book.name) || !requestedNames.has(book.name) || returnedNames.has(book.name) ||
                !/^[a-f0-9]{64}$/.test(book.host_revision || '') || !Array.isArray(book.entries)) {
                throw new TypeError('Invalid authorized book result');
            }
            returnedNames.add(book.name);
            for (const entry of book.entries) {
                if (!entry || (typeof entry.uid !== 'string' && !Number.isSafeInteger(entry.uid))) {
                    throw new TypeError('Invalid authorized entry identity');
                }
                const key = entryKey(book.name, entry.uid);
                if (allowed.has(key)) throw new TypeError('Duplicate authorized entry identity');
                allowed.add(key);
            }
        }
        if (returnedNames.size !== requestedNames.size) throw new TypeError('Incomplete authorized book result');
        const deniedContent = [];
        for (const book of books) {
            if (!Array.isArray(book.entries)) throw new TypeError('Invalid receipt entries');
            for (const entry of book.entries) {
                if (!entry || (typeof entry.uid !== 'string' && !Number.isSafeInteger(entry.uid)) ||
                    typeof entry.content !== 'string') throw new TypeError('Invalid receipt entry');
                if (!allowed.has(entryKey(book.name, entry.uid)) && entry.content.length) {
                    deniedContent.push(entry.content);
                }
            }
        }
        prune();
        if (receipts.has(generationId)) throw new Error('Duplicate World Info generation receipt');
        const record = structuredClone({
            generationId, branchUid, characterAvatar, books, result, worldsDirectory, deniedContent,
        });
        receipts.set(generationId, { ...record, expiresAt: now() + receiptTtlMs });
        return { stored: true };
    }

    async function acquire(request, response) {
        const envelope = request?.body?.novelforge_world_info;
        if (envelope === undefined) return { required: false };
        if (!envelope || typeof envelope !== 'object' || Array.isArray(envelope) ||
            !nonblank(envelope.generation_id) || !nonblank(envelope.branch_uid) ||
            !nonblank(envelope.character_avatar)) throw new Error('Invalid World Info provider envelope');
        prune();
        const receipt = receipts.get(envelope.generation_id);
        if (!receipt || receipt.branchUid !== envelope.branch_uid ||
            receipt.characterAvatar !== envelope.character_avatar) {
            throw new Error('World Info authorization receipt unavailable');
        }
        if (!request.user?.directories?.worlds ||
            request.user.directories.worlds !== receipt.worldsDirectory) {
            throw new Error('World Info authenticated user context changed');
        }
        if (!response || typeof response.once !== 'function') {
            throw new TypeError('Provider response lifecycle is unavailable');
        }

        let readyResolve, readyReject, releaseResolve;
        let readySignalled = false;
        const ready = new Promise((resolve, reject) => { readyResolve = resolve; readyReject = reject; });
        const released = new Promise(resolve => { releaseResolve = resolve; });
        let releasedOnce = false;
        const release = () => {
            if (releasedOnce) return;
            releasedOnce = true;
            response.removeListener?.('finish', release);
            response.removeListener?.('close', release);
            request.removeListener?.('aborted', release);
            releaseResolve();
        };
        const hold = withPolicyFence(async () => {
            const current = await prepareWorldInfoForHost({
                generationId: receipt.generationId,
                branchUid: receipt.branchUid,
                characterAvatar: receipt.characterAvatar,
                books: receipt.books,
                readSnapshots: names => readAuthoritativeWorldInfoSnapshots(receipt.worldsDirectory, names),
                loadPolicies,
                workerCall,
            });
            if (current?.allowed !== true || current.generation_id !== receipt.generationId ||
                !isDeepStrictEqual(current, receipt.result)) {
                throw new Error('World Info authorization changed before provider dispatch');
            }
            if (containsDeniedContent(request.body, receipt.deniedContent)) {
                throw new Error('Denied World Info content detected in provider request');
            }
            request.novelforgeWorldInfoValidate = value => {
                if (containsDeniedContent(value, receipt.deniedContent)) {
                    throw new Error('Denied World Info content detected in final provider payload');
                }
            };
            readySignalled = true;
            readyResolve();
            await released;
        });
        hold.catch(error => {
            if (!readySignalled) readyReject(error);
            else console.error('[NovelForge] World Info provider fence cleanup failed:', error);
        });
        try {
            await ready;
        } catch (error) {
            release();
            await hold.catch(() => {});
            throw error;
        }

        if (request.aborted || response.destroyed || response.writableEnded) {
            release();
            await hold;
            throw new Error('Provider request disconnected before dispatch');
        }

        // Consume only after the final check has passed and the fence is held.
        receipts.delete(envelope.generation_id);
        response.once('finish', release);
        response.once('close', release);
        request.once?.('aborted', release);
        // This is an internal transport field; never forward it to any provider.
        delete request.body.novelforge_world_info;
        // The patched ST provider branches skip removeAllListeners('close')
        // for guarded requests so Node still emits request abort / response
        // close and the fence releases on client disconnect.
        request.novelforgeWorldInfoGuardActive = true;
        return { required: true, release };
    }

    return Object.freeze({ rememberAuthorization, acquire, pending: () => receipts.size });
}
