import { validateDispatchState, sameDispatchState } from './world-info-dispatch-state.mjs';
/** Cooperative fence must be shared with every policy writer. Native ST is not intercepted. */
export async function dispatchAuthorizedWorldInfo({prepare,generation,buildRequest,provider,withPolicyFence,readDispatchState}) {
    if (![prepare,buildRequest,provider,withPolicyFence,readDispatchState].every(x=>typeof x==='function')) {
        throw new TypeError('Trusted dispatch dependencies required');
    }
    if (typeof generation?.generationId !== 'string' || !generation.generationId.trim() ||
        typeof generation.branchUid !== 'string' || !generation.branchUid.trim() ||
        typeof generation.characterAvatar !== 'string' || !generation.characterAvatar.trim() ||
        !Array.isArray(generation.books) || generation.books.length > 64 ||
        generation.books.some(b=>typeof b?.name !== 'string' || !b.name.trim()) ||
        new Set(generation.books.map(b=>b.name)).size !== generation.books.length) {
        return {dispatched:false,reason:'invalid_generation_input'};
    }
    let providerStarted=false;
    try {
        return await withPolicyFence(async()=>{
            let baseline;
            try { baseline=await readDispatchState(generation); }
            catch { return {dispatched:false,reason:'dispatch_state_unavailable'}; }
            if (!validateDispatchState(baseline,generation)) return {dispatched:false,reason:'dispatch_state_unavailable'};
            let result;
            try { result=await prepare(generation); }
            catch { return {dispatched:false,reason:'preparation_failed'}; }
            if (result?.allowed!==true || result.generation_id!==generation.generationId || !Array.isArray(result.books)) {
                return {dispatched:false,reason:'authorization_denied'};
            }
            let request;
            try { request=await buildRequest({generationId:result.generation_id,books:structuredClone(result.books)}); }
            catch { return {dispatched:false,reason:'request_build_failed'}; }
            if (!request || typeof request!=='object' || Array.isArray(request)) {
                return {dispatched:false,reason:'invalid_provider_request'};
            }
            let finalState;
            try { finalState=await readDispatchState(generation); }
            catch { return {dispatched:false,reason:'dispatch_state_unavailable'}; }
            if (!validateDispatchState(finalState,generation) || !sameDispatchState(baseline,finalState)) {
                return {dispatched:false,reason:'dispatch_state_changed'};
            }
            // No awaited work between final validation and provider invocation.
            providerStarted=true;
            return {dispatched:true,result:await provider(request)};
        });
    } catch(error) {
        // Once invoked, delivery may have occurred; never misreport a definite denial.
        if (providerStarted) throw error;
        return {dispatched:false,reason:'policy_fence_unavailable'};
    }
}
