"""Bounded recording, paired snapshots and timestamps. All disk writes opt in."""
from datetime import datetime
from pathlib import Path
import json
import shutil
from threading import Thread, Lock
from queue import Queue, Full
from time import monotonic
import cv2 as cv
from imaging import decode, process, quality


def stamp():
    return datetime.now().strftime('%Y%m%d_%H%M%S_%f')


def save_json(path,obj):
    tmp=path.with_suffix('.tmp')
    tmp.write_text(json.dumps(obj,ensure_ascii=False,indent=2,allow_nan=False),encoding='utf8')
    tmp.replace(path)


def frames(cameras,ids):
    pairs={}
    for i in ids:
        c=cameras[i]
        with c.cv:
            if not c.frame or monotonic()-c.last>2:
                raise ValueError(f"{i+1} 号相机未出图")
            pairs[i]=(c.count,c.last,c.frame)
    return pairs


def enough(path):
    if shutil.disk_usage(path).free<512*1024**2:
        raise ValueError("剩余空间不足 512 MB，已停止写入")


class Recorder:
    def __init__(self,root):
        self.root=Path(root)
        self.folder=None
        self.worker=None
        self.lock=Lock()
        self.stats=dict(active=False,folder='',pictures=0,video=[0,0],lost=0,error='',delta=None)
        self.ids=[]
        self.queue=None
        self.busy=False

    def begin(self,kind,cams,ids,meta,seconds,amount,filtered):
        if self.worker and self.worker.is_alive():
            raise ValueError("上一轮采集尚未结束")
        if kind not in ('burst','video','snap') or not .2<=seconds<=3600 or not 1<=amount<=5000:
            raise ValueError("采集参数超出范围")
        frames(cams,ids)
        self.root.mkdir(parents=True,exist_ok=True)
        enough(self.root)
        self.folder=self.root/(stamp()+'_'+kind)
        self.folder.mkdir()
        meta.update(start=datetime.now().isoformat(),kind=kind,ids=ids,interval=seconds,amount=amount,
                    filtered=filtered)
        save_json(self.folder/'experiment.json',meta)
        self.stats=dict(active=True,folder=self.folder.name,pictures=0,video=[0,0],lost=0,error='',delta=None,skipped=0,blur=0)
        self.ids=ids
        self.queue=Queue(48)
        self.busy=True
        self.kind=kind
        self.worker=Thread(target=self._run,args=(cams,meta),daemon=False)
        self.worker.start()

    def push(self,i,item):
        if self.busy and self.kind=='video' and i in self.ids:
            try:
                self.queue.put_nowait((i,item))
            except Full:
                self.stats['lost']+=1

    def stop(self):
        self.busy=False
        if self.worker and self.worker.is_alive():
            self.worker.join(timeout=3)

    def _run(self,cams,meta):
        writers={}
        try:
            with (self.folder/'frames.csv').open('w',encoding='utf8') as log:
                log.write('camera,sequence,host_monotonic_s,file,index\n')
                if self.kind=='video':
                    from queue import Empty
                    last_check=0
                    while self.busy or not self.queue.empty():
                        if monotonic()-last_check>1:
                            enough(self.root)
                            if self.busy:
                                frames(cams,self.ids)
                            last_check=monotonic()
                            log.flush()
                        try:
                            i,(number,t,raw)=self.queue.get(timeout=.2)
                        except Empty:
                            continue
                        img=decode(raw)
                        name=f'cam{i}.avi'
                        if i not in writers:
                            rate=meta['devices'][str(i)]['record_fps']
                            w=cv.VideoWriter(str(self.folder/name),cv.VideoWriter_fourcc(*'MJPG'),rate,img.shape[1::-1])
                            if not w.isOpened():
                                raise ValueError("视频编码器无法启动")
                            writers[i]=w
                        writers[i].write(img)
                        log.write(f"{i},{number},{t:.6f},{name},{self.stats['video'][i]}\n")
                        self.stats['video'][i]+=1
                else:
                    import time
                    due=monotonic()
                    previous={}
                    for j in range(meta['amount'] if self.kind=='burst' else 1):
                        while self.busy and monotonic()<due:
                            time.sleep(.04)
                        if not self.busy:
                            break
                        enough(self.root)
                        batch=frames(cams,self.ids)
                        times=[v[1] for v in batch.values()]
                        self.stats['delta']=round((max(times)-min(times))*1000,2)
                        due=monotonic()+meta['interval']
                        if self.kind=='burst' and meta.get('skip') and any(previous.get(i)==item[2] for i,item in batch.items()):
                            self.stats['skipped']+=1
                            continue
                        for i,(number,t,raw) in batch.items():
                            previous[i]=raw
                            name=f'{j:05}_cam{i}.jpg'
                            (self.folder/name).write_bytes(raw)
                            self.stats['pictures']+=1
                            log.write(f"{i},{number},{t:.6f},{name},{j}\n")
                            decoded=decode(raw)
                            q=quality(decoded)
                            q.pop('hist')
                            q['review']=q['sharp']<meta.get('sharp_min',0)
                            self.stats['blur']+=int(q['review'])
                            with (self.folder/'quality.jsonl').open('a',encoding='utf8') as f:
                                f.write(json.dumps(dict(name=name,delta_ms=self.stats['delta'],**q))+'\n')
                            if meta['filtered']:
                                img=process(decoded,meta['processing'],meta['devices'][str(i)]['calibration'])
                                ok,buf=cv.imencode('.png',img)
                                if ok:
                                    (self.folder/f'{j:05}_cam{i}_processed.png').write_bytes(buf.tobytes())
                        log.flush()
                        due=monotonic()+meta['interval']
        except Exception as exc:
            self.stats['error']=str(exc)[:240]
        finally:
            for w in writers.values():
                w.release()
            self.busy=False
            self.stats['active']=False
            try:
                save_json(self.folder/'summary.json',self.stats)
            except OSError:
                self.stats['error']="写入汇总失败，请检查磁盘"

    def extract(self,step):
        if self.stats['active'] or not self.folder or not 1<=step<=5000:
            raise ValueError("请先完成一次录像，设置正确的间隔")
        videos=list(self.folder.glob('cam?.avi'))
        if not videos:
            raise ValueError("最近一次采集没有视频")
        target=self.folder/('extracted_'+stamp())
        target.mkdir()
        count=0
        for path in videos:
            video=cv.VideoCapture(str(path))
            try:
                n=0
                while video.grab() and count<1000:
                    if n%step==0:
                        enough(target)
                        ok,img=video.retrieve()
                        if ok:
                            (target/f'{path.stem}_{n:07}.jpg').write_bytes(cv.imencode('.jpg',img)[1].tobytes())
                            count+=1
                    n+=1
            finally:
                video.release()
        return count
