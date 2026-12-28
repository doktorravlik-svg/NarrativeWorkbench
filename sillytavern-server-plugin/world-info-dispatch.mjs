/** Controlled provider boundary for the adapter-owned generation path only.
 * buildRequest receives sanitized books, not original World Info. Provider must be called
 * with exactly the object built here. This does not intercept native ST generation.
 */
export async function dispatchAuthorizedWorldInfo({ prepare, generation, buildRequest, provider }) {
    if (![prepare,buildRequest,provider].every(x => typeof x === 'function')) {
        throw new TypeError('Trusted dispatch dependencies required');
    }
    if (typeof generation?.generationId !== 'string' || !generation.generationId.trim()) {
        return { dispatched:false, reason:'invalid_generation_id' };
    }
    let result;
    try { result = await prepare(generation); }
    catch { return { dispatched:false, reason:'preparation_failed' }; }
    if (result?.allowed !== true || result.generation_id !== generation.generationId || !Array.isArray(result.books)) {
        return { dispatched:false, reason:result?.reason || 'authorization_denied' };
    }
    // Never pass generation.books or the original generation object to request construction.
    let request;
    try {
        const books = structuredClone(result.books);
        request = await buildRequest({generationId:result.generation_id, books});
    } catch { return { dispatched:false, reason:'request_build_failed' }; }
    if (!request || typeof request !== 'object' || Array.isArray(request)) {
        return { dispatched:false, reason:'invalid_provider_request' };
    }
    return { dispatched:true, result:await provider(request) };
}
