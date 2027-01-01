import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs/promises';
import os from 'node:os';
import path from 'node:path';
import { readAuthoritativeWorldInfoSnapshot } from '../sillytavern-server-plugin/world-info-host.mjs';

async function fixture() {
    const root = await fs.mkdtemp(path.join(os.tmpdir(), 'nf-worldinfo-'));
    return { root, close: () => fs.rm(root, { recursive: true, force: true }) };
}

test('snapshot binds host file revision and exact entry identity/content hashes', async () => {
    const fx = await fixture();
    try {
        const book = { entries: {
            '17': { uid: 17, content: 'Alice knows the eastern gate.' },
            '18': { uid: 18, content: 'Bob keeps a secret.' },
        } };
        await fs.writeFile(path.join(fx.root, 'Campaign.json'), JSON.stringify(book));
        const first = await readAuthoritativeWorldInfoSnapshot(fx.root, 'Campaign');
        assert.match(first.host_revision, /^[a-f0-9]{64}$/);
        assert.equal(first.entry_count, 2);
        assert.deepEqual(first.entries.map(x => x.uid), [17, 18]);
        assert.match(first.entries[0].source_hash, /^[a-f0-9]{64}$/);
        assert.notEqual(first.entries[0].source_hash, first.entries[1].source_hash);

        book.entries['17'].content = 'Alice no longer knows the gate.';
        await fs.writeFile(path.join(fx.root, 'Campaign.json'), JSON.stringify(book));
        const second = await readAuthoritativeWorldInfoSnapshot(fx.root, 'Campaign');
        assert.notEqual(second.host_revision, first.host_revision);
        assert.notEqual(second.entries[0].source_hash, first.entries[0].source_hash);
        assert.equal(second.entries[1].source_hash, first.entries[1].source_hash);
    } finally {
        await fx.close();
    }
});

test('entry digest matches the Adapter canonical full-entry policy digest', async () => {
    const fx = await fixture();
    try {
        const entry = {
            uid: 17,
            content: 'Alice knows the eastern gate.',
            key: ['eastern gate'],
            selective: true,
            order: 4,
            probability: 100,
        };
        await fs.writeFile(path.join(fx.root, 'Digest.json'),
            JSON.stringify({ entries: { '17': entry } }));
        const snapshot = await readAuthoritativeWorldInfoSnapshot(fx.root, 'Digest');
        assert.equal(snapshot.entries[0].source_hash,
            '1d9f2406d14dc5c302e51afa02447c2a7bc0cb7233ba0ac4bf2d6444165e5a64');
    } finally {
        await fx.close();
    }
});

test('snapshot rejects traversal, invalid names, missing files and malformed books', async () => {
    const fx = await fixture();
    try {
        for (const name of ['../secrets', 'nested/book', '..', '.hidden', 'bad\\name', '']) {
            await assert.rejects(readAuthoritativeWorldInfoSnapshot(fx.root, name), /Invalid World Info name/);
        }
        await assert.rejects(readAuthoritativeWorldInfoSnapshot(fx.root, 'Missing'));
        await fs.writeFile(path.join(fx.root, 'Broken.json'), JSON.stringify({ entries: [] }));
        await assert.rejects(readAuthoritativeWorldInfoSnapshot(fx.root, 'Broken'), /invalid entries map/);
        await fs.writeFile(path.join(fx.root, 'Broken.json'), '{');
        await assert.rejects(readAuthoritativeWorldInfoSnapshot(fx.root, 'Broken'), /not valid JSON/);
        await fs.writeFile(path.join(fx.root, 'Broken.json'), JSON.stringify({
            entries: { '1': { uid: 1, content: 'valid' }, '2': { uid: 2, content: null } },
        }));
        await assert.rejects(readAuthoritativeWorldInfoSnapshot(fx.root, 'Broken'), /entry 2 is malformed/);
        await fs.writeFile(path.join(fx.root, 'Broken.json'), JSON.stringify({
            entries: { '1': { uid: 1, content: 'first' }, '2': { uid: 1, content: 'duplicate' } },
        }));
        await assert.rejects(readAuthoritativeWorldInfoSnapshot(fx.root, 'Broken'), /duplicate entry UID/);
    } finally {
        await fx.close();
    }
});

test('snapshot rejects symlinks escaping the user worlds directory', async () => {
    const fx = await fixture();
    const outside = path.join(os.tmpdir(), 'nf-worldinfo-outside-' + process.pid + '.json');
    try {
        await fs.writeFile(outside, JSON.stringify({ entries: {} }));
        await fs.symlink(outside, path.join(fx.root, 'Escape.json'));
        await assert.rejects(
            readAuthoritativeWorldInfoSnapshot(fx.root, 'Escape'),
            /escapes the authenticated worlds directory/,
        );
    } finally {
        await fx.close();
        await fs.rm(outside, { force: true });
    }
});

test('batch snapshot preserves requested order and fails atomically', async () => {
    const { readAuthoritativeWorldInfoSnapshots } = await import('../sillytavern-server-plugin/world-info-host.mjs');
    const fx = await fixture();
    try {
        for (const name of ['A', 'B']) {
            await fs.writeFile(path.join(fx.root, name + '.json'),
                JSON.stringify({ entries: { '1': { uid: 1, content: name } } }));
        }
        const result = await readAuthoritativeWorldInfoSnapshots(fx.root, ['B', 'A']);
        assert.deepEqual(result.map(x => x.name), ['B', 'A']);
        assert.notEqual(result[0].entries[0].source_hash, result[1].entries[0].source_hash);
        await assert.rejects(readAuthoritativeWorldInfoSnapshots(fx.root, ['A', 'Missing']));
        await assert.rejects(readAuthoritativeWorldInfoSnapshots(fx.root, ['A', 'A']), /Invalid/);
        await assert.rejects(readAuthoritativeWorldInfoSnapshots(fx.root, Array(65).fill('A')), /Invalid/);
        assert.deepEqual(await readAuthoritativeWorldInfoSnapshots(fx.root, []), []);
    } finally {
        await fx.close();
    }
});
