import fs from 'node:fs/promises';
import { createHash } from 'node:crypto';

const MAX_BYTES = 2 * 1024 * 1024;
const nonblank = x => typeof x === 'string' && x.trim() === x && x.length > 0;
const validUid = x => (nonblank(x) && x.length <= 512) || Number.isSafeInteger(x);
const digest = bytes => createHash('sha256').update(bytes).digest('hex');

/** Read-only server-owned policy registry. Provision externally using atomic replacement.
 * No HTTP input or caller-supplied path may select the registry.
 */
export function createWorldInfoPolicyLoader(registryPath) {
    if (!nonblank(registryPath)) throw new TypeError('Policy registry path required');
    return async branchUid => {
        if (!nonblank(branchUid)) throw new TypeError('Invalid branch');
        const before = await fs.lstat(registryPath);
        if (!before.isFile() || before.size > MAX_BYTES) throw new Error('Registry unavailable');
        const bytes = await fs.readFile(registryPath);
        const after = await fs.lstat(registryPath);
        if (!after.isFile() || before.dev !== after.dev || before.ino !== after.ino ||
            before.size !== after.size || before.mtimeMs !== after.mtimeMs ||
            bytes.length !== after.size) throw new Error('Registry changed');
        const doc = JSON.parse(bytes.toString('utf8'));
        if (!doc || doc.version !== 1 || !Array.isArray(doc.policies)) throw new Error('Invalid registry');
        const seen = new Set();
        for (const p of doc.policies) {
            if (!p || !nonblank(p.branch_uid) || !nonblank(p.book) || !validUid(p.source_uid) ||
                !Number.isSafeInteger(p.host_revision) || p.host_revision < 1 ||
                !Number.isSafeInteger(p.policy_revision) || p.policy_revision < 1 ||
                !/^[a-f0-9]{64}$/.test(p.source_hash) ||
                !['character','author_only'].includes(p.visibility) ||
                !['unspecified','world_fact','character_belief','rumor','author_knowledge'].includes(p.epistemic_role) ||
                !Array.isArray(p.known_by) || !p.known_by.every(nonblank) ||
                new Set(p.known_by).size !== p.known_by.length) throw new Error('Invalid policy');
            const key = JSON.stringify([p.branch_uid,p.book,typeof p.source_uid,p.source_uid]);
            if (seen.has(key)) throw new Error('Duplicate policy');
            seen.add(key);
        }
        const policies = doc.policies.filter(p => p.branch_uid === branchUid).map(p => ({
            book:p.book, source_uid:p.source_uid, source_hash:p.source_hash,
            host_revision:String(p.host_revision), policy_revision:p.policy_revision,
            visibility:p.visibility, epistemic_role:p.epistemic_role, known_by:[...p.known_by],
        }));
        // Bind complete file revision, including changes outside the selected branch.
        return { revision:digest(bytes), policies };
    };
}
