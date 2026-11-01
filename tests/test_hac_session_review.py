"""Independent raw-telemetry failures cannot be hidden behind status=ok."""
from pathlib import Path
import json
import subprocess
import sys
import tempfile
import unittest

import pandas as pd

ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/'bench'),str(ROOT/'tests')]
from review_hac_session import check_rows
from test_hac_campaign_quality import QualityTests


class RawReviewTests(unittest.TestCase):
    def setUp(self):
        self.fixture=QualityTests()
        self.fixture.setUp()
        self.addCleanup(self.fixture.doCleanups)
        self.g=pd.read_csv(self.fixture.run/'G.csv')
        self.c=pd.read_csv(self.fixture.run/'C.csv')
        self.meta=self.fixture.meta
        self.config=self.meta['run']
        self.limits={'min_vbat':23,'max_vbat':25,'max_temp_c':45,'max_mcu_c':65}

    def check(self):
        return check_rows(self.g,self.c,self.config,self.meta,self.limits)

    def test_valid_telemetry_passes(self):
        detail,frame=self.check()
        self.assertEqual(len(frame),704)
        self.assertEqual(detail['max_PWM_rounding_error_count'],0)

    def test_fan_started_rejected(self):
        self.g.loc[100,'fan_pm']=1
        with self.assertRaisesRegex(RuntimeError,'fan/fault'):self.check()

    def test_idle_with_ok_metadata_rejected(self):
        self.g.loc[100,'mode']=0
        with self.assertRaisesRegex(RuntimeError,'mode'):self.check()

    def test_actual_setpoint_changed_rejected(self):
        self.c.loc[100,'sp_mK']=40500
        with self.assertRaisesRegex(RuntimeError,'setpoint'):self.check()

    def test_wrong_actual_pwm_rejected(self):
        self.c.loc[100,'duty_cnt']=80
        with self.assertRaisesRegex(RuntimeError,'PWM disagrees'):self.check()

    def test_missing_sensor_sequence_rejected(self):
        self.c.loc[100,'seq']=102
        with self.assertRaisesRegex(RuntimeError,'sequence'):self.check()

    def test_missing_g_tail_rejected(self):
        self.g=self.g.iloc[:-20]
        with self.assertRaisesRegex(RuntimeError,'G time coverage'):self.check()

    def test_fake_cannot_be_reviewed_as_hardware(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder=Path(tmp)
            (folder/'source_hashes.json').write_text('{}')
            (folder/'session.json').write_text(json.dumps({'fake':True}))
            result=subprocess.run([sys.executable,'-X','utf8',str(ROOT/'bench/review_hac_session.py'),
                '--campaign',tmp,'--session',tmp,'--stage','pilot','--out',str(folder/'out')],
                capture_output=True,text=True,timeout=30)
            self.assertNotEqual(result.returncode,0)
            self.assertIn('FAKE session cannot',result.stderr)
            self.assertFalse((folder/'out').exists())

    def test_missing_fake_real_flag_cannot_be_labeled_hardware(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder=Path(tmp)
            (folder/'source_hashes.json').write_text('{}')
            (folder/'session.json').write_text(json.dumps({'transport':'stlink'}))
            result=subprocess.run([sys.executable,'-X','utf8',str(ROOT/'bench/review_hac_session.py'),
                '--campaign',tmp,'--session',tmp,'--stage','pilot','--out',str(folder/'out')],
                capture_output=True,text=True,timeout=30)
            self.assertNotEqual(result.returncode,0)
            self.assertIn('explicit boolean fake/real',result.stderr)
            self.assertFalse((folder/'out').exists())


if __name__=='__main__':
    unittest.main(defaultTest='RawReviewTests')
