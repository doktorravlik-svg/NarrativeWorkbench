/** Cooperative fence must be shared with every policy writer. Native ST is not intercepted. */
export async function dispatchAuthorizedWorldInfo({prepare,generation,buildRequest,provider,withPolicyFence}) {
    if (![prepare,buildRequest,provider,withPolicyFence].every(x=>typeof x==='function')) {
        throw new TypeError('Trusted dispatch dependencies required');
    }
    if (typeof generation?.generationId !== 'string' || !generation.generationId.trim()) {
        return {dispatched:false,reason:'invalid_generation_id'};
    }
    let providerStarted=false;
    try {
        return await withPolicyFence(async()=>{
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
            providerStarted=true;
            return {dispatched:true,result:await provider(request)};
        });
    } catch(error) {
        // Once invoked, delivery may have occurred; never misreport a definite denial.
        if (providerStarted) throw error;
        return {dispatched:false,reason:'policy_fence_unavailable'};
    }
}
