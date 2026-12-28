import fs from 'node:fs/promises';
import { createHash, randomUUID } from 'node:crypto';

const MAX_BYTES = 2 * 1024 * 1024;
const nonblank = x => typeof x === 'string' && x.trim() === x && x.length > 0;
const validUid = x => (nonblank(x) && x.length <= 512) || Number.isSafeInteger(x);
const digest = bytes => createHash('sha256').update(bytes).digest('hex');

function validateRegistry(bytes) {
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
    return doc;
}


async function readRegistry(registryPath) {
    const before = await fs.lstat(registryPath);
    if (!before.isFile() || before.size > MAX_BYTES) throw new Error('Registry unavailable');
    const handle = await fs.open(registryPath, 'r');
    try {
        const stat = await handle.stat();
        if (!stat.isFile() || stat.dev !== before.dev || stat.ino !== before.ino || stat.size > MAX_BYTES) throw new Error('Registry changed');
        const bytes = await handle.readFile();
        const after = await fs.lstat(registryPath);
        if (!after.isFile() || after.dev !== stat.dev || after.ino !== stat.ino || after.size !== stat.size || after.mtimeMs !== stat.mtimeMs || bytes.length !== stat.size) throw new Error('Registry changed');
        return {bytes, doc:validateRegistry(bytes), revision:digest(bytes)};
    } finally { await handle.close(); }
}
const identity = p => JSON.stringify([p.branch_uid,p.book,typeof p.source_uid,p.source_uid]);

/** Server-only cooperative CAS writer. All writers must use this lock protocol. */
export function createWorldInfoPolicyWriter(registryPath) {
    if (!nonblank(registryPath)) throw new TypeError('Policy registry path required');
    return async (expectedRevision, policies) => {
        if (!/^[a-f0-9]{64}$/.test(expectedRevision) || !Array.isArray(policies)) throw new TypeError('Invalid registry update');
        const lockPath = registryPath + '.lock';
        let lock, temp, stage;
        try {
            lock = await fs.open(lockPath, 'wx', 0o600);
            const current = await readRegistry(registryPath);
            if (current.revision !== expectedRevision) throw new Error('Registry revision conflict');
            const bytes = Buffer.from(JSON.stringify({version:1,policies}));
            if (bytes.length > MAX_BYTES) throw new Error('Registry too large');
            const next = validateRegistry(bytes);
            const old = new Map(current.doc.policies.map(p=>[identity(p),p]));
            for (const p of next.policies) {
                const previous = old.get(identity(p));
                if (previous) {
                    if (p.policy_revision < previous.policy_revision ||
                        (p.policy_revision === previous.policy_revision && JSON.stringify(p) !== JSON.stringify(previous))) throw new Error('Policy revision conflict');
                }
            }
            temp = registryPath + '.' + process.pid + '.' + randomUUID() + '.tmp';
            stage = await fs.open(temp, 'wx', 0o600);
            await stage.writeFile(bytes); await stage.sync(); await stage.close(); stage = undefined;
            const check = await readRegistry(registryPath);
            if (check.revision !== expectedRevision) throw new Error('Registry revision conflict');
            await fs.rename(temp, registryPath); temp = undefined;
            return {revision:digest(bytes)};
        } finally {
            if (stage) await stage.close();
            if (temp) await fs.rm(temp,{force:true});
            if (lock) { await lock.close(); await fs.unlink(lockPath); }
        }
    };
}

/** Read-only server-owned policy registry. Provision externally using atomic replacement.
 * No HTTP input or caller-supplied path may select the registry.
 */
export function createWorldInfoPolicyLoader(registryPath) {
    if (!nonblank(registryPath)) throw new TypeError('Policy registry path required');
    return async branchUid => {
        if (!nonblank(branchUid)) throw new TypeError('Invalid branch');
        const {bytes, doc} = await readRegistry(registryPath);
        const policies = doc.policies.filter(p => p.branch_uid === branchUid).map(p => ({
            book:p.book, source_uid:p.source_uid, source_hash:p.source_hash,
            host_revision:String(p.host_revision), policy_revision:p.policy_revision,
            visibility:p.visibility, epistemic_role:p.epistemic_role, known_by:[...p.known_by],
        }));
        // Bind complete file revision, including changes outside the selected branch.
        return { revision:digest(bytes), policies };
    };
}
