from pathlib import Path
from collections import deque
from datetime import datetime
from time import monotonic
from threading import Thread
import base64
import copy
import json
import os
import shutil
import subprocess
import time
import cv2 as cv
import numpy as np
import psutil
import yaml
from capture import frames,save_json,stamp
from imaging import decode,process,quality,plane,intrinsics,corners,measure
from uvc import controls,DEVICES


def jpeg(img):
    return base64.b64encode(cv.imencode('.jpg',img,[cv.IMWRITE_JPEG_QUALITY,91])[1]).decode()


def read_json(path,empty):
    return json.loads(path.read_text(encoding='utf8')) if path.is_file() else empty


class Lab:
    def __init__(self,root,recorder,cams):
        self.root=Path(root)
        self.root.mkdir(parents=True,exist_ok=True)
        self.cams=cams
        self.rec=recorder
        self.samples={}
        self.history=deque(maxlen=60)
        self.gpu=None
        self.system={}
        self.running=True
        self.job=''
        self.locked={}
        self.last_snapshot={}
        self.profile=read_json(self.root/'last.json',{})
        Thread(target=self.monitor,daemon=True).start()

    def log(self,s):
        self.history.appendleft(datetime.now().strftime('%H:%M:%S')+'  '+s)

    def monitor(self):
        while self.running:
            free=shutil.disk_usage(self.root).free/2**30
            self.system=dict(cpu=psutil.cpu_percent(),ram=psutil.virtual_memory().percent,free=round(free,1),gpu=self.gpu)
            if shutil.which('nvidia-smi'):
                try:
                    p=subprocess.run(['nvidia-smi','--query-gpu=utilization.gpu,memory.used,temperature.gpu,power.draw',
                                      '--format=csv,noheader,nounits'],capture_output=True,timeout=3,creationflags=0x08000000)
                    self.gpu=p.stdout.decode().splitlines()[0].split(', ')
                except (IndexError,OSError,subprocess.SubprocessError):
                    self.gpu=None
            time.sleep(2)

    def path(self,i):
        c=self.cams[i]
        if not c.size:
            raise ValueError("请先连接相机")
        return self.root/(DEVICES[i][1]+'_'+c.size+'.json')

    def getcal(self,i):
        return read_json(self.path(i),{})

    def profile_file(self,k):
        if k not in ('static','move','match','data'):
            raise ValueError('配置名无效')
        return self.root/(k+'.json')

    def device(self,i):
        cfg,warning=controls(i)
        if not cfg:
            time.sleep(.18)
            cfg,warning=controls(i)
        if not cfg:
            raise ValueError('未读取到相机控制参数，请重试')
        return cfg

    def identity(self,i):
        cfg=self.device(i)
        return {k:[cfg[k]['value'],cfg[k]['auto']] for k in ('focus','zoom') if k in cfg}

    def meta(self,ids,m):
        info={}
        for i in ids:
            c=self.cams[i]
            try:
                settings=self.device(i)
            except (ValueError,OSError):
                settings=None
            rate=c.status()['fps']
            info[str(i)]=dict(name=DEVICES[i][0],usb=DEVICES[i][1],size=c.size,rate=c.rate,
                               record_fps=rate if rate and 3<=rate<=65 else c.rate,controls=settings,
                               calibration=self.getcal(i))
        return dict(devices=info,processing=m.get('options',{}),front=int(m.get('front',0)),
                    skip=bool(m.get('skip')),sharp_min=float(m.get('sharp_min',0)),
                    label=str(m.get('label',''))[:80],format=m.get('mode'))

    def status(self):
        return dict(sys=self.system,rec=self.rec.stats,events=list(self.history),job=self.job,
                    saved=self.profile,profiles=[k for k in ('static','move','match','data') if self.profile_file(k).exists()])

    def run_job(self,title,fn):
        if self.job:
            raise ValueError('上一个任务还在运行')
        self.job=title
        def run():
            try:
                self.log(fn())
            except Exception as exc:
                self.log('失败 · '+str(exc)[:180])
            finally:
                self.job=''
        Thread(target=run,daemon=True).start()

    def request(self,m):
        op=m['op']
        i=int(m.get('i',0))
        if i not in (0,1):
            raise ValueError("设备错误")
        ids=m.get('ids',[i])
        if ids not in ([0],[1],[0,1]):
            raise ValueError('采集设备选择无效')
        c=self.cams[i]
        if op=='folder':
            self.rec.root.mkdir(parents=True,exist_ok=True)
            os.startfile(self.rec.root)
            return {}
        if op=='endrec':
            self.rec.stop()
            self.log("采集已结束")
            return {}
        if op=='extract':
            self.run_job('正在抽帧',lambda:f"已导出 {self.rec.extract(int(m['step']))} 张图片")
            return {}
        if op=='profileRead':
            return dict(profile=read_json(self.profile_file(m['slot']),None))
        if op=='profileSave':
            cfg={str(j):self.device(j) for j in ids}
            prof=dict(controls=cfg,front=int(m['front']),mode=m['mode'],options=m['options'],
                      usb=[d[1] for d in DEVICES],slot=m['slot'])
            save_json(self.profile_file(m['slot']),prof)
            self.profile={k:prof[k] for k in ('front','mode','options','slot')}
            save_json(self.root/'last.json',self.profile)
            self.log('已保存配置及设备参数')
            return {}
        if op=='record':
            if self.job or self.rec.stats['active']:
                raise ValueError("正在执行其他采集任务")
            meta=self.meta(ids,m)
            if m['filtered'] and meta['processing']['view'] in ('rect','bird'):
                for j in ids:
                    cal=meta['devices'][str(j)]['calibration']
                    if not cal or cal['optics']!=self.identity(j):
                        raise ValueError('请先完成当前档位的标定并核对焦点')
                    if meta['processing']['view']=='bird' and meta['processing']['plane'] not in cal['planes']:
                        raise ValueError('请先标定所选平面')
            self.rec.begin(m['kind'],self.cams,ids,meta,float(m['interval']),int(m['amount']),m['filtered'])
            self.log("开始采集 · "+self.rec.folder.name)
            return {}
        if op in ('controls','write','defaults','restore'):
            if op=='controls':
                return dict(cfg=self.device(i),warnings=[])
            if self.rec.stats['active']:
                raise ValueError("采集中，请先停止采集再修改参数")
            if op=='restore':
                profile=read_json(self.profile_file(m['slot']),{})
                if profile.get('usb')!=[d[1] for d in DEVICES] or str(i) not in profile['controls']:
                    raise ValueError('此配置未保存当前相机的参数')
                writes={k:v for k,v in profile['controls'][str(i)].items() if v['caps']}
            else:
                writes='defaults' if op=='defaults' else m['writes']
            cfg,warnings=controls(i,writes)
            if not cfg:
                raise ValueError('无法回读，未确认设置')
            if writes=='defaults' or {'zoom','focus'} & writes.keys():
                self.locked.pop(i,None)
            self.log(DEVICES[i][0]+' · '+('；'.join(warnings) or '设置已回读'))
            return dict(cfg=cfg,warnings=warnings)
        if op=='calstate':
            path=self.path(i)
            cal=self.getcal(i)
            return dict(cal=cal,samples=len(self.samples.get(path,[])),path=str(path))
        if op in ('calundo','calclear'):
            store=self.samples.setdefault(self.path(i),[])
            if store:
                store.clear() if op=='calclear' else store.pop()
            return dict(samples=len(store))
        if op=='measure':
            mapping=self.getcal(i).get('planes',{}).get(m['plane'])
            if not mapping:
                raise ValueError('请先录入控制点并保存所选平面')
            return measure(mapping,m['points'])
        if op=='fit':
            if self.job:
                raise ValueError("请等待求解结束")
            path=self.path(i)
            store=copy.deepcopy(self.samples.get(path,[]))
            if len(store)<8:
                raise ValueError('至少需要 8 组不同姿态')
            observed=self.identity(i)
            if any(s['optics']!=observed for s in store):
                raise ValueError("焦点或变焦已改变，请重新采集")
            size=list(map(int,c.size.split('x')))
            def fit():
                cal=intrinsics([s['points'] for s in store],store[0]['board'],size)
                cal['optics']=observed
                if path.exists():
                    shutil.copy2(path,path.with_suffix('.'+stamp()+'.bak'))
                save_json(path,cal)
                for key in ('17','0'):
                    old=path.with_suffix('.'+key+'mm.yaml')
                    if old.exists():
                        old.rename(old.with_suffix('.'+stamp()+'.yaml.bak'))
                return f"内参已保存 · RMS {cal['rms']} px，需重建平面"
            self.run_job('正在计算相机内参',fit)
            return {}
        if op=='map':
            if self.job:
                raise ValueError("请等待内参求解完成")
            cal=self.getcal(i)
            key=m['plane']
            if key not in ('0','17') or not cal:
                raise ValueError("先完成内参标定")
            if self.identity(i)!=cal['optics']:
                raise ValueError("焦点或变焦与标定不匹配")
            mapping=plane(m['rows'])
            cal['planes'][key]=mapping
            path=self.path(i)
            export={k:cal[k] for k in ('size','camera_matrix','distortion')}
            export.update(pixels=mapping['pixels'],points_mm=mapping['points_mm'])
            path.with_suffix('.'+key+'mm.yaml').write_text(yaml.safe_dump(export),encoding='utf8')
            save_json(path,cal)
            return mapping
        if op=='sample':
            if self.job:
                raise ValueError("请等待求解完成")
            n,t,raw=frames(self.cams,[i])[i]
            img=decode(raw)
            path=self.path(i)
            board=list(map(int,m['board']))
            pts=corners(img,board)
            store=self.samples.setdefault(path,[])
            optics=self.identity(i)
            if optics.get('focus',[0,False])[1]:
                raise ValueError("请先在相机调参页锁定对焦")
            if store and (board!=store[0]['board'] or store[0]['optics']!=optics):
                raise ValueError('棋盘规格或焦点改变，请清空旧样本')
            if len(store)>=40 or any(np.mean(np.linalg.norm(pts-s['points'],axis=1))<15 for s in store):
                raise ValueError("姿态重复或已满 40 张，请改变角度和位置")
            pics=self.root/'boards'/path.stem
            pics.mkdir(parents=True,exist_ok=True)
            (pics/(stamp()+'.jpg')).write_bytes(raw)
            store.append(dict(board=board,points=pts.tolist(),optics=optics))
            return dict(points=pts.tolist(),samples=len(store),image=jpeg(img))
        if op=='process':
            options=m['options']
            cal=self.getcal(i) if options['view'] in ('rect','bird') else None
            if cal and i not in self.locked:
                if self.identity(i)!=cal['optics']:
                    raise ValueError('焦点或变焦已变，请恢复参数或重新标定')
                self.locked[i]=True
            n,t,raw=frames(self.cams,[i])[i]
            img=decode(raw)
            processed=process(img,options,cal)
            result=dict(image=jpeg(processed),seq=n)
            if m.get('compare'):
                result['original']=base64.b64encode(raw).decode()
            return result
        raise ValueError('未知操作')
