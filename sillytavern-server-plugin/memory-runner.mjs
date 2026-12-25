import { spawn } from 'node:child_process';

/**
 * Host-side durable queue runner. SQLite remains owned by the JSONL worker;
 * provider inference runs in a separate child so heartbeats and lifecycle
 * cancellation can continue while the model is generating.
 */
export class MemoryQueueRunner {
    constructor({ pythonCommand, workerCall, cwd, env = process.env,
        scriptPath, pollIntervalMs = 2000, heartbeatIntervalMs = 30000,
        spawnImpl = spawn, logger = console } = {}) {
        if (!pythonCommand || typeof workerCall !== 'function' || !cwd || !scriptPath) {
            throw new TypeError('MemoryQueueRunner requires pythonCommand, workerCall, cwd and scriptPath');
        }
        this.pythonCommand = pythonCommand;
        this.workerCall = workerCall;
        this.cwd = cwd;
        this.env = { ...env };
        this.scriptPath = scriptPath;
        this.pollIntervalMs = Math.max(500, Number(pollIntervalMs) || 2000);
        this.heartbeatIntervalMs = Math.max(5000, Number(heartbeatIntervalMs) || 30000);
        this.spawnImpl = spawnImpl;
        this.logger = logger;
        this.timer = null;
        this.heartbeatTimer = null;
        this.child = null;
        this.activeTask = null;
        this.stopping = false;
        this.enabled = false;
        this.busy = false;
        this.lastPollAt = null;
        this.lastErrorCode = null;
    }

    start() { return this.enable(); }

    enable() {
        if (this.stopping) return false;
        this.enabled = true;
        if (!this.timer && !this.busy) this._schedule(0);
        return true;
    }

    disable() {
        this.enabled = false;
        clearTimeout(this.timer);
        this.timer = null;
        return true;
    }

    status() {
        return {
            state: this.stopping ? 'stopping' : !this.enabled ? 'disabled' :
                this.activeTask ? 'running' : this.busy ? 'polling' : 'idle',
            enabled: this.enabled, stopping: this.stopping, busy: this.busy,
            activeTaskUid: this.activeTask?.task_uid || null,
            childRunning: Boolean(this.child), lastPollAt: this.lastPollAt,
            lastErrorCode: this.lastErrorCode,
        };
    }

    _schedule(delay = this.pollIntervalMs) {
        if (this.stopping || !this.enabled) return;
        clearTimeout(this.timer);
        this.timer = setTimeout(() => {
            this.timer = null;
            void this._tick();
        }, delay);
        this.timer.unref?.();
    }

    async _tick() {
        if (this.stopping || !this.enabled || this.busy) return;
        this.busy = true;
        this.lastPollAt = Date.now();
        try {
            const task = await this.workerCall('claim_memory_task', {});
            if (task) await this._runTask(task);
        } catch (error) {
            this.lastErrorCode = error?.name || 'Error';
            this.logger.error?.('[NovelForge memory queue] poll failed:', this.lastErrorCode);
        } finally {
            this.busy = false;
            if (this.enabled && !this.stopping) this._schedule(this.activeTask ? 250 : this.pollIntervalMs);
        }
    }

    async _recordObservation(task, result, durationMs, overrides = {}) {
        const fallbackReason = result?.fallback_reason || null;
        const outputText = typeof result?.synopsis_text === 'string' ? result.synopsis_text :
            typeof result?.summary_text === 'string' ? result.summary_text : '';
        try {
            await this.workerCall('record_memory_task_observation', {
                duration_ms: Math.max(0, Number(durationMs) || 0),
                schema_valid: overrides.schemaValid ?? !fallbackReason,
                timed_out: overrides.timedOut ?? false,
                quarantined: overrides.quarantined ?? false,
                provider_unreachable: overrides.providerUnreachable ??
                    (fallbackReason === 'provider_error'),
                output_text: outputText.slice(0, 8192),
            });
        } catch (error) {
            // Telemetry is advisory: it must never alter authoritative queue completion.
            this.logger.error?.('[NovelForge memory queue] observer update failed:', error?.name || 'Error');
        }
    }

