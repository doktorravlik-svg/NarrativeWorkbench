import { isDeepStrictEqual } from 'node:util';
const nonblank = x => typeof x === 'string' && x.trim() === x && x.length > 0;
const hash = x => typeof x === 'string' && /^[a-f0-9]{64}$/.test(x);

/** Server-owned revision vector. Never derive it from browser-provided revisions. */
export function validateDispatchState(state, generation) {
    if (!state || typeof state !== 'object' || Array.isArray(state) ||
        !state.mapping || state.mapping.branch_uid !== generation.branchUid ||
        state.mapping.character_avatar !== generation.characterAvatar ||
        !nonblank(state.mapping.pov_uid) || !Number.isSafeInteger(state.mapping.revision) ||
        state.mapping.revision < 1 || !Array.isArray(state.snapshots) ||
        state.snapshots.length !== generation.books.length) return false;
    const names = generation.books.map(b=>b?.name);
    return names.every(nonblank) && new Set(names).size === names.length &&
        state.snapshots.every((s,i)=>s?.name === names[i] && hash(s.host_revision));
}
export function sameDispatchState(a,b) { return isDeepStrictEqual(a,b); }

/** Dependency-injected server-only reader; mapping and host snapshots are never client authoritative. */
export function createDispatchStateReader({readMapping,readSnapshots}) {
    if (![readMapping,readSnapshots].every(x=>typeof x==='function')) throw new TypeError('Trusted state readers required');
    return async generation => {
        const mapping=await readMapping(generation.branchUid,generation.characterAvatar);
        const snapshots=await readSnapshots(generation.books.map(b=>b.name));
        const state={mapping,snapshots};
        if (!validateDispatchState(state,generation)) throw new Error('Dispatch state unavailable');
        return state;
    };
}
