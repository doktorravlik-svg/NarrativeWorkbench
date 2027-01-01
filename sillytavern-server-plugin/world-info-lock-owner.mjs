import os from 'node:os';
import { randomUUID } from 'node:crypto';

const nonblank = value => typeof value === 'string' && value.trim() === value && value.length > 0;

export function createWorldInfoLockOwnerRecord({
    pid = process.pid,
    host = os.hostname(),
    nonce = randomUUID().replaceAll('-', ''),
    createdAt = new Date().toISOString(),
} = {}) {
    if (!Number.isSafeInteger(pid) || pid < 1 || !nonblank(host) ||
        !/^[a-f0-9]{32}$/.test(nonce) || !Number.isFinite(Date.parse(createdAt))) {
        throw new TypeError('Invalid World Info lock owner identity');
    }
    return { version: 1, pid, host, nonce, created_at: createdAt };
}

export async function writeWorldInfoLockOwner(handle, record = createWorldInfoLockOwnerRecord()) {
    if (!handle || typeof handle.writeFile !== 'function' || typeof handle.sync !== 'function') {
        throw new TypeError('World Info lock handle cannot persist owner identity');
    }
    await handle.writeFile(JSON.stringify(record), 'utf8');
    await handle.sync();
    return record;
}

export function parseWorldInfoLockOwner(value) {
    try {
        const record = JSON.parse(Buffer.isBuffer(value) ? value.toString('utf8') : String(value));
        if (!record || record.version !== 1 || !Number.isSafeInteger(record.pid) || record.pid < 1 ||
            !nonblank(record.host) || !/^[a-f0-9]{32}$/.test(record.nonce || '') ||
            typeof record.created_at !== 'string' || !Number.isFinite(Date.parse(record.created_at))) return null;
        return record;
    } catch {
        return null;
    }
}

/** Conservative liveness check: permission/unknown errors are never interpreted as dead. */
export function inspectProcessLiveness(pid) {
    if (!Number.isSafeInteger(pid) || pid < 1) return 'unknown';
    try {
        process.kill(pid, 0);
        return 'alive';
    } catch (error) {
        if (error?.code === 'ESRCH') return 'dead';
        if (error?.code === 'EPERM') return 'alive';
        return 'unknown';
    }
}
