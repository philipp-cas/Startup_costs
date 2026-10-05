import itertools
from pathlib import Path
import sys
import unittest

import numpy as np
import pandas as pd

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from optimization import optimize_dispatch
from ramp_optimization import optimize_mso_transitions
from downtime_optimization import optimize_downtime_startup


class DowntimeTests(unittest.TestCase):
    def test_constant_multiplier_reproduces_existing_solvers(self):
        ix=pd.date_range("2024-01-01",periods=7,freq="h",tz="UTC")
        p=pd.Series([70,100,-10,10,100,90,-50],index=ix,dtype=float)
        kwargs=dict(nominal_capacity_mw=1.,minimum_load_mw=.3,marginal_cost=20.,no_load_cost=4.,startup_cost_eur_per_mw=25.)
        for mode,solver in [("unrestricted",optimize_dispatch),("mso",optimize_mso_transitions)]:
            a=solver(p,**kwargs)
            b=optimize_downtime_startup(p,transition_mode=mode,hot_multiplier=1.,warm_multiplier=1.,cold_multiplier=1.,**kwargs)
            self.assertAlmostEqual(a.summary["objective_eur"],b.summary["objective_eur"])
            np.testing.assert_allclose(a.dispatch.power_mw,b.dispatch.power_mw)

    def test_matches_exhaustive_paths_with_endogenous_offline_duration(self):
        ix=pd.date_range("2024-01-01",periods=6,freq="h",tz="UTC")
        prices=[70.,100.,-40.,-20.,90.,-50.]
        charge=[20.,30.,25.,15.,35.,20.]
        for mode,caps in itertools.product(["unrestricted","mso"],[[1.]*6,[1.,1.,0.,.5,1.,1.]]):
            best=-np.inf
            for path in itertools.product([0,1,2],repeat=6):
                prev,age,objective,feasible=0,4,0.,True
                for t,a in enumerate(path):
                    if (a>0 and caps[t]<.3) or (mode=="mso" and ((prev==0 and a==2) or (prev==2 and a==0 and caps[t]>=.3))):
                        feasible=False
                        break
                    q=[0.,.3,caps[t]][a]
                    factor=.25 if age<=1 else (.5 if age<=3 else 1.)
                    objective+=(prices[t]-20.)*q-3.*(a>0)-charge[t]*factor*(prev==0 and a>0)
                    age=age+1 if a==0 and prev==0 else (1 if a==0 else 0)
                    prev=a
                if feasible:
                    best=max(best,objective)
            result=optimize_downtime_startup(pd.Series(prices,index=ix),transition_mode=mode,
                nominal_capacity_mw=1.,minimum_load_mw=.3,marginal_cost=20.,no_load_cost=3.,
                startup_cost_eur_per_mw=pd.Series(charge,index=ix),available_capacity=pd.Series(caps,index=ix),
                hot_hours=1,warm_hours=3,hot_multiplier=.25,warm_multiplier=.5,cold_multiplier=1.)
            self.assertAlmostEqual(result.summary["objective_eur"],best)


if __name__=="__main__":
    unittest.main()
