/** Bind lifecycle callbacks to one exact child-process instance. */
export function attachWorkerLifecycle({ child, isCurrent, onError, onExit, closeReader }) {
    if (!child || typeof child.on !== 'function' || typeof isCurrent !== 'function') {
        throw new TypeError('A child process and current-instance predicate are required');
    }
    child.on('error', error => {
        if (isCurrent()) onError(error);
    });
    child.on('exit', (code, signal) => {
        if (!isCurrent()) {
            closeReader?.();
            return;
        }
        onExit(code, signal);
    });
}
