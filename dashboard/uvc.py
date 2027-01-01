"""Query Windows UVC controls directly, without owning a capture graph."""
import ctypes as c
import uuid
from contextlib import contextmanager

P, L = c.c_void_p, c.c_long
ole = c.OleDLL("ole32")
DEVICES = [('2K USB Camera','vid_2bdf&pid_028a'),('RecordexUSA','vid_0bc8&pid_5880')]
GROUPS = {
    "C6E13370-30AC-11D0-A18C-00A0C9118956": {3:"zoom",4:"exposure",6:"focus"},
    "C6E13360-30AC-11D0-A18C-00A0C9118956": {
        0:"brightness",1:"contrast",2:"hue",3:"saturation",4:"sharpness",
        5:"gamma",7:"wb",8:"backlight",9:"gain",13:"powerline"},
}


def guid(value):
    return c.create_string_buffer(uuid.UUID(value).bytes_le)


def call(obj, index, *args):
    fn = c.cast(obj, c.POINTER(c.POINTER(P)))[0][index]
    return c.WINFUNCTYPE(L,P,*([P]*len(args)))(fn)(obj,*args)


@contextmanager
def camera(usb):
    ole.CoInitialize(None)
    dev, enum, ctx, cam = P(), P(), P(), P()
    try:
        ole.CoCreateInstance(guid("62BE5D10-60EB-11D0-BD3B-00A0C911CE86"),None,1,
                             guid("29840822-5B84-11D0-BD3B-00A0C911CE86"),c.byref(dev))
        ole.CreateBindCtx(0,c.byref(ctx))
        if call(dev,3,guid("860BB310-5D01-11D0-BD3B-00A0C911CE86"),c.byref(enum),0):
            raise ValueError("未发现摄像头")
        mon=P()
        while call(enum,3,1,c.byref(mon),None)==0:
            try:
                display=P()
                if call(mon,20,ctx,None,c.byref(display))<0:
                    continue
                desc=c.wstring_at(display).lower()
                c.windll.ole32.CoTaskMemFree(display)
                if usb not in desc:
                    continue
                if cam:
                    raise ValueError("同型号设备重复，无法安全区分")
                if call(mon,8,ctx,None,guid("56A86895-0AD4-11CE-B03A-0020AF0BA770"),c.byref(cam))<0:
                    raise ValueError("设备被占用或没有控制权限")
            finally:
                call(mon,2)
        if not cam:
            raise ValueError("未找到对应的 USB 摄像头")
        yield cam
    finally:
        for obj in (cam,enum,ctx,dev):
            if obj:
                call(obj,2)
        c.windll.ole32.CoUninitialize()


def controls(idx, writes=None):
    result, warnings = {}, []
    with camera(DEVICES[idx][1]) as cam:
        for iid, properties in GROUPS.items():
            ctl=P()
            if call(cam,0,guid(iid),c.byref(ctl))<0:
                continue
            try:
                for k,name in properties.items():
                    lo,hi,step,default,caps,value,flags=[L() for _ in range(7)]
                    if call(ctl,3,k,*map(c.byref,(lo,hi,step,default,caps)))<0:
                        continue
                    if call(ctl,5,k,c.byref(value),c.byref(flags))<0:
                        continue
                    stride=max(1,step.value)
                    if writes and (writes=='defaults' or name in writes):
                        if writes=='defaults':
                            v=default.value
                            f=1 if caps.value&1 else 2
                        else:
                            v=int(writes[name]['value'])
                            f=1 if writes[name]['auto'] else 2
                        if not (caps.value&f) or not lo.value<=v<=hi.value or (v-lo.value)%stride:
                            warnings.append(name+' 超出设备支持范围')
                        elif call(ctl,4,k,v,f)<0:
                            warnings.append(name+' 写入被拒绝')
                        elif call(ctl,5,k,c.byref(value),c.byref(flags))<0:
                            warnings.append(name+' 回读失败')
                            continue
                        elif not flags.value&f or (f==2 and value.value!=v):
                            warnings.append(name+' 回读不一致')
                    result[name]=dict(min=lo.value,max=hi.value,step=stride,default=default.value,
                                      caps=caps.value,value=value.value,auto=bool(flags.value&1))
            finally:
                call(ctl,2)
    if isinstance(writes,dict):
        warnings.extend(k+' 未开放' for k in writes if k not in result)
    return result,warnings
