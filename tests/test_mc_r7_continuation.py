import json
import unittest
from rc_fire.integration import mc_r7_dual_route as mc7
from rc_fire.integration import mc_r7_continuation as m
from rc_fire.integration import mc_r4a_cross_verification as mc4a
from test_mc_r3_reconciliation import inputs

class TestContinuation(unittest.TestCase):
    def test_chronological_whole_minute_windows(self):
        c=mc4a.matched_column(inputs(),527.16,6.5)
        times=sorted(set(range(0,91,5))|set(range(30,46))|set(range(65,81)))
        allrows=[]
        for grid,dt,nodes in ((16,1.,5),(24,.5,9)):
            heat=mc7.prepare_heat(c,times=times,grid=grid,dt=dt,moisture=1.5)
            for a in ((527.16,6.5,0.),(1134.,16.,-38.9)):
                h=m.history(c,heat,times=times,grid=grid,route="hot_rolled",
                            ductility="B",actions=a,nodes=nodes)
                self.assertEqual(h["rows"][0]["status"],mc7.WITHIN,h["rows"][0])
                self.assertIsNone(h["actual_t_R_minutes"])
                for r in h["rows"]:
                    if r["status"]==mc7.WITHIN:
                        self.assertLess(r["equilibrium_residual"],1e-7)
                        self.assertGreater(r["global_tangent_min"],0.)
                        self.assertLessEqual(r["ratio"],1.)
                allrows.append({"grid":grid,"nodes":nodes,"actions":a,**h})
        print("MC_R7_CONTINUATION",json.dumps(allrows,allow_nan=False))
