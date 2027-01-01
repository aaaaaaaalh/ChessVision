"""Loopback-only preview for the two lab USB cameras. No recording until explicitly requested."""
from collections import deque
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from time import monotonic, sleep
from threading import Condition, Lock, Thread
import json
import secrets
import shutil
import subprocess
import sys
import webbrowser
import zlib
import traceback
import tempfile
import logging
import faulthandler
from logging.handlers import RotatingFileHandler
from threading import Event
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from lab import Lab
from capture import Recorder
from imaging import decode,quality
from uvc import DEVICES
import cv2 as cv
import numpy as np
cv.setNumThreads(2)
TEST='--synthetic' in sys.argv
TEMP=tempfile.TemporaryDirectory() if TEST else None

ROOT = Path(__file__).resolve().parent
FFMPEG = shutil.which('ffmpeg')
FLAGS = getattr(subprocess, 'CREATE_NO_WINDOW', 0)

MODES = {'std': ('1920x1080', [25,30]), 'fast': ('1920x1080', [30,30]),
         'lite': ('1280x720', [25,30]),'yuy': ('640x480',[30,30])}
BASE = '/' + secrets.token_urlsafe(24) + '/'
CONTROL = Lock()
last_visit = monotonic()
last_pulse = 0
owner = None
mode = 'std'
shutdown_requested=Event()
log=logging.getLogger('ChessVision')


def device_paths():
    if TEST:
        return {0:'fake',1:'fake'}
    result = subprocess.run([FFMPEG, '-hide_banner','-list_devices','true','-f','dshow','-i','dummy'],
                            capture_output=True, timeout=6, creationflags=FLAGS)
    lines = result.stderr.decode('utf-8','replace').splitlines()
    found = {}
    for i,(name,usb) in enumerate(DEVICES):
        paths = [b.split('Alternative name "',1)[-1].split('"')[0] for a,b in zip(lines,lines[1:])
                 if f'"{name}" (' in a and 'Alternative name "' in b and usb in b.lower()]
        if len(paths)==1:
            found[i] = paths[0]
    return found