    async _runTask(task) {
        if (!task || typeof task.task_uid !== 'string' || typeof task.lease_token !== 'string' ||
            !task.input_payload || typeof task.input_payload !== 'object') {
            this.logger.error?.('[NovelForge memory queue] invalid claimed task envelope');
            return;
        }
        this.activeTask = task;
        const startedAt = Date.now();
        let leaseLost = false;
        let stdout = '';
        let stderr = '';
        let childError = null;
        const child = this.spawnImpl(this.pythonCommand, [this.scriptPath], {
            cwd: this.cwd, env: this.env, stdio: ['pipe', 'pipe', 'pipe'], windowsHide: true,
        });
        this.child = child;
        child.stdout.setEncoding('utf8');
        child.stderr.setEncoding('utf8');
        child.stdout.on('data', chunk => {
            stdout += chunk;
            if (stdout.length > 512 * 1024) {
                childError = Object.assign(new Error('inference response exceeded output limit'), { permanent: true });
                child.kill();
            }
        });
        child.stderr.on('data', chunk => {
            stderr += chunk;
            if (stderr.length > 16 * 1024) stderr = stderr.slice(-16 * 1024);
        });
        child.on('error', error => { childError = error; });
        const heartbeat = async () => {
            if (leaseLost || this.stopping) return;
            try {
                const result = await this.workerCall('heartbeat_memory_task', {
                    task_uid: task.task_uid, lease_token: task.lease_token,
                });
                if (!result?.renewed) {
                    leaseLost = true;
                    child.kill();
                }
            } catch (error) {
                // A transient bridge failure is not proof that the lease was lost.
                this.logger.error?.('[NovelForge memory queue] heartbeat failed:', error?.name || 'Error');
            }
        };
        this.heartbeatTimer = setInterval(() => { void heartbeat(); }, this.heartbeatIntervalMs);
        this.heartbeatTimer.unref?.();

        const closed = new Promise(resolve => child.once('close', (code, signal) => resolve({ code, signal })));
        try {
            child.stdin.end(JSON.stringify({ task }) + '\n');
            const exit = await closed;
            if (leaseLost || this.stopping) return;
            if (childError) throw childError;
            if (exit.code !== 0) {
                let detail = null;
                try { detail = JSON.parse(stdout); } catch { /* provider process may have failed before its envelope */ }
                await this._recordObservation(task, null, Date.now() - startedAt,
                    { schemaValid: false, quarantined: Boolean(detail?.permanent) });
                if (detail?.permanent) {
                    await this.workerCall('quarantine_memory_task', {
                        task_uid: task.task_uid, lease_token: task.lease_token,
                        reason: String(detail.error_code || 'invalid_extraction_result'),
                    });
                } else {
                    await this.workerCall('retry_memory_task', {
                        task_uid: task.task_uid, lease_token: task.lease_token,
                        error: String(detail?.error_code || 'provider_inference_failed'),
                    });
                }
                return;
            }
            let envelope;
            try { envelope = JSON.parse(stdout); }
            catch { throw Object.assign(new Error('inference process returned invalid JSON'), { permanent: true }); }
            if (!envelope || envelope.ok !== true || !envelope.result || typeof envelope.result !== 'object') {
                await this._recordObservation(task, null, Date.now() - startedAt,
                    { schemaValid: false, quarantined: Boolean(envelope?.permanent) });
                if (envelope?.permanent) {
                    await this.workerCall('quarantine_memory_task', {
                        task_uid: task.task_uid, lease_token: task.lease_token,
                        reason: String(envelope.error_code || 'invalid_extraction_result'),
                    });
                } else {
                    await this.workerCall('retry_memory_task', {
                        task_uid: task.task_uid, lease_token: task.lease_token,
                        error: String(envelope?.error_code || 'provider_inference_failed'),
                    });
                }
                return;
            }
            await this._recordObservation(task, envelope.result, Date.now() - startedAt);
            await this.workerCall('complete_memory_task', {
                task_uid: task.task_uid, lease_token: task.lease_token, result: envelope.result,
            });
        } catch (error) {
            if (leaseLost || this.stopping) return;
            await this._recordObservation(task, null, Date.now() - startedAt, {
                schemaValid: false, quarantined: Boolean(error?.permanent || error?.name === 'StorageError'),
            });
            if (error?.permanent || error?.name === 'StorageError') {
                try {
                    await this.workerCall('quarantine_memory_task', {
                        task_uid: task.task_uid, lease_token: task.lease_token,
                        reason: 'invalid_inference_response',
                    });
                } catch (queueError) {
                    this.logger.error?.('[NovelForge memory queue] quarantine failed:', queueError?.name || 'Error');
                }
            } else {
                try {
                    await this.workerCall('retry_memory_task', {
                        task_uid: task.task_uid, lease_token: task.lease_token,
                        error: 'inference_process_failed',
                    });
                } catch (queueError) {
                    this.logger.error?.('[NovelForge memory queue] retry failed:', queueError?.name || 'Error');
                }
            }
            this.logger.error?.('[NovelForge memory queue] task failed:', error?.name || 'Error');
        } finally {
            clearInterval(this.heartbeatTimer);
            this.heartbeatTimer = null;
            this.child = null;
            this.activeTask = null;
        }
    }

    async stop() {
        this.stopping = true;
        this.enabled = false;
        clearTimeout(this.timer);
        clearInterval(this.heartbeatTimer);
        this.timer = null;
        this.heartbeatTimer = null;
        if (this.child) this.child.kill();
        // A shutdown deliberately leaves an interrupted lease to expire and be
        // retried by the next process; it never marks unfinished work complete.
    }
}
