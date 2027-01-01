'use strict';
const $=id=>document.getElementById(id), key=crypto.randomUUID();
const names=['2K USB Camera','RecordexUSA'], ids=[0,1], colors=['#62dfbd','#75afff','#ffbc79'];
const pages=[
 ['双摄总览','同时预览两路视频。档位帧率依次对应 2K USB Camera、RecordexUSA。'],
 ['相机调参','拖动滑块后松开即写入并回读。框选画面可分析局部画质。'],
 ['图像处理','点击原图取色，拖动框选局部。处理结果独立于原图采集。'],
 ['标定测距','按相机与分辨率隔离标定。车体向前为 +X，向左为 +Y，距离单位 mm。'],
 ['数据采集','仅在主动采集后写入本机，默认保存原图，不录音。'],
 ['系统设置','管理设备绑定、实验配置、运行记录。']
];
let current=0,cam=0,front=0,last=null,busy=false,pending=false,session=0,job='',ctrl={},slot='static',timer,stale=false;
let options={view:'mask',bands:[0,12,165,179,80,255,50,255],dual:true,lo:60,hi:150,th:120,plane:'17'};
const trend=[[],[]],roi=[null,null],pic=document.createElement('canvas');
const flip=[false,false],rotate=[0,0];
let hold=false,marks=[],pairs=[],planeKey='17',cal={},calmode='board',solving=false,autoSample=false,board=[6,9,20];
const esc=v=>String(v??'').replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;');
const put=(id,s)=>{if($(id))$(id).textContent=s};
const field=(id,value,min,max,step=1)=>'<input type="number" id="'+id+'" value="'+value+'" min="'+min+'" max="'+max+'" step="'+step+'">';
const opts=(o,v)=>Object.entries(o).map(([k,t])=>'<option value="'+k+'" '+(String(v)===k?'selected':'')+'>'+t+'</option>').join('');
const metrics=o=>'<div class="metrics">'+Object.entries(o).map(([k,v])=>'<div><small>'+k+'</small><strong>'+esc(v??'—')+'</strong></div>').join('')+'</div>';
const button=(id,text,cls='')=>'<button id="'+id+'" class="'+cls+'">'+text+'</button>';
const bind=(id,fn)=>{$(id).onclick=()=>Promise.resolve().then(fn).catch(fail)};
const plot=id=>'<canvas class="plot" id="'+id+'" width="620" height="110"></canvas>';
function note(msg,error=false){clearTimeout(timer);put('toast',msg);$('toast').className=error?'error':'';$('toast').hidden=false;timer=setTimeout(()=>$('toast').hidden=true,error?6000:3000)}
let closed=false,offlineCount=0,nextTry=0;
function fail(e){note(e.message||String(e),true)}
async function api(op,p={}){
 const signal=AbortSignal.timeout(op==='pulse'?7000:25000);
 let resp;
 try{
  resp=await fetch('api',{method:'POST',body:JSON.stringify({id:key,i:cam,op,...p}),cache:'no-store',signal});
 }catch(e){
  throw Error(signal.aborted?'本机响应超时，请稍候':'未连接到本机服务，请运行 Start-USB.cmd');
 }
 if(!resp.ok)throw Error('本机服务返回 HTTP '+resp.status+'，请从启动文件打开新版页面');
 const result=await resp.json();
 if(result.error)throw Object.assign(Error(result.error),{code:result.code});
 return result;
}
function view(i,overlay=false){
 return '<div class="view" id="box'+i+'"><small id="hint'+i+'">等候设备连接</small><img id="img'+i+'" alt="预览">'+(overlay?'<canvas id="layer"></canvas>':'')+'</div>';
}
function chart(id,sets,cap){
 const canvas=$(id);if(!canvas)return;
 const c=canvas.getContext('2d'),w=canvas.width,h=canvas.height;
 c.clearRect(0,0,w,h);c.lineWidth=1;c.strokeStyle='#233448';
 for(let i=1;i<4;i++)c.strokeRect(0,i*h/4,w,0);
 sets.forEach((arr,k)=>{c.beginPath();c.lineWidth=2;c.strokeStyle=colors[k];
 arr.forEach((v,i)=>c.lineTo(i*(w-1)/Math.max(1,arr.length-1),h-3-(h-6)*Math.min(v/cap,1)));c.stroke()});
}
function streams(){
 for(const i of ids){
  const img=$('img'+i), d=last.devices[i];
  if(!img)continue;
  put('hint'+i,d.note);
  if(!d.ready){
  if(img.hasAttribute('src'))img.removeAttribute('src');
   delete img.dataset.token;
  }else if(img.dataset.token!==String(d.gen)){
   img.dataset.token=d.gen;
   img.onerror=()=>{img.removeAttribute('src');delete img.dataset.token};
   img.src='feed/'+i+'?t='+Date.now();
   const size=d.size.split('x');
   $('box'+i).style.aspectRatio=size.join('/');
   if(current===0)orient(i);
   if($('layer') && i===cam){$('layer').width=+size[0];$('layer').height=+size[1];drawMarks()}
  }
 }
}
function update(s){
 if(!last && s.saved?.slot){
  front=s.saved.front;slot=s.saved.slot;options=s.saved.options;planeKey=options.plane;
  if(current===0)overview();
  if($('mode').querySelector('option[value="'+s.saved.mode+'"]'))$('mode').value=s.saved.mode;
 }
 const reset=last&&s.devices[cam].gen!==last.devices[cam].gen;
 last=s;
 if(reset&&current===3){render();return}
 if(reset&&current===2){$('proc').removeAttribute('src');$('crop').hidden=true}
 if(reset&&current===1){$('crop').hidden=true}
 if(reset)roi[cam]=null;
 const connected=s.devices.filter(d=>d.ready).length,used=s.devices.some(d=>d.want),r=s.rec;
 put('status',(s.test?'模拟测试':'本机服务')+'　·　'+connected+' / 2 路在线');
 $('mode').disabled=used||busy;
 $('both').disabled=busy||s.devices.every(d=>d.want);
 $('stop').disabled=!used||busy;
 $('banner').textContent=r.error?'采集停止 · '+r.error:r.active?'采集中 · '+r.folder+'　请在数据采集页结束，或全部停止。':s.job||'';
 const sys=s.sys, gpu=sys.gpu;
 $('system').innerHTML=['本机运行 · V1.0','CPU '+(sys.cpu??'—')+'%','内存 '+(sys.ram??'—')+'%',gpu?'GPU '+esc(gpu[0])+'% · '+esc(gpu[1])+' MiB · '+esc(gpu[2])+' °C · '+esc(gpu[3])+' W':'GPU 暂无数据','剩余 '+(sys.free??'—')+' GB'].map(t=>'<span>'+t+'</span>').join('');
 streams();
 s.devices.forEach((d,i)=>{
  if(d.ready){
   trend[i].push([d.fps||0,d.q.mean||0,d.q.sharp||0]);
   if(trend[i].length>80)trend[i].shift();
  }
  if($('stats'+i)){
   const effective=d.fps!=null&&d.dup!=null?(d.fps*(1-d.dup/100)).toFixed(1):null;
   $('stats'+i).innerHTML=metrics({'接收 FPS':d.fps,'估计更新 / 秒':effective,'相邻重复 %':d.dup,'P95 间隔 ms':d.p95,'最大间隔 ms':d.worst,'帧龄 ms':d.age});
   put('flag'+i,d.note);
   put('detail'+i,d.ready?d.size+' · 已收 '+d.count+' 帧 · 校验 '+d.checked+' 对':'USB '+(i?'0BC8 : 5880':'2BDF : 028A'));
   const low=d.ready&&d.count>40&&d.fps<.85*d.rate;
   $('flag'+i).className=low||d.want&&!d.ready?'warn':'pill';
   if(low)put('flag'+i,'实测低于请求值');
   $('link'+i).disabled=busy;
   put('link'+i,d.want?'停止':'连接');
   $('full'+i).disabled=!d.ready;
   $('freeze'+i).disabled=!d.ready;
   chart('plot'+i,[trend[i].map(v=>v[0])],36);
   if(!d.ready&&$('still'+i)){$('still'+i).remove();put('freeze'+i,'定格')}
  }
 });
 if(current===1)quality();
 if(current===4)recStats();
 if(current===5){
   $('log').innerHTML=s.events.map(x=>'<div>'+esc(x)+'</div>').join('')||'暂无操作';
   put('slots',s.profiles.map(k=>slots[k]).join('、')||'暂无配置');
 }
 if(job&&!s.job){
  note(s.events[0]||'任务结束');if(current===3)calState().catch(fail);
 }
 job=s.job;
}
async function pulse(){
 if(busy||pending||closed||Date.now()<nextTry)return;
 pending=true;
 try{
  const s=await api('pulse');
  if(busy||closed)return;
  if(stale){
   for(const i of ids){const img=$('img'+i);if(img)delete img.dataset.token}
   note('本机服务已恢复，请核对采集状态');
  }
  stale=false;offlineCount=0;nextTry=0;
  $('work').inert=false;$('status').classList.remove('warn');
  update(s);
 }catch(e){
  if(closed||busy)return;
  const occupied=e.code==='occupied';
  if(!stale)fail(e);
  stale=true;offlineCount++;
  nextTry=Date.now()+(occupied?1500:Math.min(6000,750*offlineCount));
  put('status',occupied?'另一窗口正在采集':'本机连接中断 · 自动重试中');
  $('status').classList.add('warn');
  put('banner',occupied?e.message:'请检查本机服务。若已退出，双击 Start-USB.cmd；当前页面会自动重试。');
  $('work').inert=true;$('both').disabled=true;$('stop').disabled=true;
  if(offlineCount>=2){
   for(const img of document.querySelectorAll('.view img'))img.removeAttribute('src');
  }
 }
 finally{pending=false}
}
async function connection(op,which){
 if(busy)return;
 busy=true;
 $('both').disabled=true;$('stop').disabled=true;
 put('status',op==='start'?'正在连接 USB 设备…':'正在释放…');
 try{
  const s=await api(op,{ids:which,mode:$('mode').value});
  which.forEach(i=>{trend[i]=[];roi[i]=null});
  busy=false;update(s);
  if(current===1&&op==='start')await readControls();
 }finally{busy=false}
}
function orient(i){
 const img=$('img'+i);
 const size=last.devices[i].size.split('x');
 const scale=rotate[i]%180&&size.length===2?Number(size[1])/Number(size[0]):1;
 img.style.transform='scaleX('+(flip[i]?-1:1)+') rotate('+rotate[i]+'deg) scale('+scale+')';
 if($('still'+i))$('still'+i).style.transform=img.style.transform;
 put('flip'+i,flip[i]?'取消镜像':'镜像');
}
function overview(){
 $('work').innerHTML='<div class="grid">'+[front,1-front].map(i=>`<section class="panel">
 <div class="row between"><h2><em>${i===front?'前摄':'后摄'}</em>　${names[i]}</h2><span id="flag${i}"></span></div>
 ${view(i)}
 <div class="row mini between"><small id="detail${i}"></small><div class="row">${button('link'+i,'连接')}${button('freeze'+i,'定格')}${button('flip'+i,'镜像')}${button('rotate'+i,'旋转')}${button('full'+i,'全屏')}</div></div>
 <div id="stats${i}"></div><small>接收帧率　·　最近 80 次采样　/　0–36 FPS</small>${plot('plot'+i)}</section>`).join('')+'</div>'+
 '<div class="row wide between"><small>镜像与旋转仅用于总览。重复率按已解码的相邻帧统计。帧龄不含曝光和显示耗时。</small>'+button('swap','交换前后')+'</div>';
 bind('swap',()=>{front=1-front;render()});
 for(const i of ids){
  bind('flip'+i,()=>{flip[i]=!flip[i];orient(i)});
  bind('rotate'+i,()=>{rotate[i]=(rotate[i]+90)%360;orient(i)});
  bind('link'+i,()=>connection(last.devices[i].want?'stop':'start',[i]));
  bind('full'+i,()=>$('box'+i).requestFullscreen());
  $('box'+i).ondblclick=()=>$('box'+i).requestFullscreen();
  bind('freeze'+i,()=>{
   const old=$('still'+i);
   if(old){old.remove();put('freeze'+i,'定格');return}
   const cv=document.createElement('canvas'),img=$('img'+i);
   cv.width=img.naturalWidth;cv.height=img.naturalHeight;cv.id='still'+i;
   cv.getContext('2d').drawImage(img,0,0);
   $('box'+i).append(cv);orient(i);put('freeze'+i,'继续预览');
  });
 }
}
const controls={exposure:'曝光',focus:'焦点',gain:'增益',wb:'白平衡',brightness:'亮度',contrast:'对比度',saturation:'饱和度',sharpness:'锐度',powerline:'防频闪',zoom:'变焦',hue:'色相',gamma:'伽马',backlight:'逆光补偿'};
function quality(){
 const q=last.devices[cam].q;
 $('quality').innerHTML=metrics({'平均亮度':q.mean,'清晰度':q.sharp,'对比度':q.contrast,'过曝 %':q.high,'欠曝 %':q.low,'帧间灰度差':q.motion});
 if(q.hist)chart('hist',q.hist,Math.max(...q.hist.flat(),1));
 chart('bright',[trend[cam].map(v=>v[1])],255);
 chart('clarity',[trend[cam].map(v=>v[2])],Math.max(1,...trend[cam].map(v=>v[2])));
}
function drawControls(cfg){
 ctrl=cfg;
 $('controls').innerHTML=Object.entries(controls).map(([k,t])=>{
  const d=cfg[k];
  if(!d||!d.caps)return '<div class="row between hint"><span>'+t+'</span><span>设备未开放</span></div>';
  return `<div class="control"><span>${t}</span><input type="range" aria-label="${t}" id="s${k}" min="${d.min}" max="${d.max}" value="${d.value}" step="${d.step}" ${d.auto||!(d.caps&2)?'disabled':''}>
    ${field('n'+k,d.value,d.min,d.max,d.step)}
    ${(d.caps&1)?'<label><input type="checkbox" id="a'+k+'" '+(d.auto?'checked':'')+'>自动</label>':'<small>手动</small>'}</div>`;
 }).join('');
 for(const k in cfg){
  if(!$('s'+k))continue;
  const slider=$('s'+k),num=$('n'+k),auto=$('a'+k);
  num.disabled=slider.disabled;
  slider.oninput=()=>num.value=slider.value;
  num.oninput=()=>slider.value=num.value;
  const write=()=>readControls('write',{writes:{[k]:{value:+slider.value,auto:auto?.checked||false}}}).catch(fail);
  slider.onchange=num.onchange=write;if(auto)auto.onchange=write;
 }
}
async function readControls(op='controls',data={}){
 const before=session;
 const r=await api(op,data);
 if(session!==before)return;
 drawControls(r.cfg);
 put('ctrlNote',r.warnings.join('；')||'驱动已回读 · 数值使用设备原生单位');
}
function tune(){
 $('work').innerHTML=`<div class="split"><section class="panel"><div class="row between"><h2>${names[cam]}</h2>${button('resetROI','清除选区','compact')}</div>
 ${view(cam,true)}<div id="quality"></div><canvas id="crop" hidden></canvas>
 <div class="pair"><div><small>亮度 · 0–255</small>${plot('bright')}</div><div><small>清晰度 · 相对值</small>${plot('clarity')}</div></div>
 <small>RGB 直方图 · 64 档　绿线 R / 蓝线 G / 橙线 B</small>${plot('hist')}
 <small>清晰度为拉普拉斯方差。移动目标时对比相同选区，结合帧间灰度差观察拖影。</small>
 </section><section class="panel"><div class="row between"><h2>设备控制</h2>${button('refresh','重新读取','compact')}</div>
 <p id="ctrlNote">查询驱动中…</p><div id="controls"></div>
 <div class="row line">${button('defaults','恢复驱动默认')}${button('profiles','管理配置')}</div>
 <p>先对焦，再取消自动对焦以锁定焦点。调整焦点或变焦后，请复核标定。预览中仅修改选中的设备。</p></section></div>`;
 bind('refresh',()=>readControls());
 bind('defaults',()=>{if(confirm('将当前设备恢复到驱动默认值？'))return readControls('defaults')});
 bind('profiles',()=>go(5));
 readControls().catch(e=>{put('ctrlNote',e.message);fail(e)});
 attachROI();
}
function nativePos(e,canvas){
 const b=canvas.getBoundingClientRect();
 return [Math.min(canvas.width-1,Math.max(0,Math.round((e.clientX-b.left)*canvas.width/b.width))),
 Math.min(canvas.height-1,Math.max(0,Math.round((e.clientY-b.top)*canvas.height/b.height)))];
}
function drawMarks(){
 const cv=$('layer');if(!cv)return;
 const ctx=cv.getContext('2d');ctx.clearRect(0,0,cv.width,cv.height);
 ctx.lineWidth=3;ctx.strokeStyle='#64ffcc';
 if(current!==3&&roi[cam])ctx.strokeRect(...roi[cam]);
 if(current===3){
  for(const [i,[x,y]] of marks.entries()){
   ctx.fillStyle='#00ffe0';ctx.beginPath();ctx.arc(x,y,6,0,7);ctx.fill();
   if(marks.length<25){ctx.font='bold 26px Arial';ctx.fillText(i+1,x+9,y)}
  }
 }
}
function attachROI(){
 const layer=$('layer');let start=null;
 bind('resetROI',async()=>{roi[cam]=null;drawMarks();$('crop').hidden=true;await api('roi',{roi:null})});
 layer.onpointerdown=e=>{start=nativePos(e,layer);layer.setPointerCapture(e.pointerId)};
 layer.onpointermove=e=>{
  if(!start)return;
  const [a,b]=start,[x,y]=nativePos(e,layer);
  if(Math.abs(x-a)>6&&Math.abs(y-b)>6){roi[cam]=[Math.min(a,x),Math.min(b,y),Math.abs(x-a),Math.abs(y-b)];drawMarks()}
 };
 layer.onpointerup=async e=>{
  if(!start)return;
  const [x,y]=nativePos(e,layer),[a,b]=start;start=null;
  if(Math.abs(x-a)<7&&Math.abs(y-b)<7&&$('color')){
    const ctx=pic.getContext('2d',{willReadFrequently:true});pic.width=1;pic.height=1;
    ctx.drawImage($('img'+cam),x,y,1,1,0,0,1,1);
    const rgb=[...ctx.getImageData(0,0,1,1).data].slice(0,3);
    const [r,g,b]=rgb,hi=Math.max(...rgb),lo=Math.min(...rgb),d=hi-lo;
    const h=d===0?0:((hi===r?(g-b)/d:hi===g?2+(b-r)/d:4+(r-g)/d)+6)%6;
    const hsv=[Math.round(h*30)%180,hi?Math.round(255*d/hi):0,hi];
    put('color',x+', '+y+' px　RGB '+rgb+'　HSV '+hsv+'　灰度 '+Math.round(.299*r+.587*g+.114*b));
  }else if(roi[cam])api('roi',{roi:roi[cam]}).catch(fail);
 };
}
setInterval(()=>{
 const crop=$('crop'),img=$('img'+cam),r=roi[cam];
 if(!crop||!r||!img?.naturalWidth)return;
 crop.hidden=false;crop.width=r[2];crop.height=r[3];
 crop.getContext('2d').drawImage(img,...r,0,0,crop.width,crop.height);
},120);
const views={raw:'原图',gray:'灰度',hsv:'HSV 通道伪彩',mask:'红色 / 自定义 HSV',white:'白色掩膜',black:'黑色掩膜',binary:'二值化',edges:'Canny 边缘',contour:'HSV 轮廓',rect:'去畸变',bird:'鸟瞰 IPM'};
function planeSelect(){return '<select id="plane">'+opts({'0':'地面 · 0 mm','17':'棋面 · 17 mm'},planeKey)+'</select>'}
function imagePage(){
 $('work').innerHTML=`<div class="grid">
 <section class="panel"><div class="row between"><h2>原图 · ${names[cam]}</h2>${button('resetROI','清除选区','compact')}</div>${view(cam,true)}<p id="color">点击图像读取像素及颜色</p><canvas id="crop" hidden></canvas></section>
 <section class="panel"><div class="row between"><select id="view">${opts(views,options.view)}</select>${planeSelect()}</div>
 <div class="view" id="procbox"><small id="hintproc">等待视频</small><img id="proc" alt="处理结果"></div><p id="procmsg"></p></section></div>
 <section class="panel wide"><div class="row between"><h2>处理参数</h2><label><input type="checkbox" id="dual" ${options.dual?'checked':''}>启用第二段色相</label>${button('red','重置红色阈值','compact')}</div>
 <div id="sliders" class="grid"></div><p>HSV 轮廓使用自定义色段，面积下限 30 px²。白色和黑色为固定预设。鸟瞰图中心是车体原点，每格 300 mm。</p></section>`;
 const list=['H1 下限','H1 上限','H2 下限','H2 上限','S 下限','S 上限','V 下限','V 上限','二值阈值','边缘下限','边缘上限'];
 const keys=['th','lo','hi'];
 $('sliders').innerHTML=list.map((t,k)=>{
  const v=k<8?options.bands[k]:options[keys[k-8]];
  return '<div class="control"><span>'+t+'</span><input type="range" id="slider'+k+'" value="'+v+'" min="0" max="'+(k<4?179:255)+'"><output id="val'+k+'">'+v+'</output></div>';
 }).join('');
 list.forEach((_,k)=>$('slider'+k).oninput=e=>{
  const v=+e.target.value;put('val'+k,v);
  if(k<8)options.bands[k]=v;else options[keys[k-8]]=v;
 });
 $('dual').onchange=e=>options.dual=e.target.checked;
 $('view').onchange=e=>{options.view=e.target.value;put('procmsg','')};
 $('plane').onchange=e=>planeKey=options.plane=e.target.value;
 bind('red',()=>{options.bands=[0,12,165,179,80,255,50,255];options.dual=true;options.view='mask';render()});
 attachROI();
}
let processing=false;
async function processingLoop(){
 const token=session;
 if(stale||closed||processing||!last?.devices[cam].ready||!(current===2||current===3&&!hold))return;
 const calibration=current===3;
 const view=calibration?(calmode==='board'?'raw':calmode==='ipm'?'bird':'rect'):options.view;
 processing=true;
 try{
  const result=await api('process',{options:{...options,view,plane:planeKey},compare:calibration&&calmode==='compare'});
  if(token!==session||calibration&&hold||!last.devices[cam].ready)return;
  $('proc').src='data:image/jpeg;base64,'+result.image;
  if(result.original&&$('orig'))$('orig').src='data:image/jpeg;base64,'+result.original;
  const size=last.devices[cam].size.split('x');
  $('procbox').style.aspectRatio=view==='bird'?'1':size.join('/');
  if(calibration&&$('layer')&&($('layer').width!==+size[0]||$('layer').height!==+size[1])){
    $('layer').width=+size[0];$('layer').height=+size[1];drawMarks();
  }
  put('procmsg',views[view]+'　·　帧 '+result.seq+(view==='bird'?'　·　每格 300 mm':''));
 }catch(e){if(token===session){$('proc').removeAttribute('src');put('procmsg',e.message)}}
 finally{processing=false}
}
setInterval(processingLoop,130);
function calibration(){
 $('work').innerHTML=`<div class="split"><div class="sticky"><section class="panel">
 <div class="row between"><select id="calmode">${opts({board:'1　内参采集',compare:'2　畸变对比',map:'3　平面控制点',measure:'4　点击测距',ipm:'5　鸟瞰预览'},calmode)}</select>
 ${planeSelect()}</div>
 <div class="view" id="procbox"><small>等待可用画面</small><img id="proc" alt="标定预览">${calmode==='ipm'?'':'<canvas id="layer"></canvas>'}</div>
 <div class="row between"><small id="procmsg"></small>${button('freezeCal','冻结画面','compact')}</div>
 ${calmode==='compare'?'<p>同帧原图</p><div class="view"><img id="orig" alt="未校正原图"></div>':''}
 <div id="readout" class="line"></div></section></div>
 <section class="panel"><h2>${names[cam]} · 标定</h2><p id="calinfo"></p>
 <div id="stage"></div><div id="results" class="line hint"></div></section></div>`;
 $('calmode').onchange=e=>{calmode=e.target.value;render()};
 $('plane').onchange=e=>{planeKey=options.plane=e.target.value;render()};
 bind('freezeCal',()=>{hold=!hold;put('freezeCal',hold?'恢复画面':'冻结画面');if(!hold){marks=[];pairs=[];drawMarks();table()}});
 if(calmode==='board'){
  $('stage').innerHTML=`<p>设置内角点列数、行数和方格边长。将整张棋盘贴平，改变倾角、位置及远近。开始前锁定焦点。</p>
  <div class="row">列 ${field('nx',board[0],3,18)} 行 ${field('ny',board[1],3,18)} 格长 ${field('mm',board[2],1,150)} mm</div>
  <div class="row wide">${button('sample','采集角点','primary')}${button('auto','自动采集')}${button('undo','撤销')}${button('clear','清空本轮')}</div>
  <p id="samplemsg">建议采集 15–25 组。仅成功识别的图片保存至 .local/camera_lab/boards。</p>
  ${button('fit','求解并保存内参')}<p>求解后原标定自动备份。新的内参需配套重新标定两套平面。</p>`;
  bind('sample',sample);
  bind('auto',()=>{autoSample=!autoSample;put('auto',autoSample?'停止自动采集':'自动采集');if(autoSample)sample().catch(fail)});
  for(const id of ['undo','clear'])bind(id,async()=>{autoSample=false;put('auto','自动采集');await api(id==='undo'?'calundo':'calclear');marks=[];drawMarks();await calState()});
  bind('fit',async()=>{autoSample=false;put('auto','自动采集');await api('fit');job='计算';note('求解已提交')});
 }else if(calmode==='map'||calmode==='measure'){
  const fit=calmode==='map';
  $('stage').innerHTML=`<p>${fit?'在去畸变图上逐点单击，录入该点实测的车体坐标。至少四点，分散覆盖工作区。点选时自动冻结。':'在去畸变图上点击一个点读坐标，点击第二点读距离。用未参与拟合的独立点检验。'}</p>
  <div class="row">X ${field('X',0,-5000,5000,.1)} Y ${field('Y',0,-5000,5000,.1)} ${button('add',fit?'录入点':'验证末点','primary')}</div>
  <div id="points"></div><div class="row line">${button('back','撤销点')}${fit?button('solve','保存平面'):''}</div><p id="verify"></p>`;
  $('layer').onpointerdown=async e=>{
   if(!$('proc').naturalWidth||!cal.size)return;
   hold=true;put('freezeCal','恢复画面');
   if(fit&&marks.length>pairs.length)marks.pop();
   if(!fit&&marks.length>=2)marks=[];
   marks.push(nativePos(e,$('layer')));drawMarks();
   put('readout','像素坐标 '+marks.at(-1).join(', '));
   if(!fit)await distance().catch(fail);
  };
  bind('back',async()=>{marks.pop();if(pairs.length>marks.length)pairs.pop();drawMarks();table();put('readout','');if(!fit&&marks.length)await distance()});
  bind('add',async()=>{
   if(!marks.length)throw Error('请先点击图像');
   if(!$('X').value||!$('Y').value)throw Error('请输入实测 X、Y');
   const xy=[+$('X').value,+$('Y').value];
   if(fit){
    if(pairs.length>=marks.length)throw Error('请选下一个位置');
    pairs.push([...marks.at(-1),...xy]);table();
   }else{
    const v=await distance(),p=v.xy.at(-1);
    put('verify','独立点误差 '+Math.hypot(xy[0]-p[0],xy[1]-p[1]).toFixed(2)+' mm');
   }
  });
  if(fit)bind('solve',async()=>{
   if(marks.length!==pairs.length)throw Error('请先录入当前点');
   const r=await api('map',{plane:planeKey,rows:pairs});
   note('平面已保存 · 最大拟合残差 '+r.residual+' mm');await calState();
  });
 }else{
  $('stage').innerHTML='<p>建议先核对边缘直线的畸变矫正效果，再检查独立点误差。鸟瞰图按车体前向朝上、左向朝左显示，中心十字为原点。每格 300 mm。</p>';
 }
 calState().catch(e=>put('calinfo',e.message));
}
function table(){
 if($('points'))$('points').innerHTML='<table><tr><th>#</th><th>u , v</th><th>X , Y</th></tr>'+pairs.map((p,i)=>'<tr><td>'+(i+1)+'</td><td>'+p.slice(0,2).join(', ')+'</td><td>'+p.slice(2).join(', ')+'</td></tr>').join('')+'</table>';
}
async function distance(){
 const r=await api('measure',{points:marks,plane:planeKey});
 put('readout',r.xy.map((p,i)=>(i+1)+' · X '+p[0].toFixed(1)+' / Y '+p[1].toFixed(1)+' mm').join('　')+(r.dist!=null?'　距离 '+r.dist.toFixed(1)+' mm':'')+(r.outside?'　⚠ 超出标定覆盖区，属于外推':''));
 return r;
}
async function calState(){
 const token=session;const r=await api('calstate');
 if(token!==session)return;cal=r.cal;
 put('calinfo','本轮 '+r.samples+' 组　·　'+(cal.size?cal.size.join(' × ')+'　RMS '+cal.rms+' px':'暂无内参'));
 $('results').innerHTML=(cal.rms>.5?'<p class="warn">重投影 RMS 超过 0.5 px，建议复查样本。</p>':'')+
 (cal.errors?'各视图误差 px<br>'+cal.errors.join(' · ')+'<br>':'')+
 ['0','17'].map(k=>k+' mm 平面　'+(cal.planes?.[k]?'最大拟合残差 '+cal.planes[k].residual+' mm':'未标定')).join('<br>')+
 '<p style="overflow-wrap:anywhere">'+esc(r.path)+'</p>拟合残差不能代替独立测距验证。';
}
let capturing=false;
async function sample(){
 if(capturing)return;
 capturing=true;
 const token=session;
 try{
  board=['nx','ny','mm'].map(k=>+$(k).value);
  const r=await api('sample',{board});
  if(token!==session)return;
  hold=true;put('freezeCal','恢复画面');$('proc').src='data:image/jpeg;base64,'+r.image;
  const [w,h]=last.devices[cam].size.split('x');$('layer').width=+w;$('layer').height=+h;
  marks=r.points;drawMarks();put('samplemsg','已定位 '+marks.length+' 个角点，累计 '+r.samples+' 组');
  await calState();
  setTimeout(()=>{if(session===token){hold=false;marks=[];drawMarks();put('freezeCal','冻结画面')}},1000);
 }catch(e){put('samplemsg',e.message);if(!autoSample)throw e}
 finally{capturing=false}
}
setInterval(()=>{if(autoSample&&current===3)sample().catch(fail)},2300);
const slots={static:'实验室静态',move:'实验室运动',match:'比赛场地',data:'数据集采集'};
function capturePage(){
 $('work').innerHTML=`<div class="split"><section class="panel"><h2>实时监看</h2>
 <div class="grid">${ids.map(i=>'<div>'+view(i)+'<small>'+names[i]+'</small></div>').join('')}</div>
 <div id="recstats"></div><div class="line"><small>实验目录</small><p id="path" style="overflow-wrap:anywhere"></p></div>
 <div class="row">${button('folder','打开采集目录')}${button('extract','最近录像抽帧')} 每 ${field('step',15,1,5000)} 帧</div>
 <p>每次抽帧至多 1000 张。视频采用 MJPEG AVI，固定回放帧率，逐帧的主机到达时间以 frames.csv 为准。</p></section>
 <section class="panel"><h2>新建实验</h2>
 <div class="row wide"><select id="target">${opts({'both':'双摄配对','0':names[0],'1':names[1]},'both')}</select><input placeholder="实验备注（可选）" maxlength="80" id="label"></div>
 <div class="row line">${button('snap','立即拍照','primary')}${button('video','开始录像')}</div>
 <div class="row wide">每 ${field('interval',2,.2,3600,.1)} 秒　共 ${field('amount',10,1,5000)} 组 ${button('burst','定时连拍')}</div>
 <p><label><input type="checkbox" id="filtered"> 拍照时另存处理结果 · ${views[options.view]}</label></p>
  <p><label><input type="checkbox" id="skip"> 连拍时跳过与上一组完全重复的帧（整组跳过）</label></p>
  <p>清晰度低于 ${field('sharpMin',30,0,100000)} 时标记待复核，保留原图。</p>
  <div class="line">${button('endrec','结束采集','danger')}</div>
 <p>原始帧与处理图分开保存。双摄按最近到达的画面配对，无硬件同步。空间低于 512 MB 或设备断开时停止。</p>
 </section></div>`;
 for(const kind of ['snap','video','burst'])bind(kind,async()=>{
  const target=$('target').value;
  await api('record',{ids:target==='both'?ids:[+target],kind,label:$('label').value,mode:$('mode').value,front,options,filtered:$('filtered').checked&&kind!=='video',interval:+$('interval').value,amount:+$('amount').value,skip:$('skip').checked,sharp_min:+$('sharpMin').value});
  note(kind==='snap'?'已提交拍照':'采集已启动');await pulse();
 });
 bind('endrec',async()=>{await api('endrec');await pulse()});
 bind('folder',()=>api('folder'));
 bind('extract',async()=>{await api('extract',{step:+$('step').value});job='抽帧';note('开始抽帧')});
}
function recStats(){
 const r=last.rec;
 $('recstats').innerHTML=metrics({'图片':r.pictures,'录像帧 A / B':r.video.join(' / '),'队列丢帧':r.lost,'配对差 ms':r.delta,'剩余 GB':last.sys.free,'状态':r.active?'采集中':'空闲'});
 put('path','runs/camera_lab/'+r.folder+'　跳过 '+(r.skipped||0)+' 组 · 待复核 '+(r.blur||0)+' 张');
 for(const k of ['snap','video','burst','extract'])$(k).disabled=!!(last.job||r.active);
 $('endrec').disabled=!r.active;
}
function systemPage(){
 $('work').innerHTML=`<div class="grid"><section class="panel"><h2>设备与配置</h2>
 <div class="row wide">${button('scan','扫描 USB')}${button('swap','交换前后')}</div>
 <div id="found"></div>
 <div class="row line"><select id="slot">${opts(slots,slot)}</select>${button('save','保存在线设备','primary')}${button('load','加载配置')}</div>
 <p>已有配置　<span id="slots"></span></p>
 <p>启动时恢复上次保存的前后顺序、图像阈值和档位。要写回相机参数，请在停止全部设备后加载，并确认目标设备。</p>
 <p>标定、参数和采集数据仅存于本机。更换镜头、移动支架或改变焦点后须重新标定。</p>
 <a href="demo.html" target="_blank" rel="noopener">打开历史对比与离线演示 ↗</a>
 </section><section class="panel"><h2>运行记录</h2><div class="log line" id="log"></div>
 <p>服务只在本机运行。关闭页面或心跳超时会释放设备，后台服务仍可访问。需要完全退出时先停止采集。</p>
 ${button('quit','退出本机服务','danger')}
 <p>采集数据在 runs/camera_lab，标定及配置在 .local/camera_lab。历史配置文件不上传到 Git。</p></section></div>`;
 $('slot').onchange=e=>slot=e.target.value;
 const show=found=>{$('found').innerHTML='<table><tr><th>方向</th><th>USB 摄像头</th><th>状态</th></tr>'+ids.map(i=>'<tr><td>'+(i===front?'前':'后')+'</td><td>'+names[i]+'<br><small>'+(i?'0BC8 : 5880':'2BDF : 028A')+'</small></td><td>'+(found.includes(i)?'已发现':'未确认')+'</td></tr>').join('')+'</table>'};
 show(ids.filter(i=>last?.devices[i].ready));
 bind('quit',async()=>{
  if(!confirm('退出本机服务？其他窗口也会断开。下次请用 Start-USB.cmd 重新启动。'))return;
  await api('quit');
  closed=true;
  put('status','服务已退出');
  put('banner','已安全退出。下次使用请双击 Start-USB.cmd。');
  $('work').inert=true;$('both').disabled=true;$('stop').disabled=true;
 });
 bind('scan',async()=>show((await api('scan')).found));
 bind('swap',()=>{front=1-front;render()});
 bind('save',async()=>{
  const online=ids.filter(i=>last.devices[i].ready);
  if(!online.length)throw Error('请先连接需要保存的设备');
  if(last.profiles.includes(slot)&&!confirm('替换选中的本机配置？'))return;
  await api('profileSave',{slot,ids:online,mode:$('mode').value,front,options});
  note('已保存 '+online.length+' 路，含设备参数、档位和阈值');await pulse();
 });
 bind('load',async()=>{
  if(last.devices.some(d=>d.want))throw Error('请先全部停止');
  const {profile:p}=await api('profileRead',{slot});
  if(!p)throw Error('该配置尚未保存');
  const list=Object.keys(p.controls);
  if(!confirm('向 '+list.map(i=>names[i]).join('、')+' 写入参数并回读？'))return;
  const warnings=[];
  for(const i of list){
   const r=await api('restore',{i:+i,slot});
   warnings.push(...r.warnings);
  }
  $('mode').value=p.mode;front=p.front;options=p.options;planeKey=options.plane;
  note(warnings.join('；')||'已写入并回读，重新连接后请复核',!!warnings.length);render();
 });
}
function go(i){if(stale||closed)return;current=i;render()}
function render(){
 session++;marks=[];pairs=[];hold=false;cal={};autoSample=false;
 document.querySelectorAll('.view img').forEach(img=>img.removeAttribute('src'));
 $('tabs').innerHTML=pages.map(([name],i)=>button('tab'+i,name,i===current?'selected':'')).join('');
 pages.forEach((_,i)=>bind('tab'+i,()=>go(i)));
 put('title',pages[current][0]);put('desc',pages[current][1]);
 $('pick').hidden=![1,2,3].includes(current);
 [overview,tune,imagePage,calibration,capturePage,systemPage][current]();
 if(last)update(last);
}
$('pick').innerHTML=opts(names,0);
$('pick').onchange=e=>{cam=+e.target.value;render()};
bind('both',()=>connection('start',ids.filter(i=>!last?.devices[i].want)));
bind('stop',()=>connection('stop',ids));
addEventListener('pagehide',()=>{if(!closed&&!stale&&last?.devices.some(d=>d.want))navigator.sendBeacon('api',JSON.stringify({id:key,op:'stop',ids}))});
addEventListener('visibilitychange',()=>{if(!document.hidden){nextTry=0;pulse()}});
addEventListener('pageshow',e=>{if(e.persisted)location.reload()});
render();
pulse();
setInterval(pulse,750);
