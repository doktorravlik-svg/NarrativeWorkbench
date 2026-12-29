#!/usr/bin/env node
import path from 'node:path';
import { recoverWorldInfoPolicyLock } from '../sillytavern-server-plugin/world-info-policy-registry.mjs';

const [registryPath, devText, inoText, nonce] = process.argv.slice(2);
if (!registryPath || !/^\d+$/.test(devText || '') || !/^\d+$/.test(inoText || '') ||
    !nonce || !path.isAbsolute(registryPath)) {
    console.error('Usage: node tools/recover_world_info_policy_lock.mjs <absolute-registry-path> <device> <inode> <owner-nonce>');
    process.exitCode = 2;
} else {
    try {
        const result = await recoverWorldInfoPolicyLock(registryPath, {
            dev: devText,
            ino: inoText,
            nonce,
        });
        console.log(JSON.stringify(result, null, 2));
    } catch (error) {
        console.error('World Info policy lock recovery refused:', error.message);
        process.exitCode = 1;
    }
}
