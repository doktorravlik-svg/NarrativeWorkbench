import os from 'node:os';
import path from 'node:path';
import { writeWorldInfoLockOwner, parseWorldInfoLockOwner, inspectProcessLiveness } from './world-info-lock-owner.mjs';
import fs from 'node:fs/promises';
import { createHash, randomUUID } from 'node:crypto';

const MAX_BYTES = 2 * 1024 * 1024;
const nonblank = x => typeof x === 'string' && x.trim() === x && x.length > 0;
const validUid = x => (nonblank(x) && x.length <= 512) || Number.isSafeInteger(x);
const digest = bytes => createHash('sha256').update(bytes).digest('hex');

const identity = p => JSON.stringify([p.branch_uid,p.book,typeof p.source_uid,p.source_uid]);
const policySemantics = p => JSON.stringify([p.host_revision,p.policy_revision,p.source_hash,p.visibility,p.epistemic_role,[...p.known_by].sort()]);
const tombstone = p => ({branch_uid:p.branch_uid,book:p.book,source_uid:p.source_uid,policy_revision:p.policy_revision});
function validateTombstones(doc, live) {
    if (doc.retired === undefined) return;
    if (!Array.isArray(doc.retired)) throw new Error('Invalid retired policies');
    const seen = new Set();
    for (const p of doc.retired) {
        if (!p || !nonblank(p.branch_uid) || !nonblank(p.book) || !validUid(p.source_uid) ||
            !Number.isSafeInteger(p.policy_revision) || p.policy_revision < 1) throw new Error('Invalid retired policy');
        const key = identity(p);
        if (seen.has(key) || live.has(key)) throw new Error('Conflicting retired policy');
        seen.add(key);
    }
}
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
        const key = identity(p);
        if (seen.has(key)) throw new Error('Duplicate policy');
        seen.add(key);
    }
    validateTombstones(doc, seen);
    return doc;
}


