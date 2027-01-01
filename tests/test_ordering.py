"""Contract tests for the dependency-free ordering prototype."""
import random
import sqlite3
import unittest

from novelforge_adapter.ordering import (
    OrderingError, generate_key_between, generate_n_keys_between, validate_key,
)


class OrderingTests(unittest.TestCase):
    def test_examples_and_integer_boundaries(self):
        self.assertEqual(generate_key_between(), "a0")
        self.assertEqual(generate_key_between("a0", "a1"), "a0V")
        self.assertEqual(generate_key_between("Zz", "a0"), "ZzV")
        self.assertEqual(generate_key_between(None, "a0"), "Zz")
        self.assertEqual(generate_key_between("az", None), "b00")

    def test_invalid(self):
        for key in ("", "a", "a00", "a!", "A" + "0" * 26):
            with self.subTest(key=key), self.assertRaises(OrderingError):
                validate_key(key)
        with self.assertRaises(OrderingError):
            generate_key_between("a1", "a1")
        with self.assertRaises(OrderingError):
            generate_n_keys_between("a1", "a0", 0)

    def test_batch_and_binary_order(self):
        keys = generate_n_keys_between("a0", "a1", 1000)
        self.assertEqual(len(set(keys)), 1000)
        self.assertEqual(keys, sorted(keys))
        self.assertTrue(all("a0" < k < "a1" for k in keys))
        db = sqlite3.connect(":memory:")
        try:
            db.execute("CREATE TABLE positions(k TEXT COLLATE BINARY)")
            db.executemany("INSERT INTO positions VALUES (?)", [(k,) for k in reversed(keys)])
            self.assertEqual([r[0] for r in db.execute("SELECT k FROM positions ORDER BY k")], keys)
        finally:
            db.close()

    def test_seeded_insertions(self):
        rng = random.Random(1729)
        keys = []
        for _ in range(10000):
            i = rng.randrange(len(keys) + 1)
            key = generate_key_between(keys[i-1] if i else None,
                                       keys[i] if i < len(keys) else None)
            keys.insert(i, key)
        self.assertEqual(keys, sorted(set(keys)))
        for key in keys:
            validate_key(key)

    def test_append_and_prepend(self):
        for left, right in ((None, "a0"), ("a0", None), (None, None)):
            keys = generate_n_keys_between(left, right, 100)
            self.assertEqual(keys, sorted(set(keys)))
            self.assertTrue(all((left is None or left < k) and
                                (right is None or k < right) for k in keys))

    def test_adversarial_hot_gap_does_not_recurse(self):
        # Repeated insertion into the same interval grows keys far beyond
        # Python's recursion limit. Every intermediate key must remain valid.
        left, right = "a0", "a1"
        for _ in range(6000):
            candidate = generate_key_between(left, right)
            self.assertLess(left, candidate)
            self.assertLess(candidate, right)
            self.assertEqual(validate_key(candidate), candidate)
            right = candidate
        self.assertGreater(len(right), 1000)

    def test_repeated_upper_hot_gap(self):
        left, right = "a0", "a1"
        for _ in range(6000):
            candidate = generate_key_between(left, right)
            self.assertTrue(left < candidate < right)
            left = candidate
        self.assertGreater(len(left), 1000)

    def test_published_base62_reference_vectors(self):
        # Public rocicorp/httpie README vectors, transcribed as test data.
        singles = (
            (None, None, "a0"), ("a0", None, "a1"),
            ("a1", None, "a2"), (None, "a0", "Zz"),
            ("a1", "a2", "a1V"),
        )
        for left, right, expected in singles:
            with self.subTest(left=left, right=right):
                self.assertEqual(generate_key_between(left, right), expected)
        batches = (
            (None, None, ["a0", "a1", "a2"]),
            ("a0", None, ["a1", "a2", "a3"]),
            (None, "a0", ["Zx", "Zy", "Zz"]),
            ("a1", "a2", ["a1G", "a1V", "a1l"]),
        )
        for left, right, expected in batches:
            with self.subTest(left=left, right=right):
                self.assertEqual(generate_n_keys_between(left, right, 3), expected)

    def test_reference_vectors_with_sqlite_binary_collation(self):
        keys = ["Zz", "a0", "a1", "a1G", "a1V", "a1l", "a2"]
        with sqlite3.connect(":memory:") as db:
            db.execute("CREATE TABLE positions(k TEXT COLLATE BINARY UNIQUE)")
            db.executemany("INSERT INTO positions VALUES (?)", [(k,) for k in reversed(keys)])
            self.assertEqual([r[0] for r in db.execute(
                "SELECT k FROM positions ORDER BY k COLLATE BINARY"
            )], keys)
            with self.assertRaises(sqlite3.IntegrityError):
                db.execute("INSERT INTO positions VALUES ('a1')")

    def test_seeded_mixed_operations_sqlite_and_key_invariants(self):
        rng = random.Random(42)
        keys = []
        with sqlite3.connect(":memory:") as db:
            db.execute("CREATE TABLE positions(k TEXT COLLATE BINARY PRIMARY KEY)")
            for step in range(5000):
                mode = rng.randrange(4)
                index = 0 if mode == 0 else len(keys) if mode == 1 else rng.randrange(len(keys) + 1)
                left = keys[index - 1] if index else None
                right = keys[index] if index < len(keys) else None
                batch = generate_n_keys_between(left, right, rng.randint(1, 5)) if mode == 3 else [generate_key_between(left, right)]
                for key in batch:
                    self.assertEqual(validate_key(key), key)
                    self.assertTrue(left is None or left < key)
                    self.assertTrue(right is None or key < right)
                    self.assertFalse(key.endswith("0") and len(key) > (ord(key[0]) - ord("a") + 2 if key[0] >= "a" else ord("Z") - ord(key[0]) + 2))
                keys[index:index] = batch
                db.executemany("INSERT INTO positions(k) VALUES (?)", [(k,) for k in batch])
                if step % 100 == 0 or step == 4999:
                    actual = [r[0] for r in db.execute("SELECT k FROM positions ORDER BY k COLLATE BINARY")]
                    self.assertEqual(actual, keys)

    def test_hot_gap_1000_length_diagnostic(self):
        # Diagnostic, not a guessed production rebalance threshold.
        import time
        for direction in ("lower", "upper"):
            left, right = "a0", "a1"
            started = time.perf_counter()
            for _ in range(1000):
                key = generate_key_between(left, right)
                self.assertTrue(left < key < right)
                self.assertEqual(validate_key(key), key)
                if direction == "lower":
                    right = key
                else:
                    left = key
            elapsed = time.perf_counter() - started
            self.assertLessEqual(len(key), 1010)
            print(f"ordering diagnostic: direction={direction}, inserts=1000, key_length={len(key)}, elapsed_seconds={elapsed:.6f}")
