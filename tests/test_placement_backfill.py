import unittest

from novelforge_adapter.placement_backfill import ALPHABET, CAPACITY, evenly_spaced_keys


class PlacementKeyTests(unittest.TestCase):
    def test_binary_order_unique_and_bounded(self):
        for count in (0, 1, 2, 62, 1000):
            keys = evenly_spaced_keys(count)
            self.assertEqual(len(keys), count)
            self.assertEqual(keys, sorted(set(keys)))
            self.assertTrue(all(len(k) == 10 and set(k) <= set(ALPHABET) for k in keys))
            self.assertTrue(all("0" * 10 < k < "z" * 10 for k in keys))

    def test_invalid_counts_fail_closed(self):
        for count in (-1, True, 1.5, CAPACITY - 1):
            with self.assertRaises(ValueError):
                evenly_spaced_keys(count)


if __name__ == "__main__":
    unittest.main()
