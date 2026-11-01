"""A warm-board CTRL start must not inject a fake initial sensor update."""
from pathlib import Path
import sys
import unittest

import numpy as np

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'bench'))
from tune_hac_robust import build,case,run,load_plant,verify
import json


class ScheduleTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        out=ROOT/'tests/build/hac_kernel_schedule'
        out.mkdir(parents=True,exist_ok=True)
        cls.lib=build(out)
        cls.p,_=load_plant(ROOT/'data/identified/20261022_231653/identified_params.json')
        cls.frozen=json.loads((ROOT/'sim/results/pure_pi4h_fc/tuned_params.json').read_text())

    def test_driver_matches_independent_python_loop_for_all_controllers(self):
        verify(self.lib,self.p,self.frozen)

    def test_no_control_action_before_real_refresh(self):
        for phase in [.3,.7,1.2]:
            c=case(self.p,0,.06,phase=phase)
            first=np.flatnonzero(c['fresh'])[0]
            self.assertGreaterEqual(first*.32,phase)
            self.assertLess(first*.32-phase,.32)
            _,trace=run(self.lib,c,'HACpurePI4H',self.frozen['controllers']['HACpurePI4H']['params'],True)
            self.assertTrue(np.all(trace[:first,2]==0))
            self.assertTrue(np.all(trace[:first,3]==0))

    def test_regular_phase_zero_has_exact_1280ms_updates(self):
        c=case(self.p,0,0.,phase=0.)
        self.assertTrue(np.all(np.diff(np.flatnonzero(c['fresh']))==4))


if __name__=='__main__':unittest.main()
