import crypto from 'node:crypto';
import fs from 'node:fs/promises';
import path from 'node:path';

const MAX_WORLD_INFO_BYTES = 4 * 1024 * 1024;

function digest(value) {
    return crypto.createHash('sha256').update(value).digest('hex');
}

function canonicalJson(value) {
    if (Array.isArray(value)) return '[' + value.map(canonicalJson).join(',') + ']';
    if (value && typeof value === 'object') {
        return '{' + Object.keys(value).sort().map(key =>
            JSON.stringify(key) + ':' + canonicalJson(value[key])).join(',') + '}';
    }
    return JSON.stringify(value);
}

function entryDigest(entry) {
    const uid = entry.uid;
    const resource = Object.fromEntries(
        Object.entries(entry).filter(([key]) => key !== 'source_policy' && key !== 'host_revision'));
    return digest(Buffer.from(canonicalJson({ uid, resource }), 'utf8'));
}

/**
 * Read one lorebook from SillyTavern's authenticated per-user worlds directory.
 * The returned host_revision is a digest of the exact file bytes, not a client
 * supplied ETag or a revision inferred from browser cache state.
 */
export async function readAuthoritativeWorldInfoSnapshot(worldsDirectory, worldName) {
    if (typeof worldsDirectory !== 'string' || !worldsDirectory.trim()) {
        throw new TypeError('World Info directory is unavailable for this user');
    }
    if (typeof worldName !== 'string' || !worldName.trim()
            || worldName.length > 180
            || !/^[A-Za-z0-9][A-Za-z0-9 _.-]*$/.test(worldName)
            || worldName.endsWith('.') || worldName.endsWith(' ')
            || worldName.includes('..')) {
        throw new TypeError('Invalid World Info name');
    }

    const root = await fs.realpath(worldsDirectory);
    const candidate = path.join(root, worldName + '.json');
    const resolved = await fs.realpath(candidate);
    if (path.dirname(resolved) !== root) {
        throw new Error('World Info path escapes the authenticated worlds directory');
    }

    const before = await fs.stat(resolved);
    if (!before.isFile() || before.size > MAX_WORLD_INFO_BYTES) {
        throw new Error('World Info file is not a regular file or exceeds the size limit');
    }
    const bytes = await fs.readFile(resolved);
    const after = await fs.stat(resolved);
    if (before.size !== after.size || before.mtimeMs !== after.mtimeMs
            || before.ino !== after.ino || bytes.length !== after.size) {
        throw new Error('World Info changed while its authoritative snapshot was read');
    }

    let book;
    try {
        book = JSON.parse(bytes.toString('utf8'));
    } catch {
        throw new Error('World Info file is not valid JSON');
    }
    if (!book || typeof book !== 'object' || Array.isArray(book)
            || !book.entries || typeof book.entries !== 'object' || Array.isArray(book.entries)) {
        throw new Error('World Info file has an invalid entries map');
    }

    const entries = [];
    const seenUids = new Set();
    for (const [key, value] of Object.entries(book.entries)) {
        if (!value || typeof value !== 'object' || Array.isArray(value)
                || typeof value.content !== 'string') {
            throw new Error(`World Info entry ${key} is malformed; refusing a partial snapshot`);
        }
        const uid = value.uid;
        if ((typeof uid !== 'string' && !Number.isSafeInteger(uid))
                || (typeof uid === 'string' && !uid.trim())) {
            throw new Error(`World Info entry ${key} has an invalid UID`);
        }
        const identity = JSON.stringify([typeof uid, uid]);
        if (seenUids.has(identity)) {
            throw new Error(`World Info contains duplicate entry UID ${String(uid)}`);
        }
        seenUids.add(identity);
        entries.push({ uid, source_hash: entryDigest(value) });
    }

    return {
        name: worldName,
        host_revision: digest(bytes),
        entry_count: entries.length,
        entries,
    };
}

/** Read an exact, duplicate-free set from one authenticated directory.
 * No partial results escape; callers must still re-read before dispatch.
 */
export async function readAuthoritativeWorldInfoSnapshots(worldsDirectory, names) {
    if (!Array.isArray(names) || names.length > 64
            || names.some(name => typeof name !== 'string' || !name.trim())
            || new Set(names).size !== names.length) {
        throw new TypeError('Invalid World Info snapshot name set');
    }
    const snapshots = [];
    for (const name of names) {
        snapshots.push(await readAuthoritativeWorldInfoSnapshot(worldsDirectory, name));
    }
    return snapshots;
}