async function readRegistry(registryPath) {
    const before = await fs.lstat(registryPath);
    if (!before.isFile() || before.size > MAX_BYTES) throw new Error('Registry unavailable');
    const handle = await fs.open(registryPath, 'r');
    let result, primary;
    const cleanup = [];
    try {
        const stat = await handle.stat();
        if (!stat.isFile() || stat.dev !== before.dev || stat.ino !== before.ino || stat.size > MAX_BYTES) throw new Error('Registry changed');
        const bytes = await handle.readFile();
        const after = await fs.lstat(registryPath);
        if (!after.isFile() || after.dev !== stat.dev || after.ino !== stat.ino || after.size !== stat.size || after.mtimeMs !== stat.mtimeMs || bytes.length !== stat.size) throw new Error('Registry changed');
        result = {bytes, doc:validateRegistry(bytes), revision:digest(bytes)};
    } catch (error) { primary = error; }
    try { await handle.close(); } catch (error) { cleanup.push(error); }
    await preserveErrors(primary, cleanup);
    return result;
}
/** Server-only cooperative CAS writer. All writers must use this lock protocol. */
export function createWorldInfoPolicyWriter(registryPath, io = fs) {
    if (!nonblank(registryPath)) throw new TypeError('Policy registry path required');
    return async (expectedRevision, policies) => {
        if (!/^[a-f0-9]{64}$/.test(expectedRevision) || !Array.isArray(policies)) throw new TypeError('Invalid registry update');
        const lockPath = registryPath + '.lock';
        let lock, lockIdentity, temp, stage, primary, result;
        const cleanup = [];
        try {
            lock = await io.open(lockPath, 'wx', 0o600);
            const lockStat = await lock.stat();
            lockIdentity = { dev: lockStat.dev, ino: lockStat.ino };
            await writeWorldInfoLockOwner(lock);
            const current = await readRegistry(registryPath);
            if (current.revision !== expectedRevision) throw new Error('Registry revision conflict');
            // Validate caller policies before deriving history; never accept caller tombstones.
            const candidateBytes = Buffer.from(JSON.stringify({version:1,policies}));
            if (candidateBytes.length > MAX_BYTES) throw new Error('Registry too large');
            const candidate = validateRegistry(candidateBytes);
            const old = new Map(current.doc.policies.map(p=>[identity(p),p]));
            const retired = new Map((current.doc.retired ?? []).map(p=>[identity(p),p]));
            const nextKeys = new Set(candidate.policies.map(identity));
            for (const p of candidate.policies) {
                const key = identity(p), previous = old.get(key), prior = retired.get(key);
                if (previous && (p.policy_revision < previous.policy_revision ||
                    (p.policy_revision === previous.policy_revision && policySemantics(p) !== policySemantics(previous)))) {
                    throw new Error('Policy revision conflict');
                }
                if (prior && p.policy_revision <= prior.policy_revision) throw new Error('Retired policy revision conflict');
                if (prior) retired.delete(key);
            }
            for (const [key,p] of old) {
                if (!nextKeys.has(key)) retired.set(key,tombstone(p));
            }
            // Deterministic tombstone ordering; retain typed identities and branch isolation.
            const retiredList = [...retired.values()].sort((a,b)=>identity(a)<identity(b)?-1:identity(a)>identity(b)?1:0);
            const bytes = Buffer.from(JSON.stringify({version:1,policies:candidate.policies,retired:retiredList}));
            if (bytes.length > MAX_BYTES) throw new Error('Registry too large');
            validateRegistry(bytes);
            temp = registryPath + '.' + process.pid + '.' + randomUUID() + '.tmp';
            stage = await io.open(temp, 'wx', 0o600);
            await stage.writeFile(bytes); await stage.sync(); await stage.close(); stage = undefined;
            const check = await readRegistry(registryPath);
            if (check.revision !== expectedRevision) throw new Error('Registry revision conflict');
            await io.rename(temp, registryPath); temp = undefined;
            result = {revision:digest(bytes)};
        } catch (error) { primary = error; }
        if (stage) {
            try { await stage.close(); } catch (error) { cleanup.push(error); }
        }
        if (temp) {
            try { await io.rm(temp,{force:true}); } catch (error) { cleanup.push(error); }
        }
        if (lock) {
            try { await lock.close(); } catch (error) { cleanup.push(error); }
            if (!lockIdentity) {
                cleanup.push(new Error('World Info writer lock identity unavailable; refusing to unlink'));
            } else {
                try {
                    const current = await io.lstat(lockPath);
                    if (current.isFile() && current.dev === lockIdentity.dev && current.ino === lockIdentity.ino) {
                        await io.unlink(lockPath);
                    } else {
                        cleanup.push(new Error('World Info writer lock identity changed; refusing to unlink'));
                    }
                } catch (error) {
                    if (error.code !== 'ENOENT') cleanup.push(error);
                    else cleanup.push(new Error('World Info writer lock disappeared before cleanup'));
                }
            }
        }
        await preserveErrors(primary, cleanup);
        return result;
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

async function preserveErrors(primary, cleanup) {
    const describe = errors => errors.map(error =>
        error instanceof Error ? error.message : String(error)).join('; ');
    if (primary && cleanup.length) {
        throw new AggregateError([primary,...cleanup],
            `Operation failed: ${describe([primary])}; cleanup failed: ${describe(cleanup)}`,
            {cause:primary});
    }
    if (primary) throw primary;
    if (cleanup.length) throw new AggregateError(cleanup, `Cleanup failed: ${describe(cleanup)}`);
}

/** Cooperative dispatch fence sharing the writer's exclusive lock. No stale-lock takeover. */
export function createWorldInfoPolicyFence(registryPath, io = fs) {
    if (!nonblank(registryPath)) throw new TypeError('Policy registry path required');
    const lockPath = registryPath + '.lock';
    return async callback => {
        if (typeof callback !== 'function') throw new TypeError('Fence callback required');
        const lock = await io.open(lockPath, 'wx', 0o600);
        let lockIdentity;
        try {
            const stat = await lock.stat();
            lockIdentity = { dev: stat.dev, ino: stat.ino };
            await writeWorldInfoLockOwner(lock);
        } catch (error) {
            // Without a stable identity we cannot safely remove this lock path.
            try { await lock.close(); } catch (closeError) {
                if (typeof error.addSuppressed === 'function') error.addSuppressed(closeError);
                else if (typeof error.addNote === 'function') error.addNote(`Lock close also failed: ${closeError}`);
            }
            throw error;
        }
        let primary, result;
        const cleanup = [];
        try {
            await readRegistry(registryPath);
            result = await callback();
        } catch (error) { primary = error; }
        try { await lock.close(); } catch (error) { cleanup.push(error); }
        try {
            const current = await io.lstat(lockPath);
            if (current.isFile() && current.dev === lockIdentity.dev && current.ino === lockIdentity.ino) {
                await io.unlink(lockPath);
            } else {
                cleanup.push(new Error('World Info policy lock identity changed; refusing to unlink'));
            }
        } catch (error) {
            if (error.code !== 'ENOENT') cleanup.push(error);
        }
        await preserveErrors(primary, cleanup);
        return result;
    };
}

/**
 * Explicit operator recovery for a lock whose owner PID is definitively absent
 * on this same host. Requires the exact device/inode/nonce from inspection.
 * Never runs automatically from dispatch or plugin startup.
 */
function exactIdentityPart(value) {
    if (typeof value === 'number') {
        if (!Number.isSafeInteger(value) || value < 0) return null;
        return BigInt(value);
    }
    if (typeof value === 'string' && /^\d+$/.test(value)) return BigInt(value);
    return null;
}

export async function recoverWorldInfoPolicyLock(registryPath, expected, options = {}) {
    const host = options.host || os.hostname();
    const isProcessAlive = options.isProcessAlive || inspectProcessLiveness;
    const expectedDev = expected ? exactIdentityPart(expected.dev) : null;
    const expectedIno = expected ? exactIdentityPart(expected.ino) : null;
    if (!nonblank(registryPath) || !path.isAbsolute(registryPath) ||
        expectedDev === null || expectedIno === null ||
        !/^[a-f0-9]{32}$/.test(expected.nonce || '')) {
        throw new TypeError('Absolute registry path and exact lock identity are required');
    }
    const lockPath = registryPath + '.lock';
    const recoveryPath = lockPath + '.recovery';
    let recoveryHandle, recoveryIdentity, primary, result;
    const cleanup = [];
    try {
        recoveryHandle = await fs.open(recoveryPath, 'wx', 0o600);
        const recoveryStat = await recoveryHandle.stat({ bigint: true });
        recoveryIdentity = { dev: recoveryStat.dev, ino: recoveryStat.ino };
        await writeWorldInfoLockOwner(recoveryHandle);

        const before = await fs.lstat(lockPath, { bigint: true });
        if (!before.isFile() || before.dev !== expectedDev || before.ino !== expectedIno) {
            throw new Error('Policy lock identity does not match operator confirmation');
        }
        const handle = await fs.open(lockPath, 'r');
        let ownerBytes, opened;
        try {
            opened = await handle.stat({ bigint: true });
            if (!opened.isFile() || opened.dev !== before.dev || opened.ino !== before.ino) {
                throw new Error('Policy lock changed while opening for recovery');
            }
            ownerBytes = await handle.readFile();
        } finally {
            await handle.close();
        }
        const afterRead = await fs.lstat(lockPath, { bigint: true });
        if (afterRead.dev !== opened.dev || afterRead.ino !== opened.ino ||
            afterRead.size !== opened.size || afterRead.mtimeMs !== opened.mtimeMs) {
            throw new Error('Policy lock changed while reading owner identity');
        }
        const owner = parseWorldInfoLockOwner(ownerBytes);
        if (!owner || owner.nonce !== expected.nonce || owner.host !== host) {
            throw new Error('Policy lock owner identity is unknown or does not match this host');
        }
        if (isProcessAlive(owner.pid) !== 'dead') {
            throw new Error('Policy lock owner process is alive or its state is unknown');
        }
        const current = await fs.lstat(lockPath, { bigint: true });
        if (!current.isFile() || current.dev !== expectedDev || current.ino !== expectedIno ||
            current.size !== opened.size || current.mtimeMs !== opened.mtimeMs) {
            throw new Error('Policy lock changed before recovery unlink');
        }
        await fs.unlink(lockPath);
        result = {
            recovered: true,
            owner: { pid: owner.pid, host: owner.host, nonce: owner.nonce, created_at: owner.created_at },
            identity: { dev: current.dev.toString(), ino: current.ino.toString() },
        };
    } catch (error) {
        primary = error;
    }

    if (recoveryHandle) {
        try { await recoveryHandle.close(); } catch (error) { cleanup.push(error); }
        if (!recoveryIdentity) {
            cleanup.push(new Error('Recovery lock identity unavailable; refusing to unlink'));
        } else {
            try {
                const current = await fs.lstat(recoveryPath, { bigint: true });
                if (current.isFile() && current.dev === recoveryIdentity.dev && current.ino === recoveryIdentity.ino) {
                    await fs.unlink(recoveryPath);
                } else {
                    cleanup.push(new Error('Recovery lock identity changed; refusing to unlink'));
                }
            } catch (error) {
                if (error.code !== 'ENOENT') cleanup.push(error);
            }
        }
    }
    try {
        const auditLine = JSON.stringify({
            version: 1, timestamp: new Date().toISOString(), host,
            expected: { dev: expectedDev.toString(), ino: expectedIno.toString(), nonce: expected.nonce },
            outcome: result ? 'recovered' : 'refused',
            recovered: Boolean(result),
            owner: result?.owner ?? null,
            reason: primary ? primary.message : null,
        }) + '\n';
        await fs.appendFile(lockPath + '.recovery-audit.jsonl', auditLine,
            { encoding: 'utf8', flag: 'a' });
    } catch (error) {
        cleanup.push(error);
    }
    await preserveErrors(primary, cleanup);
    return result;
}

/** Read-only diagnostic for explicit operator recovery. Never authorizes deletion. */
export async function inspectWorldInfoPolicyLock(registryPath, options = {}) {
    const host = options.host || os.hostname();
    const isProcessAlive = options.isProcessAlive || inspectProcessLiveness;
    if (!nonblank(registryPath)) throw new TypeError('Policy registry path required');
    const lockPath = registryPath + '.lock';
    try {
        const before = await fs.lstat(lockPath, { bigint: true });
        if (!before.isFile()) return {state:'unsafe_type',recoverable:false};
        const handle = await fs.open(lockPath,'r');
        try {
            const opened = await handle.stat({ bigint: true });
            if (opened.dev !== before.dev || opened.ino !== before.ino)
                return {state:'changed',recoverable:false};
            const after = await fs.lstat(lockPath, { bigint: true });
            if (after.dev !== opened.dev || after.ino !== opened.ino ||
                after.size !== opened.size || after.mtimeMs !== opened.mtimeMs)
                return {state:'changed',recoverable:false};
            const owner = parseWorldInfoLockOwner(await handle.readFile());
            const sameHost = owner?.host === host;
            const processState = sameHost ? isProcessAlive(owner.pid) : 'unknown';
            return {
                state: processState === 'dead' ? 'stale_candidate' : 'held_or_stale_unknown',
                recoverable: Boolean(owner && sameHost && processState === 'dead'),
                owner: owner ? { pid: owner.pid, host: owner.host, nonce: owner.nonce, created_at: owner.created_at } : null,
                processState,
                identity: { dev: opened.dev.toString(), ino: opened.ino.toString() },
                size: Number(opened.size),
                modifiedAt: new Date(Number(opened.mtimeMs)).toISOString(),
            };
        } finally { await handle.close(); }
    } catch(error) {
        if (error.code === 'ENOENT') return {state:'absent',recoverable:false};
        throw error;
    }
}
