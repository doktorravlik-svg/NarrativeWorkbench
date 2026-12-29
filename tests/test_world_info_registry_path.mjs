import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { spawnSync } from 'node:child_process';
import { fileURLToPath } from 'node:url';
import { canonicalWorldInfoRegistryPath } from '../sillytavern-server-plugin/index.mjs';

const repoRoot = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');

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

test('Node plugin and Python Adapter resolve the same canonical path across processes', t => {
    const root = fs.mkdtempSync(path.join(os.tmpdir(), 'nf-registry-cross-'));
    t.after(() => fs.rmSync(root, { recursive: true, force: true }));
    const target = path.join(root, 'target');
    const alias = path.join(root, 'alias');
    fs.mkdirSync(target);
    fs.symlinkSync(target, alias, process.platform === 'win32' ? 'junction' : 'dir');
    const future = path.join(alias, 'nested', 'registry.json');
    const python = process.env.NOVELFORGE_PYTHON || 'python';
    const script = 'import sys; from novelforge_adapter.world_info_policy_lock import '
        + 'canonical_world_info_registry_path as canonical; print(canonical(sys.argv[1]))';
    const result = spawnSync(python, ['-c', script, future], {
        cwd: repoRoot, env: { ...process.env, PYTHONPATH: repoRoot }, encoding: 'utf8',
    });
    assert.equal(result.status, 0, result.stderr || result.error?.message);
    assert.equal(canonicalWorldInfoRegistryPath(future), result.stdout.trim());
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
