"""Pure image operations; screen coordinates are always native pixels."""
import cv2 as cv
import numpy as np
from vision.localization import calibrate, pixel_to_robot


def decode(raw):
    frame=cv.imdecode(np.frombuffer(raw,np.uint8),cv.IMREAD_COLOR)
    if frame is None:
        raise ValueError("无效图像")
    return frame


def quality(frame,roi=None):
    if roi:
        x,y,w,h=map(int,roi)
        frame=frame[max(y,0):y+h,max(x,0):x+w]
    if not frame.size:
        raise ValueError("选区为空")
    gray=cv.cvtColor(frame,cv.COLOR_BGR2GRAY)
    hist=[cv.calcHist([frame],[ch],None,[64],[0,256]).ravel().astype(int).tolist() for ch in (2,1,0)]
    return dict(mean=round(float(gray.mean()),1),contrast=round(float(gray.std()),1),
                sharp=round(cv.Laplacian(gray,cv.CV_32F).var().item(),1),
                low=round(float((gray<6).mean()*100),2),high=round(float((gray>249).mean()*100),2),
                hist=hist)


def corners(frame,board):
    nx,ny,length=board
    if not (3<=nx<=18 and 3<=ny<=18 and 1<=length<=150):
        raise ValueError("请核对内角点数和格长")
    gray=cv.cvtColor(frame,cv.COLOR_BGR2GRAY)
    scale=min(1,1100/gray.shape[1])
    small=cv.resize(gray,None,fx=scale,fy=scale,interpolation=cv.INTER_AREA)
    ok,pts=cv.findChessboardCornersSB(small,(nx,ny))
    if not ok:
        raise ValueError("未找到完整棋盘，检查内角点数、边缘留白和对焦")
    pts=cv.cornerSubPix(gray,pts/scale,(5,5),(-1,-1),(cv.TERM_CRITERIA_EPS|cv.TERM_CRITERIA_COUNT,30,.01))
    if cv.contourArea(cv.convexHull(pts))<gray.size*.012:
        raise ValueError("棋盘占比过小，请靠近后再采集")
    return pts.reshape(-1,2)


def intrinsics(samples,board,size):
    nx,ny,length=board
    if len(samples)<8:
        raise ValueError("至少采集 8 组不同位置、倾角的角点，建议 15 至 25 组")
    grid=np.zeros((nx*ny,3),np.float32)
    grid[:,:2]=np.mgrid[0:nx,0:ny].T.reshape(-1,2)*length
    pts=[np.array(row,np.float32).reshape(-1,1,2) for row in samples]
    rms,K,D,r,t=cv.calibrateCamera([grid]*len(pts),pts,tuple(size),None,None)
    if not np.isfinite(rms) or not np.isfinite(K).all() or not np.isfinite(D).all():
        raise ValueError("求解失败，请增加不同朝向的样本")
    errors=[]
    for p,rv,tv in zip(pts,r,t):
        projection=cv.projectPoints(grid,rv,tv,K,D)[0]
        errors.append(round(float(np.sqrt(np.mean(np.sum((projection-p)**2,axis=2)))),3))
    return dict(size=size,camera_matrix=K.tolist(),distortion=D.ravel().tolist(),
                rms=round(float(rms),4),errors=errors,board=board,planes={})


def plane(rows):
    values=np.asarray(rows,dtype=float)
    if values.ndim!=2 or values.shape[1]!=4 or len(rows)<4 or not np.isfinite(values).all():
        raise ValueError("至少四对有效控制点")
    H,res=calibrate(values[:,:2],values[:,2:])
    return dict(pixels=values[:,:2].tolist(),points_mm=values[:,2:].tolist(),H=H,residual=round(res,3))


def measure(mapping,points):
    coords=[pixel_to_robot(*p,mapping['H']) for p in points]
    hull=cv.convexHull(np.asarray(mapping['pixels'],np.float32))
    outside=any(cv.pointPolygonTest(hull,tuple(map(float,p)),False)<0 for p in points)
    return dict(xy=coords,dist=float(np.linalg.norm(np.subtract(*coords))) if len(coords)==2 else None,
                outside=outside)


def process(frame,options,cal=None):
    mode=options.get('view','raw')
    if mode=='raw':
        return frame
    if mode in ('rect','bird'):
        if not cal or list(frame.shape[1::-1])!=cal['size']:
            raise ValueError("当前设备和分辨率尚未完成内参标定")
        corrected=cv.undistort(frame,np.array(cal['camera_matrix']),np.array(cal['distortion']))
        if mode=='rect':
            return corrected
        m=cal['planes'].get(options.get('plane','17'))
        if not m:
            raise ValueError("请先标定所选平面")
        # 3 m square, 3 mm/px. Robot +X up, +Y left.
        A=np.array([[0,-1/3,500],[-1/3,0,500],[0,0,1]])
        image=cv.warpPerspective(corrected,A@np.array(m['H']),(1000,1000))
        for k in range(0,1000,100):
            cv.line(image,(k,0),(k,999),(90,120,120))
            cv.line(image,(0,k),(999,k),(90,120,120))
        cv.drawMarker(image,(500,500),(0,200,255),cv.MARKER_CROSS,40,3)
        return image
    gray=cv.cvtColor(frame,cv.COLOR_BGR2GRAY)
    if mode=='gray':
        return gray
    if mode=='binary':
        return cv.threshold(gray,int(options.get('th',120)),255,cv.THRESH_BINARY)[1]
    if mode=='edges':
        return cv.Canny(gray,int(options.get('lo',60)),int(options.get('hi',150)))
    hsv=cv.cvtColor(frame,cv.COLOR_BGR2HSV)
    if mode=='hsv':
        return cv.cvtColor(hsv,cv.COLOR_RGB2BGR)
    if mode=='white':
        return cv.inRange(hsv,(0,0,155),(179,75,255))
    if mode=='black':
        return cv.inRange(hsv,(0,0,0),(179,255,80))
    a,b,d,e,f,g,j,k=map(int,options.get('bands',[0,12,165,179,80,255,50,255]))
    mask=cv.inRange(hsv,(a,f,j),(b,g,k))
    if options.get('dual',True):
        mask=cv.bitwise_or(mask,cv.inRange(hsv,(d,f,j),(e,g,k)))
    if mode=='contour':
        contours,_=cv.findContours(mask,cv.RETR_EXTERNAL,cv.CHAIN_APPROX_SIMPLE)
        return cv.drawContours(frame.copy(),[p for p in contours if cv.contourArea(p)>30],-1,(0,255,100),2)
    return mask
