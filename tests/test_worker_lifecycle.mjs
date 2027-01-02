import test from 'node:test';
import assert from 'node:assert/strict';
import { EventEmitter } from 'node:events';
import { attachWorkerLifecycle } from '../sillytavern-server-plugin/worker-lifecycle.mjs';

test('late error, exit and close from retired worker cannot mutate replacement lifecycle', () => {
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
    retired.emit('close', 1, null);
    assert.equal(errors, 0);
    assert.equal(exits, 0);
    assert.equal(retiredReaderClosed, 1);
});

test('current worker error and exit are delivered once even when close follows', () => {
    const child = new EventEmitter();
    let errors = 0;
    let exitArgs = null;
    let exits = 0;
    attachWorkerLifecycle({
        child,
        isCurrent: () => true,
        onError: error => { errors++; assert.match(error.message, /pipe/); },
        onExit: (code, signal) => { exits++; exitArgs = [code, signal]; },
    });
    child.emit('error', new Error('pipe failure'));
    child.emit('exit', 17, null);
    child.emit('close', 17, null);
    assert.equal(errors, 1);
    assert.equal(exits, 1);
    assert.deepEqual(exitArgs, [17, null]);
});

test('close finalizes a current child when spawn failure has no exit event', () => {
    const child = new EventEmitter();
    let errors = 0;
    let exits = 0;
    let exitArgs = null;
    attachWorkerLifecycle({
        child,
        isCurrent: () => true,
        onError: () => errors++,
        onExit: (code, signal) => { exits++; exitArgs = [code, signal]; },
    });
    child.emit('error', Object.assign(new Error('spawn failed'), { code: 'ENOENT' }));
    child.emit('close', -2, null);
    child.emit('close', -2, null);
    assert.equal(errors, 1);
    assert.equal(exits, 1);
    assert.deepEqual(exitArgs, [-2, null]);
});

test('lifecycle helper rejects invalid child input', () => {
    assert.throws(() => attachWorkerLifecycle({ child: {}, isCurrent: () => true }), /child process/);
});
