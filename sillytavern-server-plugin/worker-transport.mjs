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
        let cleanupOnClose = null;
        const cleanup = () => {
            stream.removeListener?.('error', onError);
            if (cleanupOnClose) stream.removeListener?.('close', cleanupOnClose);
        };
        const finish = error => {
            if (settled) return;
            settled = true;
            // Node Writable may emit `error` after invoking the write callback
            // with the same error. Keep the listener until that event (or close)
            // so the callback path cannot turn it into an uncaught exception.
            if (!error) cleanup();
            if (error) reject(error); else resolve();
        };
        const onError = error => { cleanup(); finish(error); };
        if (typeof stream.on === 'function') {
            stream.on('error', onError);
            cleanupOnClose = () => {
                cleanup();
                finish(new Error('NovelForge worker input closed before write callback'));
            };
            stream.on('close', cleanupOnClose);
        }
        try { stream.write(payload, finish); }
        catch (error) { cleanup(); finish(error); }
    });
}
