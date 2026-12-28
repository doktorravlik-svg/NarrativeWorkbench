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
        try {
            stream.write(payload, error => error ? reject(error) : resolve());
        } catch (error) { reject(error); }
    });
}
