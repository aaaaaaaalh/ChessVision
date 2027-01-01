"""Run on Windows from dashboard using python -B -m unittest test_dashboard."""
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic,sleep
from threading import Condition
from types import SimpleNamespace
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import cv2 as cv
import numpy as np
import yaml
from imaging import process,quality,intrinsics,plane,measure,corners
from capture import Recorder
from lab import Lab


def checker():
    gray=np.full((600,800),250,np.uint8)
    for j in range(10):
        for k in range(7):
            if (j+k)%2==0:
                gray[50+j*50:100+j*50,200+k*50:250+k*50]=8
    return cv.cvtColor(gray,cv.COLOR_GRAY2BGR)


def samples():
    grid=np.zeros((54,3),np.float32)
    grid[:,:2]=np.mgrid[:6,:9].T.reshape(-1,2)*20
    K=np.array([[800.,0,400],[0,795,300],[0,0,1]])
    return [cv.projectPoints(grid,np.array([.15*j-.2,.33*k-.4,.1*k]),np.array([j*17.-70,k*22.-90,500.+j*25]),K,None)[0].reshape(-1,2)
            for j in range(4) for k in range(3)]


class Tests(unittest.TestCase):
    def test_corners(self):
        pts=corners(checker(),[6,9,20])
        self.assertEqual(pts.shape,(54,2))
        with self.assertRaises(ValueError):
            corners(checker(),[0,9,20])

    def test_pipeline(self):
        a=checker()
        a[10:30,10:30]=(0,0,255)
        a[30:50,10:30]=(30,0,255)
        self.assertEqual(quality(a,[10,10,10,10])['mean'],76)
        for view in ['raw','hsv','binary','gray','white','black','edges','mask','contour']:
            self.assertEqual(process(a,{'view':view}).shape[:2],(600,800))
        mask=process(a,{'view':'mask'})
        self.assertEqual(mask[12,12],255)
        self.assertEqual(mask[34,12],255)
        self.assertEqual(process(a,{'view':'mask','dual':False})[34,12],0)

    def test_intrinsics_and_geometry(self):
        cal=intrinsics(samples(),[6,9,20],[800,600])
        self.assertLess(cal['rms'],.01)
        self.assertAlmostEqual(cal['camera_matrix'][0][0],800,places=1)
        points=plane([[100,100,700,100],[300,100,700,-100],[300,300,500,-100],[100,300,500,100]])
        cal['planes']['17']=points
        result=measure(points,[[200,200],[230,240]])
        self.assertAlmostEqual(result['dist'],50)
        self.assertFalse(result['outside'])
        self.assertTrue(measure(points,[[10,10]])['outside'])
        self.assertEqual(process(checker(),{'view':'bird'},cal).shape,(1000,1000,3))
        with self.assertRaises(ValueError):
            process(checker()[:400],{'view':'rect'},cal)
        with self.assertRaises(ValueError):
            plane([[0,0,0,0]]*4)

    def test_sessions(self):
        with TemporaryDirectory() as d:
            cam=SimpleNamespace(size='800x600',cv=Condition(),count=10,frame=cv.imencode('.jpg',checker())[1].tobytes(),last=monotonic())
            lab=Lab(d,Recorder(Path(d)/'runs'),[cam])
            lab.identity=lambda i:{'focus':[110,False]}
            lab.request(dict(op='sample',board=[6,9,20]))
            with self.assertRaises(ValueError):
                lab.request(dict(op='sample',board=[6,9,20]))
            lab.samples[lab.path(0)]=[dict(board=[6,9,20],points=p.tolist(),optics=lab.identity(0)) for p in samples()]
            lab.request(dict(op='fit'))
            for _ in range(100):
                if not lab.job:
                    break
                sleep(.05)
            for height in ['17','0']:
                lab.request(dict(op='map',plane=height,rows=[[0,0,400,0],[100,0,400,-100],[100,100,300,-100],[0,100,300,0]]))
                doc=yaml.safe_load(lab.path(0).with_suffix('.'+height+'mm.yaml').read_text())
                self.assertEqual(len(doc['points_mm']),4)
            self.assertAlmostEqual(lab.request(dict(op='measure',plane='17',points=[[10,10],[40,50]]))['dist'],50)
            self.assertEqual(set(lab.getcal(0)['planes']),{'0','17'})
            cam.size='640x480'
            self.assertFalse(lab.getcal(0))
            lab.running=False


if __name__=='__main__':
    unittest.main()
