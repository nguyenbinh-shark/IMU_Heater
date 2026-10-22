"""Check timing and cooldown acceptance without accessing hardware."""
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'bench'))
from heat_cycles import HoldTracker, save_json, stable_room


class CycleCriteriaTests(unittest.TestCase):
    def test_full_five_seconds_required_after_reaching_target(self):
        hold = HoldTracker()
        self.assertFalse(hold.update(0, 39.5))
        self.assertIsNone(hold.start_tick)
        self.assertFalse(hold.update(1000, 40.0))
        self.assertFalse(hold.update(5999, 40.25))
        self.assertTrue(hold.update(6000, 40.25))

    def test_out_of_band_restarts_hold_timer(self):
        hold = HoldTracker()
        hold.update(0, 40.0)
        self.assertFalse(hold.update(4000, 40.625))
        self.assertIsNone(hold.start_tick)
        self.assertFalse(hold.update(6000, 40.0))
        self.assertFalse(hold.update(10000, 40.0))
        self.assertTrue(hold.update(11000, 40.0))

    def test_cooling_needs_full_stable_minute(self):
        good = dict(span_s=60, range_c=.25, min_c=33.75, max_c=34.0)
        self.assertTrue(stable_room(good))
        self.assertFalse(stable_room({**good, 'span_s': 59.99}))
        self.assertFalse(stable_room({**good, 'range_c': .375}))
        self.assertTrue(stable_room({**good, 'min_c': 34.5, 'max_c': 34.75}))


class SaveJsonTests(unittest.TestCase):
    def test_transient_lock_is_retried(self):
        real_replace = Path.replace
        calls = []

        def locked_twice(self, target):
            calls.append(target)
            if len(calls) <= 2:
                raise PermissionError(13, 'Access is denied')
            return real_replace(self, target)

        with tempfile.TemporaryDirectory() as temp, \
                patch.object(Path, 'replace', locked_twice), patch('heat_cycles.time.sleep'):
            path = Path(temp) / 'progress.json'
            save_json(path, {'cycle': 12})
            self.assertEqual(json.loads(path.read_text()), {'cycle': 12})
        self.assertEqual(len(calls), 3)

    def test_persistent_lock_still_raises(self):
        with tempfile.TemporaryDirectory() as temp, \
                patch.object(Path, 'replace', side_effect=PermissionError(13, 'Access is denied')) as replace, \
                patch('heat_cycles.time.sleep'):
            with self.assertRaises(PermissionError):
                save_json(Path(temp) / 'session.json', {})
        self.assertEqual(replace.call_count, 10)


if __name__ == '__main__':
    unittest.main()
