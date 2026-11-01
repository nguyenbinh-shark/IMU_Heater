"""Independent ZOH reference for the development-only thermal model."""
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest

import numpy as np
from scipy.linalg import expm

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'bench'))
from identify_hac_four_node import matrices,respond
from identify_logs import DT


class FourNodeTests(unittest.TestCase):
    def test_modal_response_matches_matrix_exponential_with_hidden_initial_heat(self):
        for cb,cm in [(10.,100.),(100.,5000.)]:
            q=dict(c_h=.14,c_b=cb,c_m=cm,r_hi=20.,r_ha=200.,r_hb=80.,r_bm=20.,r_ma=10.)
            a,b=matrices(q)
            self.assertTrue(np.all(np.linalg.eigvals(a).real<0))
            aug=np.zeros((5,5));aug[:4,:4]=a;aug[:4,4]=b
            disc=expm(aug*DT);ad,bd=disc[:4,:4],disc[:4,4]
            power=np.random.default_rng(710).uniform(0,.18,800)
            ds=SimpleNamespace(p=power,y=np.array([32.]))
            actual=respond(q,ds,31.5,.2,-.3)
            x=np.array([.5,.5,.7,.2]);expected=[]
            for value in power:
                expected.append(x[[1,3]].copy());x=ad@x+bd*value
            np.testing.assert_allclose(actual,np.array(expected).T,atol=1e-9,rtol=1e-9)


if __name__=='__main__':unittest.main()
