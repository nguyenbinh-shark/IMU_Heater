"""Meaningful host-guard shutdown checks, including active heating on a fake rig."""
import datetime as dt
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'bench'))
from run_plan import DeadlineRig, SafetyStop, cooldown


class GuardTests(unittest.TestCase):
    def test_passive_cooldown_reaches_reference_without_starting_fan(self):
        class CoolingRig:
            def __init__(self):
                self.state={'t_ms':0,'temp_c':34.,'mcu_c':32.}
                self.commands=[]
            def now_s(self):return self.state['t_ms']/1000
            def cmd(self,text):self.commands.append(text)
            def sleep_device(self,seconds):
                self.state['t_ms']+=round(seconds*1000)
                self.state['temp_c']=max(31.,34.-self.now_s()*.05)
                self.state['mcu_c']=max(31.,32.-self.now_s()*.01)
        for fan in [0,1]:
            rig=CoolingRig()
            pc={'tol_K':.3,'max_wait_s':300,'settle_after_fan_s':0,
                'stable_window_s':30,'slope_K_per_min':.01}
            if fan==0:pc['cooldown_fan']=0
            self.assertTrue(cooldown(rig,pc,{'imu_c':31.,'mcu_c':31.}))
            self.assertLessEqual(abs(rig.state['temp_c']-31.),.3)
            self.assertGreaterEqual(rig.now_s(),60)
            self.assertEqual(rig.commands,[f'FAN {fan}','FAN 0'])

    def test_voltage_and_temperature_bounds(self):
        for limits,state in [({'max_temp_c':45},{'temp_c':45}),
                             ({'min_vbat':23},{'vbat':22.9}),
                             ({'max_vbat':25},{'vbat':25.1}),
                             ({'max_mcu_c':65},{'mcu_c':65})]:
            rig=DeadlineRig(None,limits=limits)
            rig.state={'t_ms':1,**state}
            with self.assertRaises(SafetyStop):rig.check_deadline()

    def test_unadvanced_telemetry_stops(self):
        rig=DeadlineRig(None,limits={'max_telemetry_age_s':.001})
        rig.state={'t_ms':1}
        rig.check_deadline()
        rig._seen_at-=1
        with self.assertRaisesRegex(SafetyStop,'telemetry'):rig.check_deadline()

    def test_zero_heat_guard_accepts_zero_and_rejects_nonzero_pwm(self):
        rig=DeadlineRig(None,limits={'max_duty_cnt':0})
        rig.state={'t_ms':1,'duty_cnt':0}
        rig.check_deadline()
        rig.state={'t_ms':2,'duty_cnt':1}
        with self.assertRaisesRegex(SafetyStop,'duty_cnt'):rig.check_deadline()

    def test_guard_unwinds_heating_and_does_not_start_next_run(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            plan={'name':'guard','host_limits':{'max_temp_c':34},'runs':[
                {'id':'heat','mode':'OPEN','duration_s':300,'events':[[0,'DUTY 0.015']]},
                {'id':'must_not_start','mode':'OPEN','duration_s':5}]}
            path=root/'plan.json';path.write_text(json.dumps(plan))
            result=subprocess.run([sys.executable,'-X','utf8',str(ROOT/'bench/run_plan.py'),
                str(path),'--fake','--speed','50','--yes','--room','26','--out',tmp],
                capture_output=True,text=True,timeout=30)
            self.assertIn('host safety',result.stdout)
            self.assertNotIn('[2/2]',result.stdout)
            metas=list(root.glob('*_guard_FAKE/*/meta.json'))
            self.assertEqual(len(metas),1,result.stdout+result.stderr)
            self.assertTrue(json.loads(metas[0].read_text())['status'].startswith('host safety'))
            shutdown=list(root.glob('*_guard_FAKE/shutdown_*.json'))
            self.assertTrue(json.loads(shutdown[0].read_text())['verified_off'])


if __name__=='__main__':unittest.main()
