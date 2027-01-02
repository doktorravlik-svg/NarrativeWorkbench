/** Bind lifecycle callbacks to one exact child-process instance. */
export function attachWorkerLifecycle({ child, isCurrent, onError, onExit, closeReader }) {
    if (!child || typeof child.on !== 'function' || typeof isCurrent !== 'function') {
        throw new TypeError('A child process and current-instance predicate are required');
    }
    let exitHandled = false;
    const finish = (code, signal) => {
        if (exitHandled) return;
        exitHandled = true;
        if (!isCurrent()) {
            closeReader?.();
            return;
        }
        onExit(code, signal);
    };
    child.on('error', error => {
        if (isCurrent()) onError(error);
    });
    child.on('exit', finish);
    // ChildProcess emits close after stdio closes. A spawn failure can emit
    // error + close without a useful exit event, so close is the terminal
    // lifecycle fallback; the guard prevents duplicate exit/close handling.
    child.on('close', finish);
}
