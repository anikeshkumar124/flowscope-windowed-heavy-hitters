import unittest
from collections import Counter
from random import Random
from flowscope.sketches import SpaceSaving, Reservoir, EpochWindow
from flowscope.benchmark import trial, measure, summarize
from flowscope.workloads import stream


class Tests(unittest.TestCase):
    def test_exact_when_capacity_sufficient(self):
        s=SpaceSaving(4)
        for x in [1,1,2,3,2,1]:
            s.update(x)
        self.assertEqual(s.intervals(),{1:(3,3),2:(2,2),3:(1,1)})
        self.assertEqual(s.bounds(99),(0,0))

    def test_space_saving_bound_property(self):
        for cap in [1,3,12,50]:
            s=SpaceSaving(cap)
            r=Random(4); truth=Counter()
            for _ in range(1000):
                x=r.randrange(60); s.update(x); truth[x]+=1
                self.assertLessEqual(len(s.entries),cap)
                for k in range(60):
                    lo,hi=s.bounds(k)
                    self.assertLessEqual(lo,truth[k])
                    self.assertLessEqual(truth[k],hi)
            self.assertEqual(sum(e.estimate for e in s.entries.values()),1000)

    def test_window_exact_expiry(self):
        w=EpochWindow(2,10)
        for x in [1,2,3]:
            w.start(); w.update(x); w.seal()
        self.assertEqual(w.bounds(),{2:(1,1),3:(1,1)})

    def test_window_bound_against_truth(self):
        w=EpochWindow(4,16); r=Random(3); epochs=[]
        for _ in range(12):
            w.start(); c=Counter()
            for _ in range(110):
                x=r.randrange(70); w.update(x); c[x]+=1
                self.assertLessEqual(w.slots(),16)
            w.seal(); epochs.append(c)
            truth=sum(epochs[-4:],Counter())
            for k,(lo,hi) in w.bounds().items():
                self.assertLessEqual(lo,truth[k])
                self.assertLessEqual(truth[k],hi)

    def test_boundary_contract(self):
        w=EpochWindow(2,4)
        with self.assertRaises(RuntimeError): w.update(1)
        w.start()
        with self.assertRaises(RuntimeError): w.start()
        with self.assertRaises(RuntimeError): w.bounds()
        w.seal()
        with self.assertRaises(RuntimeError): w.seal()

    def test_reservoir_size_and_scaling(self):
        s=Reservoir(10,2)
        for x in range(1000): s.update(x)
        self.assertEqual(len(s.sample),10)
        self.assertAlmostEqual(sum(s.estimates().values()),1000)

    def test_reservoir_reproducible(self):
        a,b=Reservoir(5,5),Reservoir(5,5)
        for i in range(100):
            a.update(i); b.update(i)
        self.assertEqual(a.sample,b.sample)

    def test_reservoir_window_expiry(self):
        w=EpochWindow(2,10,sample=True)
        for x in [1,2,3]:
            w.start()
            for _ in range(100): w.update(x)
            w.seal()
        self.assertEqual(w.estimates(),{2:100,3:100})
        self.assertLessEqual(w.slots(),10)

    def test_workload_seed(self):
        self.assertEqual(list(stream("abrupt",1,100)),list(stream("abrupt",1,100)))
        self.assertNotEqual(list(stream("abrupt",1,100)),list(stream("stationary",1,100)))

    def test_quality_metric(self):
        self.assertEqual(measure(Counter({1:10,2:5}),{1:10,2:5},2),(1,1,0))

    def test_invalid_config(self):
        with self.assertRaises(ValueError): SpaceSaving(0)
        with self.assertRaises(ValueError): EpochWindow(4,3)
        with self.assertRaises(ValueError): trial("abrupt",0,70)
        with self.assertRaises(ValueError): list(stream("unknown",0,10))

    def test_integration(self):
        rows=trial("recurrent",1,128,n=2500)
        self.assertEqual(len(rows),15)
        self.assertTrue(all(0<=r["recall"]<=1 and r["retained_slots"]<=128
                            and r["bounds_violations"]==0 for r in rows))


if __name__=="__main__":
    unittest.main()
