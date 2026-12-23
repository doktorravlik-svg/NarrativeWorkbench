import test from 'node:test';
import assert from 'node:assert/strict';
import { EventEmitter } from 'node:events';
import { PassThrough } from 'node:stream';
import { MemoryQueueRunner } from '../sillytavern-server-plugin/memory-runner.mjs';

function fakeSpawn(output, code = 0, delayMs = 0) {
    return () => {
        const child = new EventEmitter();
        child.stdin = new PassThrough();
        child.stdout = new PassThrough();
        child.stderr = new PassThrough();
        child.kill = () => {
            queueMicrotask(() => child.emit('close', 1, 'SIGTERM'));
            return true;
        };
        let timer = null;
        let closed = false;
        child.kill = () => {
            if (closed) return false;
            closed = true;
            clearTimeout(timer);
            queueMicrotask(() => child.emit('close', 1, 'SIGTERM'));
            return true;
        };
        child.stdin.on('finish', () => {
            timer = setTimeout(() => {
                if (closed) return;
                child.stdout.end(output);
                child.stderr.end();
                setImmediate(() => {
                    if (closed) return;
                    closed = true;
                    child.emit('close', code, null);
                });
            }, delayMs);
        });
        return child;
    };
}

const task = {
    task_uid: 'mtask-test', lease_token: 'lease-test',
    input_payload: { candidate_content: 'A silver key was found.', target_type: 'freeform' },
};

test('runner completes a provider result through the durable worker API', async () => {
    const calls = [];
    const runner = new MemoryQueueRunner({
        pythonCommand: 'python', workerCall: async (op, args) => {
            calls.push([op, args]);
            return op === 'heartbeat_memory_task' ? { renewed: true } : { status: 'completed' };
        },
        cwd: '.', scriptPath: 'memory_inference.py',
        spawnImpl: fakeSpawn(JSON.stringify({ ok: true, result: { records: [], rationale: 'none' } })),
        logger: { error() {} },
    });
    await runner._runTask(task);
    assert.ok(calls.some(([op]) => op === 'complete_memory_task'));
    assert.equal(runner.activeTask, null);
});

test('runner quarantines malformed extraction output instead of retrying it', async () => {
    const calls = [];
    const runner = new MemoryQueueRunner({
        pythonCommand: 'python', workerCall: async (op, args) => {
            calls.push([op, args]);
            return op === 'heartbeat_memory_task' ? { renewed: true } : { quarantined: true };
        },
        cwd: '.', scriptPath: 'memory_inference.py',
        spawnImpl: fakeSpawn(JSON.stringify({
            ok: false, permanent: true, error_code: 'model_response_not_valid_json_record_array',
        }), 2),
        logger: { error() {} },
    });
    await runner._runTask(task);
    assert.ok(calls.some(([op]) => op === 'quarantine_memory_task'));
    assert.ok(!calls.some(([op]) => op === 'retry_memory_task'));
});

test('runner does not complete a task after lease loss', async () => {
    const calls = [];
    const runner = new MemoryQueueRunner({
        pythonCommand: 'python', workerCall: async (op, args) => {
            calls.push(op);
            return op === 'heartbeat_memory_task' ? { renewed: false } : null;
        },
        cwd: '.', scriptPath: 'memory_inference.py',
        spawnImpl: fakeSpawn(JSON.stringify({ ok: true, result: { records: [] } }), 0, 5500),
        logger: { error() {} },
    });
    // Force the first heartbeat to execute while the child is active.
    runner.heartbeatIntervalMs = 5000;
    const pending = runner._runTask(task);
    await new Promise(resolve => setTimeout(resolve, 0));
    await pending;
    assert.ok(!calls.includes('complete_memory_task'));
});

test('runner disable pauses claims and enable resumes polling', async () => {
    let claims = 0;
    const runner = new MemoryQueueRunner({
        pythonCommand: 'python', workerCall: async () => { claims += 1; return null; },
        cwd: '.', scriptPath: 'memory_inference.py', logger: { error() {} },
    });
    runner.enable();
    await new Promise(resolve => setTimeout(resolve, 20));
    runner.disable();
    const paused = claims;
    await new Promise(resolve => setTimeout(resolve, 30));
    assert.equal(claims, paused);
    assert.equal(runner.status().state, 'disabled');
    runner.enable();
    await new Promise(resolve => setTimeout(resolve, 20));
    assert.ok(claims > paused);
    await runner.stop();
});