class Camera:
    def __init__(self, index):
        self.i = index
        self.cv = Condition()
        self.proc = None
        self.note = '未启动'
        self.frame = None
        self.count = 0
        self.samples = deque(maxlen=120)
        self.last = 0
        self.rate = 0
        self.size = ''
        self.generation=0
        self.wanted=False
        self.retry=0
        self.q={}
        self.roi=None
        self.previous=None
        self.decoded=deque(maxlen=100)
        self.pending=None
        self.wake=Event()
        Thread(target=self.analyze,daemon=True).start()

    def analyze(self):
        while True:
            self.wake.wait()
            self.wake.clear()
            item=self.pending
            if item is None:
                continue
            gen,n,t,data=item
            try:
                frame=decode(data)
                chk=zlib.crc32(frame)
                with self.cv:
                    if gen!=self.generation:
                        continue
                    self.decoded.append((n,chk))
                if n%8==1 or not self.q:
                    q=quality(frame,self.roi)
                    gray=cv.resize(cv.cvtColor(frame,cv.COLOR_BGR2GRAY),(192,108))
                    prev=self.previous
                    q['motion']=round(float(cv.absdiff(prev,gray).mean()),2) if prev is not None else 0
                    if gen==self.generation:
                        self.q=q
                        self.previous=gray
            except Exception:
                self.q={}

    def publish(self,p,data):
        now=monotonic()
        with self.cv:
            if self.proc is not p:
                return
            self.frame,self.last,self.note=data,now,'采集中'
            self.count+=1
            self.samples.append((now,zlib.crc32(data)))
            self.pending=(self.generation,self.count,now,data)
            self.wake.set()
            rec.push(self.i,(self.count,now,data))
            self.cv.notify_all()

    def simulate(self,p):
        w,h=map(int,self.size.split('x'))
        while self.proc is p:
            img=np.full((h,w,3),220,np.uint8)
            cv.circle(img,(w//2,h//2),min(h,w)//5,(18,18,18),-1)
            cv.putText(img,str(self.count),(w//2-45,h//2),0,2,(0,0,230),4)
            self.publish(p,cv.imencode('.jpg',img)[1].tobytes())
            sleep(1/self.rate)


    def stop(self, reason='已停止'):
        with self.cv:
            p,self.proc = self.proc,None
            self.frame = None
            self.note = reason
            self.samples.clear()
            self.decoded.clear()
            self.q={}
            self.pending=self.previous=None
            self.generation+=1
            self.count=0
            self.roi=None
            self.cv.notify_all()
        if p and not TEST:
            if p.poll() is None:
                p.kill()
            try:
                p.wait(timeout=4)
            except subprocess.TimeoutExpired:
                log.warning("camera %d did not exit in 4s",self.i)

    def start(self, path):
        self.stop()
        if not path:
            self.note = '未找到唯一匹配的设备，请检查 USB 连接'
            return
        size, rates = MODES[mode]
        self.size, self.rate = size, rates[self.i]
        self.roi=None
        self.count=0
        self.last=monotonic()
        if TEST:
            self.proc=object()
            Thread(target=self.simulate,args=(self.proc,),daemon=True).start()
            return
        cmd = [FFMPEG,'-nostdin','-loglevel','error','-f','dshow','-rtbufsize','32M',
               '-video_size',size,'-framerate',str(self.rate),'-vcodec','mjpeg',
               '-i','video='+path,'-an','-c:v','copy','-flush_packets','1','-f','mpjpeg','pipe:1']
        if mode=='yuy':
            cmd[cmd.index('-vcodec'):cmd.index('-vcodec')+2]=['-pixel_format','yuyv422']
            cmd[cmd.index('copy'):cmd.index('copy')+1]=['mjpeg','-q:v','3']
        self.proc = p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=None if '--test' in sys.argv else subprocess.DEVNULL,
                                         stdin=subprocess.DEVNULL, creationflags=FLAGS)
        self.note, self.last, self.count = '正在连接', monotonic(), 0
        Thread(target=self.read, args=(p,), daemon=True).start()

    def read(self,p):
        try:
            with p.stdout as stream:
                while self.proc is p:
                    line = stream.readline(512)
                    if not line:
                        break
                    if not line.lower().startswith(b'content-length:'):
                        continue
                    length = int(line.split(b':')[1])
                    if not 0 < length <= 10_000_000 or stream.readline(8).strip():
                        break
                    data = stream.read(length)
                    if len(data)!=length or not data.startswith(b'\xff\xd8'):
                        break
                    self.publish(p,data)
        except (OSError,ValueError):
            pass
        finally:
            with self.cv:
                if self.proc is p:
                    self.note = '无视频信号，请检查占用、权限或连接后重试'
                    self.proc,self.frame = None,None
                    self.samples.clear()
                    self.q={}
                    self.decoded.clear()
                    self.pending=None
                    self.generation+=1
                    self.cv.notify_all()
            if p.poll() is None:
                p.kill()
            p.wait()

    def status(self):
        with self.cv:
            seq = list(self.samples)
            fps = changes = None
            if len(seq)>2:
                dt = max(0.001,seq[-1][0]-seq[0][0])
                fps = round((len(seq)-1)/dt,1)
                changes = round(sum(a[1]!=b[1] for a,b in zip(seq,seq[1:]))/dt,1)
            pairs=[a==b for (j,a),(k,b) in zip(self.decoded,list(self.decoded)[1:]) if j+1==k]
            dup=round(sum(pairs)*100/len(pairs),1) if pairs else None
            intervals=np.diff([a for a,b in seq])*1000
            p95=round(float(np.percentile(intervals,95)),1) if intervals.size else None
            worst=round(float(intervals.max()),1) if intervals.size else None
            return dict(q=self.q,gen=self.generation,dup=dup,checked=len(pairs),want=self.wanted,
                        age=round(1000*(monotonic()-self.last)) if self.frame else None,
                        p95=p95,worst=worst,active=self.proc is not None,ready=self.frame is not None,
                        note=self.note,count=self.count,rate=self.rate,size=self.size,
                        fps=fps,changes=changes)


cameras = [Camera(0), Camera(1)]


data_root=Path(TEMP.name) if TEST else ROOT.parent
rec=Recorder(data_root/'runs'/'camera_lab')
lab=Lab(data_root/'.local'/'camera_lab',rec,cameras)
if TEST:
    def fake(i):
        return {k:dict(min=0,max=255,value=110,caps=3,step=1,default=128,auto=False)
                for k in ('focus','brightness','wb','contrast')}
    lab.device=fake


def connect(ids):
    paths=device_paths()
    for i in ids:
        c=cameras[i]
        c.wanted=True
        c.retry=monotonic()+6
        lab.locked.pop(i,None)
        c.start(paths.get(i))
        if paths.get(i):
            with c.cv:
                c.cv.wait_for(lambda: c.proc is None or c.frame is not None,timeout=2.3)
        if not c.proc:
            c.note='等待设备，稍后自动重试'
        lab.log(DEVICES[i][0]+' · '+c.note)


def release(ids):
    if rec.stats['active'] and any(i in rec.ids for i in ids):
        rec.stop()
    for i in ids:
        c=cameras[i]
        c.wanted=False
        c.stop()
        lab.log(DEVICES[i][0]+' · 已释放')


class Handler(BaseHTTPRequestHandler):
    timeout=12

    def log_message(self,*args):
        pass

    def valid(self):
        return self.headers.get('Host')==address and self.path.startswith(BASE)

    def headers_for(self,typ,n=None):
        self.send_response(200)
        self.send_header('Content-Type',typ)
        self.send_header('Cache-Control','no-store, private')
        self.send_header('Referrer-Policy','no-referrer')
        self.send_header('X-Frame-Options','DENY')
        self.send_header('Cross-Origin-Resource-Policy','same-origin')
        self.send_header('Content-Security-Policy',"default-src 'self'; img-src 'self' data: blob:; style-src 'self' 'unsafe-inline'; script-src 'self' 'unsafe-inline'; frame-ancestors 'none'; base-uri 'none'")
        if n is not None:
            self.send_header('Content-Length',str(n))
        self.end_headers()

    def answer(self,obj):
        raw=json.dumps(obj).encode()
        self.headers_for('application/json',len(raw))
        self.wfile.write(raw)

    def do_GET(self):
        if not self.valid():
            return self.send_error(404)
        route=self.path[len(BASE):].split('?')[0]
        if route=='health':
            return self.answer({'app':'ChessVision','running':not shutdown_requested.is_set()})
        if route in ('','index.html','app.js','design.css','demo.html'):
            file=ROOT/(route or 'index.html')
            body=file.read_bytes()
            self.headers_for(('text/javascript' if route.endswith('.js') else 'text/css' if route.endswith('.css') else 'text/html')+'; charset=utf-8',len(body))
            self.wfile.write(body)
        elif route in ('feed/0','feed/1'):
            cam=cameras[int(route[-1])]
            p=cam.proc
            if not p:
                return self.send_error(409)
            self.connection.settimeout(3)
            self.headers_for('multipart/x-mixed-replace; boundary=cvframe')
            seen=-1
            try:
                while True:
                    with cam.cv:
                        cam.cv.wait_for(lambda: p is not cam.proc or (cam.frame and cam.count!=seen),timeout=3)
                        if p is not cam.proc:
                            break
                        if not cam.frame or cam.count==seen:
                            continue
                        seen,frame=cam.count,cam.frame
                    self.wfile.write(b'--cvframe\r\nContent-Type: image/jpeg\r\nContent-Length: %d\r\n\r\n'%len(frame)+frame+b'\r\n')
            except OSError:
                pass
        else:
            self.send_error(404)

    def do_POST(self):
        global last_pulse,last_visit,owner,mode
        if not self.valid() or self.path!=BASE+'api' or self.headers.get('Origin')!='http://'+address:
            return self.send_error(403)
        try:
            n=int(self.headers.get('Content-Length',0))
            if not 0<n<65536:
                raise ValueError
            msg=json.loads(self.rfile.read(n))
            key,op=msg['id'],msg['op']
            if not isinstance(key,str) or not key:
                raise ValueError
        except (ValueError,KeyError,TypeError):
            return self.send_error(400)
        with CONTROL:
            last_visit=monotonic()
            if not any(c.wanted for c in cameras):
                owner=None
            if owner and owner!=key:
                return self.answer(dict(code='occupied',error='另一窗口正在使用相机，请先在原窗口停止采集'))
            last_pulse=monotonic()
            try:
                ids=msg.get('ids',[0,1])
                if ids not in ([0],[1],[0,1]):
                    raise ValueError('请选择设备')
                if op=='quit':
                    if rec.stats['active'] or lab.job or any(c.wanted for c in cameras):
                        raise ValueError('请先结束录制和采集，并等待后台任务完成')
                    shutdown_requested.set()
                    return self.answer(dict(stopped=True))
                if op=='start':
                    if msg.get('mode') not in MODES:
                        raise ValueError('请核对档位')
                    if mode!=msg['mode'] and any(c.wanted for c in cameras):
                        raise ValueError('请先停止全部设备再切换档位')
                    owner=key
                    mode=msg['mode']
                    connect(ids)
                elif op=='stop':
                    release(ids)
                elif op=='scan':
                    return self.answer(dict(found=list(device_paths())))
                elif op=='roi':
                    c=cameras[int(msg['i'])]
                    c.roi=msg['roi']
                    c.q={}
                    return self.answer({})
                elif op!='pulse':
                    if TEST and op in ('write','defaults','restore','folder'):
                        raise ValueError("测试模式不操作硬件")
                    return self.answer(lab.request(msg))
                last_pulse=monotonic()
                result=dict(mode=mode,devices=[c.status() for c in cameras],test=TEST,**lab.status())
            except (OSError,KeyError,TypeError,IndexError,ValueError,cv.error,subprocess.SubprocessError) as exc:
                result=dict(error=str(exc)[:260] or '操作失败，请检查设备和输入')
            except Exception as exc:
                log.exception('request failed')
                result=dict(error='操作失败 · '+str(exc)[:120])
        try:
            self.answer(result)
        except OSError:
            pass


def maintenance():
    with CONTROL:
        now=monotonic()
        if now-last_pulse>12:
            if any(c.wanted for c in cameras):
                log.info('camera heartbeat timed out, releasing hardware only')
                release([0,1])
            return
        for c in cameras:
            if c.proc and now-c.last>6:
                c.stop('连接中断')
            if c.wanted and not c.proc:
                if rec.stats['active'] and c.i in rec.ids:
                    rec.stop()
                if now>c.retry:
                    try:
                        connect([c.i])
                    except (OSError,subprocess.SubprocessError):
                        c.retry=now+6


class LocalServer(ThreadingHTTPServer):
    request_queue_size=32
    allow_reuse_address=False

    def handle_error(self,request,client_address):
        if not isinstance(sys.exc_info()[1],(BrokenPipeError,ConnectionError,TimeoutError)):
            log.exception('HTTP handler failed')


def serve():
    global address,BASE
    temporary=TEST or '--test' in sys.argv
    if not temporary:
        from launch import endpoint, PORT
        BASE=endpoint()
        out=RotatingFileHandler(lab.root/'server.log',maxBytes=524288,backupCount=2,encoding='utf8')
        out.setFormatter(logging.Formatter('%(asctime)s %(levelname)s %(message)s'))
        log.addHandler(out)
        log.setLevel(logging.INFO)
        crash=(lab.root/'fault.log').open('a',encoding='utf8')
        faulthandler.enable(file=crash)
    server=LocalServer(('127.0.0.1',0 if temporary else PORT),Handler)
    address='127.0.0.1:'+str(server.server_port)
    url='http://'+address+BASE
    print(url,flush=True)
    server.timeout=.45
    if '--test' not in sys.argv and '--background' not in sys.argv:
        webbrowser.open(url)
    log.info('started on %s',address)
    try:
        while not shutdown_requested.is_set():
            server.handle_request()
            try:
                maintenance()
            except Exception:
                log.exception('camera maintenance failed')
    except KeyboardInterrupt:
        log.info('keyboard interrupt')
    except Exception:
        log.exception('service exited unexpectedly')
        raise
    finally:
        lab.running=False
        server.server_close()
        release([0,1])
        log.info('service stopped')


if __name__=='__main__':
    if not FFMPEG and not TEST:
        sys.exit('FFmpeg missing. Check PATH.')
    serve()
