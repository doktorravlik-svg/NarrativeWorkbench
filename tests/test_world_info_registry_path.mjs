import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { canonicalWorldInfoRegistryPath } from '../sillytavern-server-plugin/index.mjs';

test('rejects missing, empty and relative registry paths', () => {
    for (const value of [undefined, null, '', 'registry.json']) {
        assert.throws(() => canonicalWorldInfoRegistryPath(value), /must be absolute/);
    }
});
test('canonicalizes existing and future registry files under the same ancestor', t => {
    const root = fs.mkdtempSync(path.join(os.tmpdir(), 'nf-registry-path-'));
    t.after(() => fs.rmSync(root, { recursive: true, force: true }));
    const canonicalRoot = fs.realpathSync.native(root);
    const future = path.join(root, 'nested', 'registry.json');
    assert.equal(canonicalWorldInfoRegistryPath(future), path.join(canonicalRoot, 'nested', 'registry.json'));
    fs.mkdirSync(path.dirname(future));
    fs.writeFileSync(future, '{}');
    assert.equal(canonicalWorldInfoRegistryPath(future), path.join(canonicalRoot, 'nested', 'registry.json'));
});
test('resolves a directory alias to the same lock namespace', t => {
    const root = fs.mkdtempSync(path.join(os.tmpdir(), 'nf-registry-alias-'));
    t.after(() => fs.rmSync(root, { recursive: true, force: true }));
    const target = path.join(root, 'target');
    const alias = path.join(root, 'alias');
    fs.mkdirSync(target);
    fs.symlinkSync(target, alias, process.platform === 'win32' ? 'junction' : 'dir');
    assert.equal(canonicalWorldInfoRegistryPath(path.join(alias, 'registry.json')),
        canonicalWorldInfoRegistryPath(path.join(target, 'registry.json')));
});
test('rejects an inaccessible or non-directory intermediate path', t => {
    const root = fs.mkdtempSync(path.join(os.tmpdir(), 'nf-registry-invalid-'));
    t.after(() => fs.rmSync(root, { recursive: true, force: true }));
    const file = path.join(root, 'file');
    fs.writeFileSync(file, 'x');
    assert.throws(() => canonicalWorldInfoRegistryPath(path.join(file, 'registry.json')));
});

test('fails closed on dangling aliases including an existing registry symlink', t => {
    const root = fs.mkdtempSync(path.join(os.tmpdir(), 'nf-registry-dangling-'));
    t.after(() => fs.rmSync(root, { recursive: true, force: true }));
    const alias = path.join(root, 'alias');
    fs.symlinkSync(path.join(root, 'missing'), alias, process.platform === 'win32' ? 'junction' : 'dir');
    assert.throws(() => canonicalWorldInfoRegistryPath(path.join(alias, 'registry.json')), /ENOENT/);
    if (process.platform !== 'win32') {
        const leaf = path.join(root, 'registry.json');
        fs.symlinkSync(path.join(root, 'missing.json'), leaf);
        assert.throws(() => canonicalWorldInfoRegistryPath(leaf), /ENOENT/);
    }
});
