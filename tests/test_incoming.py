import unittest,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from incoming import reconcile,project


class Inbound(unittest.TestCase):
    def setUp(self):
        self.data=dict(day='2026-01-01',cnTotal=3,wingTotal=2,
            cn=[dict(id='a',name='신규',active=True,ordered=21,shipped=9,excluded=3,pack=3),
                dict(id='b',active=False)],
            wing=[dict(id='c',name='가',active=True,requested=3,received=1,cancelled=0,pack=1,option='11')])

    def test_remaining(self):
        r=project(reconcile(self.data),{'11':0},str)
        self.assertEqual(r['cn'],[[None,'신규',3,None]])
        self.assertEqual(r['wing'],[[0,'가',2,None]])

    def test_multiple_or_invalid(self):
        for field,value in [('ordered',22),('shipped',24),('active',False),('pack',0)]:
            with self.assertRaises(ValueError):
                reconcile(dict(self.data,cn=[dict(self.data['cn'][0],**{field:value})]))
        with self.assertRaises(ValueError):
            reconcile(dict(self.data,wing=self.data['wing']*2,wingTotal=4))
