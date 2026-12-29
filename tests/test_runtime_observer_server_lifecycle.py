import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock

from novelforge_runtime.web import create_server


class RuntimeObserverServerLifecycleTests(unittest.TestCase):
    def make_database(self, path):
        with sqlite3.connect(path) as conn:
            conn.execute("CREATE TABLE meta(key TEXT PRIMARY KEY,value TEXT NOT NULL)")

    def test_server_owns_explicitly_enabled_observer_and_closes_once(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "adapter.db"
            self.make_database(path)
            runtime = Mock()
            runtime.observer = None
            runtime.enable_runtime_observer.return_value = object()
            server = create_server(object(), runtime, port=0, observer_db_path=path)
            self.assertTrue(server._runtime_observer_owned)
            runtime.enable_runtime_observer.assert_called_once_with(str(path.resolve()))
            server.server_close()
            server.server_close()
            runtime.close_runtime_observer.assert_called_once_with()

    def test_server_does_not_take_ownership_of_existing_observer(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "adapter.db"
            self.make_database(path)
            runtime = Mock()
            runtime.observer = object()
            server = create_server(object(), runtime, port=0, observer_db_path=path)
            self.assertFalse(server._runtime_observer_owned)
            runtime.enable_runtime_observer.assert_not_called()
            server.server_close()
            runtime.close_runtime_observer.assert_not_called()

    def test_observer_opt_in_rejects_missing_or_in_memory_database(self):
        runtime = Mock()
        runtime.observer = None
        with self.assertRaisesRegex(ValueError, "existing file-backed"):
            create_server(object(), runtime, port=0, observer_db_path=":memory:")
        with tempfile.TemporaryDirectory() as temp:
            missing = Path(temp) / "missing.db"
            with self.assertRaisesRegex(ValueError, "existing file-backed"):
                create_server(object(), runtime, port=0, observer_db_path=missing)
        runtime.enable_runtime_observer.assert_not_called()

    def test_default_server_keeps_observer_disabled(self):
        runtime = Mock()
        runtime.observer = None
        server = create_server(object(), runtime, port=0)
        self.assertFalse(server._runtime_observer_owned)
        runtime.enable_runtime_observer.assert_not_called()
        server.server_close()
        runtime.close_runtime_observer.assert_not_called()


if __name__ == "__main__":
    unittest.main()
