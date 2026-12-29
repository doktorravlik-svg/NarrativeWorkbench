import { isDeepStrictEqual } from 'node:util';

/** Server-only preparation. loadPolicies must read a server-owned registry, never HTTP input.
 * This is not a native ST hook or a provider dispatch lock.
 */
export async function prepareWorldInfoForHost({ generationId, branchUid, characterAvatar, books,
    readSnapshots, loadPolicies, workerCall }) {
    const deny = reason => ({ generation_id: generationId, allowed: false, reason, books: [] });
    const nonblank = x => typeof x === 'string' && x.trim().length > 0;
    if (![generationId, branchUid, characterAvatar].every(nonblank) ||
        !Array.isArray(books) || books.length > 64 ||
        ![readSnapshots, loadPolicies, workerCall].every(x => typeof x === 'function')) return deny('invalid_input');
    try {
        const candidate = structuredClone(books);
        const names = candidate.map(b => b?.name);
        if (!names.every(nonblank) || new Set(names).size !== names.length ||
            candidate.some(b => !Array.isArray(b.entries))) return deny('invalid_books');
        const firstSnapshots = await readSnapshots(names);
        const firstPolicies = await loadPolicies(branchUid);
        if (!Array.isArray(firstPolicies?.policies) || !/^[a-f0-9]{64}$/.test(firstPolicies.revision)) return deny('policy_unavailable');
        const bind = policies => candidate.map(book => ({
            name: book.name,
            entries: book.entries.map(entry => {
                const matches = policies.filter(p => p?.book === book.name &&
                    typeof p.source_uid === typeof entry?.uid && p.source_uid === entry?.uid);
                // Ignore any caller-supplied policy and revision.
                const { source_policy, host_revision, ...clean } = entry;
                if (matches.length !== 1) return clean;
                const { book: ignored, ...policy } = matches[0];
                const revision = Number(policy.host_revision);
                if (!Number.isSafeInteger(revision) || revision < 1 ||
                    String(revision) !== policy.host_revision) return clean;
                return { ...clean, host_revision: revision, source_policy: policy };
            }),
        }));
        const firstBooks = bind(firstPolicies.policies);
        const args = { generation_id: generationId, branch_uid: branchUid,
            character_avatar: characterAvatar, books: firstBooks, host_snapshots: firstSnapshots };
        const first = await workerCall('authorize_host_world_info_internal', args);
        if (first?.allowed !== true || first.generation_id !== generationId || !Array.isArray(first.books)) return deny('authorization_denied');
        const secondSnapshots = await readSnapshots(names);
        const secondPolicies = await loadPolicies(branchUid);
        if (!isDeepStrictEqual(firstSnapshots, secondSnapshots)) return deny('host_snapshot_changed');
        if (!isDeepStrictEqual(firstPolicies, secondPolicies)) return deny('policy_changed');
        const second = await workerCall('authorize_host_world_info_internal', {
            ...args, books: bind(secondPolicies.policies), host_snapshots: secondSnapshots,
        });
        if (second?.allowed !== true || second.generation_id !== generationId || !Array.isArray(second.books) || !isDeepStrictEqual(first, second)) return deny('authorization_changed');
        const mapping = second._mapping;
        if (!mapping || mapping.branch_uid !== branchUid || mapping.character_avatar !== characterAvatar ||
            !nonblank(mapping.pov_uid) || !Number.isSafeInteger(mapping.revision) || mapping.revision < 1) {
            return deny('mapping_revision_unavailable');
        }
        return {
            generation_id: generationId, allowed: true, reason: null,
            pov_uid: mapping.pov_uid, mapping_revision: mapping.revision,
            policy_revision: secondPolicies.revision, books: second.books,
        };
    } catch {
        return deny('trusted_bridge_unavailable');
    }
}
