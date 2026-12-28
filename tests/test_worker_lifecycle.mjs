import test from 'node:test';
import assert from 'node:assert/strict';
import { EventEmitter } from 'node:events';
import { attachWorkerLifecycle } from '../sillytavern-server-plugin/worker-lifecycle.mjs';

test('late error and exit from retired worker cannot mutate replacement lifecycle', () => {
    const retired = new EventEmitter();
    const replacement = new EventEmitter();
    let current = retired;
    let errors = 0;
    let exits = 0;
    let retiredReaderClosed = 0;
    attachWorkerLifecycle({
        child: retired,
        isCurrent: () => current === retired,
        onError: () => errors++,
        onExit: () => exits++,
        closeReader: () => retiredReaderClosed++,
    });
    current = replacement;
    retired.emit('error', new Error('late retired worker error'));
    retired.emit('exit', 1, null);
    assert.equal(errors, 0);
    assert.equal(exits, 0);
    assert.equal(retiredReaderClosed, 1);
});

test('current worker error and exit are delivered to lifecycle owner', () => {
    const child = new EventEmitter();
    let errors = 0;
    let exitArgs = null;
    attachWorkerLifecycle({
        child,
        isCurrent: () => true,
        onError: error => { errors++; assert.match(error.message, /pipe/); },
        onExit: (code, signal) => { exitArgs = [code, signal]; },
    });
    child.emit('error', new Error('pipe failure'));
    child.emit('exit', 17, null);
    assert.equal(errors, 1);
    assert.deepEqual(exitArgs, [17, null]);
});

test('lifecycle helper rejects invalid child input', () => {
    assert.throws(() => attachWorkerLifecycle({ child: {}, isCurrent: () => true }), /child process/);
});
