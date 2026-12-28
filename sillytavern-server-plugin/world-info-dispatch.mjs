/** Controlled provider boundary for the adapter-owned generation path only.
 * buildRequest receives sanitized books, not original World Info. Provider must be called
 * with exactly the object built here. This does not intercept native ST generation.
 */
export async function dispatchAuthorizedWorldInfo({ prepare, generation, buildRequest, provider }) {
    if (![prepare,buildRequest,provider].every(x => typeof x === 'function')) {
        throw new TypeError('Trusted dispatch dependencies required');
    }
    const result = await prepare(generation);
    if (!result?.allowed || result.generation_id !== generation?.generationId) {
        return { dispatched:false, reason:result?.reason || 'authorization_denied' };
    }
    // Never pass generation.books or the original generation object to request construction.
    const books = structuredClone(result.books);
    const request = await buildRequest({generationId:result.generation_id, books});
    if (!request || typeof request !== 'object' || Array.isArray(request)) {
        return { dispatched:false, reason:'invalid_provider_request' };
    }
    return { dispatched:true, result:await provider(request) };
}
