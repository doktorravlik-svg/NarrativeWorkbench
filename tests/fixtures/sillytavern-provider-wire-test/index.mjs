import fs from 'node:fs/promises';
import path from 'node:path';
import crypto from 'node:crypto';
import { createWorldInfoAuthorizationHandler } from '../novelforge/world-info-authorization-route.mjs';
import { createWorldInfoProviderRequestGuard } from '../novelforge/world-info-provider-guard.mjs';

export const info = {
    id: 'novelforge-provider-wire-test',
    name: 'NovelForge Provider Wire Test Fixture',
    description: 'Ephemeral CI-only fixture for testing the patched provider dispatch boundary.',
};

export async function init(router) {
    const registryPath = process.env.NOVELFORGE_WORLD_INFO_POLICY_REGISTRY_PATH;
    const workerCall = async (operation, args) => {
        if (operation !== 'authorize_host_world_info_internal') {
            throw new Error('Unexpected test fixture worker operation');
        }
        return {
            generation_id: args.generation_id,
            allowed: true,
            reason: null,
            pov_uid: 'provider-wire-test-pov',
            _mapping: {
                branch_uid: args.branch_uid,
                character_avatar: args.character_avatar,
                pov_uid: 'provider-wire-test-pov',
                revision: 1,
            },
            books: args.books.map(book => ({
                name: book.name,
                host_revision: args.host_snapshots.find(snapshot => snapshot.name === book.name)?.host_revision,
                entries: book.entries.filter(entry => entry.uid === 1),
            })),
        };
    };
    const guard = createWorldInfoProviderRequestGuard({ registryPath, workerCall });
    const authorize = createWorldInfoAuthorizationHandler({
        registryPath,
        workerCall,
        onAuthorized: receipt => guard.rememberAuthorization(receipt),
    });

    // The test fixture replaces the production guard only after ST has loaded
    // every plugin. It runs in an isolated CI data root and uses synthetic
    // authorization decisions; it is not shipped into a user's ST installation.
    // CI-only helper: write an arbitrary host lorebook atomically into the
    // authenticated user's worlds directory without touching the provider guard.
    router.post('/worlds-book', async (request, response) => {
        try {
            const worlds = request.user?.directories?.worlds;
            const name = request.body?.name;
            const entries = request.body?.entries;
            if (typeof worlds !== 'string' || !worlds || typeof name !== 'string' ||
                !/^[A-Za-z0-9_-]+$/.test(name) || !Array.isArray(entries)) {
                return response.status(400).json({ ok: false, error: 'Invalid worlds-book request' });
            }
            const map = {};
            for (const entry of entries) {
                if (!entry || (typeof entry.uid !== 'number' && typeof entry.uid !== 'string') ||
                    typeof entry.content !== 'string') {
                    return response.status(400).json({ ok: false, error: 'Invalid entry' });
                }
                map[String(entry.uid)] = { uid: entry.uid, content: entry.content };
            }
            await fs.mkdir(worlds, { recursive: true });
            const target = path.join(worlds, name + '.json');
            const serialized = JSON.stringify({ entries: map });
            const temporary = target + '.' + process.pid + '.' + crypto.randomUUID() + '.tmp';
            try {
                await fs.writeFile(temporary, serialized, { encoding: 'utf8', flag: 'wx' });
                await fs.rename(temporary, target);
            } finally {
                await fs.rm(temporary, { force: true });
            }
            response.json({ ok: true });
        } catch (error) {
            response.status(500).json({ ok: false, error: error.message });
        }
    });

    router.post('/arm', async (request, response) => {
        try {
            const worlds = request.user?.directories?.worlds;
            const books = request.body?.books;
            if (typeof worlds !== 'string' || !Array.isArray(books) || books.length !== 1 ||
                books[0]?.name !== 'NovelForgeProviderWire') {
                return response.status(400).json({ ok: false, error: 'Invalid wire fixture request' });
            }
            const entries = {};
            for (const entry of books[0].entries || []) {
                entries[String(entry.uid)] = { uid: entry.uid, content: entry.content };
            }
            await fs.mkdir(worlds, { recursive: true });
            const target = path.join(worlds, 'NovelForgeProviderWire.json');
            const serialized = JSON.stringify({ entries });
            let existing;
            try { existing = await fs.readFile(target, 'utf8'); }
            catch (error) { if (error.code !== 'ENOENT') throw error; }
            if (existing !== serialized) {
                // Never expose a partially written lorebook to the authoritative
                // snapshot reader. Use a unique sibling and atomic rename.
                const temporary = target + '.' + process.pid + '.' + crypto.randomUUID() + '.tmp';
                try {
                    await fs.writeFile(temporary, serialized, { encoding: 'utf8', flag: 'wx' });
                    await fs.rename(temporary, target);
                } finally {
                    await fs.rm(temporary, { force: true });
                }
            }
            globalThis.__NOVELFORGE_WORLD_INFO_PROVIDER_GUARD__ =
                (providerRequest, providerResponse) => guard.acquire(providerRequest, providerResponse);
            await authorize(request, response);
        } catch (error) {
            response.status(500).json({ ok: false, error: error.message });
        }
    });
}
