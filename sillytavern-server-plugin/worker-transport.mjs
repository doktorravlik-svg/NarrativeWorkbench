/** JSONL write acceptance is independent of Writable backpressure.
 * A false return means queued, not rejected. Never retry an ambiguous write.
 */
export function writeWorkerRequest(stream, message) {
    let payload;
    try { payload = JSON.stringify(message) + '\n'; }
    catch (error) { return Promise.reject(error); }
    return new Promise((resolve, reject) => {
        if (!stream || stream.destroyed || !stream.writable) {
            reject(new Error('NovelForge worker input unavailable'));
            return;
        }
        let settled = false;
        const cleanup = () => stream.removeListener?.('error', onError);
        const finish = error => {
            if (settled) return;
            settled = true;
            cleanup();
            if (error) reject(error); else resolve();
        };
        const onError = error => finish(error);
        if (typeof stream.on === 'function') stream.on('error', onError);
        try { stream.write(payload, finish); }
        catch (error) { finish(error); }
    });
}
