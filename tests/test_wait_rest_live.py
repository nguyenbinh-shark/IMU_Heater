"""Idle stabilization must leave observable telemetry and verified heater-off."""
import csv
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT=Path(__file__).resolve().parents[1]


class RestTests(unittest.TestCase):
    def test_flat_and_timeout_both_record_live_state_and_shutdown(self):
        for window,expected_code in [(60,0),(1200,1)]:
            with self.subTest(window=window),tempfile.TemporaryDirectory() as tmp:
                log=Path(tmp)/'rest.csv'
                result=subprocess.run([sys.executable,'-X','utf8',str(ROOT/'bench/wait_rest.py'),
                    '--fake','--window',str(window),'--max-wait','120','--slope','100',
                    '--log',str(log)],capture_output=True,text=True,timeout=20)
                self.assertEqual(result.returncode,expected_code,result.stdout+result.stderr)
                off=[json.loads(s.removeprefix('FINAL_OFF ')) for s in result.stdout.splitlines() if s.startswith('FINAL_OFF ')]
                self.assertTrue(off[-1]['verified_off'],result.stdout)
                with log.with_name('rest_live.csv').open() as stream:rows=list(csv.DictReader(stream))
                self.assertTrue(rows)
                self.assertTrue(all(r['mode']=='0' and r['duty_cnt']=='0' for r in rows))
                self.assertTrue(log.exists())


if __name__=='__main__':unittest.main()
