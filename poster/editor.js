/* ---------- editor ---------- */
var root=document.getElementById('pd'),TOUCH=matchMedia('(pointer:coarse)').matches,exporting=false;
var CDN='https://cdn.jsdelivr.net/npm/',EXTRA=['slot','lock','selectable','evented','name'];
var cv,W=1080,H=1080,user=1,Z=1,fam0='',busy=true,hist=[],hi=-1,cur='auto',tab='tpl',panMode=null,clip=null,guides=[];
function L(e){return e}
function P(e){return e}
function h(tag,a){var e=document.createElement(tag);for(var k in a||{}){var v=a[k];if(v==null||v===false)continue;if(k.slice(0,2)=='on')e.addEventListener(k.slice(2),v);else if(k=='html')e.innerHTML=v;else if(k=='text')e.textContent=v;else if(k=='css')e.style.cssText=v;else if(k in e&&k!='list'&&typeof v!='string'||k=='value')e[k]=v;else e.setAttribute(k,v)}
  for(var i=2;i<arguments.length;i++)[].concat(arguments[i]).forEach(function(c){if(c)e.appendChild(typeof c=='string'?document.createTextNode(c):c)});return e}
var IC={tpl:'M3 3h8v11H3zM14 3h7v6h-7zM14 12h7v9h-7zM3 17h8v4H3z',form:'M4 4h16v16H4zM8 9h8M8 13h8M8 17h5',text:'M5 6V4h14v2M12 4v16M9 20h6',el:'M3 13h8v8H3zM17 3l4 7h-8zM17 13a4 4 0 1 0 .01 0M7 3a4 4 0 1 0 .01 0',photo:'M3 5h18v14H3zM3 16l5-5 4 4 3-3 6 6M15.5 9h.01',logos:'M12 3l8 4v6c0 4-3.500 7-8 8-4.500-1-8-4-8-8V7zM9 12l2 2 4-4',bg:'M12 3a9 9 0 1 0 0 18c2 0 1.500-2 1-3s0-3 2-3h3c2 0 3-1 3-3 0-5-4-9-9-9zM7.500 11h.01M11 7.500h.01M16 8.500h.01',layers:'M12 3l9 5-9 5-9-5zM3 12l9 5 9-5M3 16l9 5 9-5',mine:'M3 6h6l2 2h10v12H3z',undo:'M9 7L4 12l5 5M4 12h10a6 6 0 0 1 6 6',redo:'M15 7l5 5-5 5M20 12H10a6 6 0 0 0-6 6',dl:'M12 4v11M7 11l5 5 5-5M4 20h16',share:'M4 12v8h16v-8M12 15V4M8 7l4-4 4 4',size:'M4 9V4h5M20 15v5h-5M4 4l7 7M20 20l-7-7',full:'M4 9V4h5M15 4h5v5M20 15v5h-5M9 20H4v-5',x:'M5 5l14 14M19 5L5 19',del:'M4 7h16M9 7V4h6v3M6 7l1 13h10l1-13M10 11v5M14 11v5',dup:'M8 8h12v12H8zM16 8V4H4v12h4',up:'M12 19V5M6 11l6-6 6 6',down:'M12 5v14M6 13l6 6 6-6',lock:'M6 11h12v9H6zM8 11V8a4 4 0 0 1 8 0v3',open:'M6 11h12v9H6zM8 11V7a4 4 0 0 1 7.5-2',eye:'M2 12s4-7 10-7 10 7 10 7-4 7-10 7S2 12 2 12zM12 9a3 3 0 1 0 .01 0',bold:'M7 4h6a4 4 0 0 1 0 8H7zM7 12h7a4 4 0 0 1 0 8H7z',ital:'M10 4h8M6 20h8M14 4l-4 16',und:'M7 4v7a5 5 0 0 0 10 0V4M5 20h14',left:'M4 6h16M4 12h10M4 18h13',center:'M4 6h16M7 12h10M5 18h14',right:'M4 6h16M10 12h10M7 18h13',edit:'M4 20h4L20 8l-4-4L4 16zM13 7l4 4',group:'M4 4h9v9H4zM11 11h9v9h-9z',minus:'M5 12h14',plus:'M5 12h14M12 5v14',save:'M5 3h11l4 4v14H5zM8 3v6h7V3M8 21v-7h8v7',up2:'M12 16V4M7 9l5-5 5 5M4 20h16',flip:'M12 3v18M9 7L3 17h6zM15 7l6 10h-6z',move:'M12 3v18M3 12h18M9 6l3-3 3 3M9 18l3 3 3-3M6 9l-3 3 3 3M18 9l3 3-3 3',logo:'M12 3l8 4v6c0 4-3.500 7-8 8-4.500-1-8-4-8-8V7zM9 12l2 2 4-4',shuffle:'M4 7h3l10 10h3M4 17h3l3-3M14 10l3-3h3M18 4l3 3-3 3M18 14l3 3-3 3',brush:'M20 4l-9 9M9 12l3 3c-1 4-4 5-8 5 2-2 1-6 5-8z',cut:'M6 6a2.500 2.500 0 1 0 .01 0M6 18a2.500 2.500 0 1 0 .01 0M8 8l12 10M8 16L20 6',new:'M6 3h9l4 4v14H6zM12 10v7M9 13.5h7'};
function ic(n){return '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="'+IC[n]+'"/></svg>'}
function btn(icon,en,fn,cls,showText){var b=h('button',{type:'button',class:cls||'',html:(icon?ic(icon):'')+(showText?en:''),onclick:fn});b.title=en;b.setAttribute('aria-label',en);return b}
function toast(en){var o=root.querySelector('.pd-toast');if(o)o.remove();var t=h('div',{class:'pd-toast',role:'status',html:en});root.appendChild(t);setTimeout(function(){t.remove()},3600)}
function $(s){return root.querySelector(s)}
function script(u){return new Promise(function(r,j){var s=h('script',{src:u,onload:r,onerror:function(){j(new Error(u))}});document.head.appendChild(s)})}

/* ---------- storage on this device ---------- */
var db=null,mem={d:{},a:{}};
function dbOpen(){return new Promise(function(r){try{var q=indexedDB.open('bccloudPoster',1);q.onupgradeneeded=function(){q.result.createObjectStore('d',{keyPath:'id'});q.result.createObjectStore('a',{keyPath:'id'})};q.onsuccess=function(){db=q.result;r()};q.onerror=q.onblocked=function(){r()}}catch(e){r()}})}
function tx(s,m,f){return new Promise(function(r,j){var t=db.transaction(s,m),q=f(t.objectStore(s));t.oncomplete=function(){r(q&&q.result)};t.onerror=t.onabort=function(){j(t.error)}})}
function put(s,v){if(!db){mem[s][v.id]=v;return Promise.resolve()}return tx(s,'readwrite',function(o){return o.put(v)})}
function all(s){if(!db)return Promise.resolve(Object.values(mem[s]));return tx(s,'readonly',function(o){return o.getAll()})}
function rm(s,id){if(!db){delete mem[s][id];return Promise.resolve()}return tx(s,'readwrite',function(o){return o.delete(id)})}
function decode(a){return new Promise(function(r){if(a.img)return r(a);var i=new Image();i.onload=function(){a.img=i;r(a)};i.onerror=function(){r(a)};i.src=a.data})}
function addAsset(data,hide){var a={id:'a'+Date.now().toString(36)+Math.random().toString(36).slice(2,6),data:data,hide:!!hide,t:Date.now()};ASSETS[a.id]=a;put('a',{id:a.id,data:data,hide:a.hide,t:a.t}).catch(function(){toast('This device has no space left to keep photos.')});return decode(a)}
function readFile(f){return new Promise(function(r,j){
  if(!/^image\//.test(f.type))return j();
  var u=URL.createObjectURL(f),i=new Image();i.onerror=function(){URL.revokeObjectURL(u);j()};
  i.onload=function(){var k=Math.min(1,1600/Math.max(i.width,i.height)),w=Math.max(1,Math.round((i.width||400)*k)),q=Math.max(1,Math.round((i.height||400)*k)),c=h('canvas');c.width=w;c.height=q;var x=c.getContext('2d');x.drawImage(i,0,0,w,q);URL.revokeObjectURL(u);
    var alpha=false;if(!/jpe?g/.test(f.type)){var d=x.getImageData(0,0,w,q).data;for(var n=3;n<d.length;n+=4)if(d[n]<250){alpha=true;break}}
    r(alpha||/svg|gif/.test(f.type)?c.toDataURL('image/png'):c.toDataURL('image/jpeg',.9))};i.src=u})}
function pick(multi,cb){var i=h('input',{type:'file',accept:'image/*',css:'display:none'});i.multiple=!!multi;i.onchange=function(){takeFiles(i.files,cb);i.remove()};root.appendChild(i);i.click()}
function takeFiles(fs,cb){[].slice.call(fs).reduce(function(p,f){return p.then(function(){return readFile(f).then(addAsset).then(cb,function(){toast('This file could not be opened. Use a JPG or PNG photo.')})})},Promise.resolve())}

/* ---------- document ---------- */
function snap(){return JSON.stringify({w:W,h:H,f:fam0,k:[people,look,theme],o:cv.toJSON(EXTRA).objects})}
var pt;
function push(){if(busy)return;clearTimeout(pt);pt=setTimeout(pushNow,220)}
function pushNow(){clearTimeout(pt);if(busy)return;var s=snap();if(s==hist[hi])return;hist=hist.slice(0,hi+1);hist.push(s);if(hist.length>60)hist.shift();hi=hist.length-1;topState();autosave(s)}
var at;
function autosave(s){clearTimeout(at);at=setTimeout(function(){put('d',{id:'auto',name:$('.pd-name').value,cur:cur,j:s,t:Date.now()}).catch(function(){})},500)}
function topState(){$('.u').disabled=hi<=0;$('.r').disabled=hi>=hist.length-1}
function walk(f,l){(l||cv.getObjects()).forEach(function(o){if(o.type=='group')walk(f,o.getObjects());else f(o)})}
function find(slot){var r=null;walk(function(o){if(!r&&o.slot==slot)r=o});return r}
function fontsOf(js){var l=[];(function go(a){a.forEach(function(o){if(o.objects)go(o.objects);if(o.fontFamily)l.push([famName(o.fontFamily),o.fontWeight])})})(js);return l}
function load(s,keep){ /* open a saved snapshot */
  var j=JSON.parse(s);busy=true;panMode=null;cv.discardActiveObject();
  return needFonts(fontsOf(j.o)).then(function(){return new Promise(function(r){cv.loadFromJSON({version:'5.3.0',objects:j.o},function(){W=j.w;H=j.h;fam0=j.f||'';if(j.k){people=j.k[0];look=j.k[1];theme=j.k[2]}else theme=-1;walk(function(o){setLock(o,o.lock)});fit();busy=false;
    if(!keep){hist=[s];hi=0}topState();autosave(s);panel();ctx();r()})})});
}
function step(d){if(hist[hi+d]==null)return;pushNow();hi+=d;load(hist[hi],true)}
function setLock(o,v){if(o.type=='pdBack')return;o.lock=!!v;o.set({lockMovementX:!!v,lockMovementY:!!v,lockScalingX:!!v,lockScalingY:!!v,lockRotation:!!v,hasControls:!v,editable:!v&&!TOUCH})}
function back(){return cv.getObjects().filter(function(o){return o.type=='pdBack'})[0]}
var people=5,look=0,theme=-1,carry={},smp;
function samples(){if(!smp){smp={};function add(ds){ds.forEach(function(d){if(d.text)smp[d.text]=1})}TPL.forEach(function(t){add(t.d())});[1,2,3,4,5,10].forEach(function(n){add(top(n,LOOK[0]))})}return smp}
function topTpl(n,i){return{g:'top',n:n,i:i,d:function(){return top(n,LOOK[i])}}}
function useTpl(t){ /* a new template keeps the names, photos and logos already filled in */
  var ds=t.d(),both=(fam0=='top')==(t.g=='top');
  if(fam0)walk(function(o){if(!o.slot||!/^(photo|name|id|txn|logo|heading|sub|footer)\d*$/.test(o.slot))return;
    if(o.type=='pdFrame'){if(o.asset)carry[o.slot]={asset:o.asset,ox:o.ox,oy:o.oy,zoom:o.zoom,bri:o.bri,con:o.con,sat:o.sat,warm:o.warm,duo:o.duo};else delete carry[o.slot]}
    else if(o.type=='pdText'){if(samples()[o.text])delete carry[o.slot];else carry[o.slot]=o.text}});
  busy=true;panMode=brush=null;
  return Promise.all([needFonts(tplFonts(ds)),needAssets(JSON.stringify(ds))]).then(function(){cv.discardActiveObject();cv.clear();var w=W,q=H;W=H=1080;
    ds.forEach(function(d){var o=build(d),v=carry[o.slot];
      if(v!=null&&(/^logo/.test(o.slot)||both&&(t.g=='top'||!/^(heading|sub|footer)/.test(o.slot)))){
        if(o.type=='pdFrame'){if(v.asset)o.set(v)}else if(o.type=='pdText'&&typeof v=='string'){o.set('text',o.slot=='heading'?v.replace(/top[ -]*\d+/i,'TOP '+t.n):v);fitText(o)}}
      setLock(o,false);cv.add(o)});
    fam0=t.g;if(t.g=='top'){people=t.n;look=t.i}else theme=-1;if(theme>=0)recolor(PAL[theme]);
    if(w!=W||q!=H)resize(w,q);fit();busy=false;pushNow();panel();ctx()});
}
/* one-click colours: each item gets its colour from what it sits on */
function light(c){c=/^g/.test(c)?c.split('|')[2]:c;return parseInt(c.substr(1,2),16)*.3+parseInt(c.substr(3,2),16)*.59+parseInt(c.substr(5,2),16)*.11>150}
function under(t,l){var b=t.getCenterPoint(),r=null;l.some(function(o){if(o==t)return true;if((o.type=='pdShape'&&!/^(deco|ring)/.test(o.slot||'')||o.shd)&&o.visible&&o.width>60&&(o.paint||o.shd)&&b.x>o.left&&b.x<o.left+o.width*o.scaleX&&b.y>o.top&&b.y<o.top+o.height*o.scaleY)r=o});return r}
function recolor(p){var l=cv.getObjects(),b=back();
  if(b){b.paint=p.p;b.asset='';b.dim=0;b.pc=light(p.p)?(/^#/.test(p.a)?p.a:'#ffffff'):p.h==GOLD?'#f2c14e':'#ffffff'}
  l.forEach(function(o){var r=role(o);
    if(o.type=='pdShape'){if(r=='deco'){if(!/^#.{8}$/.test(o.paint))o.paint=p.h==GOLD?GOLD:p.a}else if(r=='card'){o.paint=p.c;if(o.bw)o.bc=p.a}else if(/^(band|plate|dot|rule|rosette)$/.test(r)||r=='badge'&&MED.indexOf(o.paint)<0&&o.kind!='crown'){o.paint=p.a;o.lc=p.t}}
    else if(o.type=='pdFrame'){if(r=='photo'&&o.bw)o.bc=p.a}
    else if(o.type=='pdText'&&r!='art'&&r!='badge'&&!/^\u200b?[\u2600-\uffff]{1,3}$/.test(o.text)){
      var s=under(o,l);if(s&&s.shd)return;var on=!s?'bg':role(s)=='card'||role(s)=='step'?'card':/^(band|plate)$/.test(role(s))?'band':s.paint=='#ffffff'?'card':role(s)?'band':'bg',
        c=on=='card'?(/txn/.test(r)?p.m:p.k):on=='band'?p.t:/heading|year|month|tag|footer/.test(r)?p.h:p.s;
      if(o.bgc){o.bgc=p.a;c=p.t}o.set('fill',textFill(c));if(o.fx&&!/neon|glow|sticker/.test(o.fx))o.fxc=p.d;setFx(o)}
  });cv.requestRenderAll()}
function useTheme(i){theme=i;recolor(PAL[i]);pushNow();panel();ctx()}
function readyBg(g){var k=back();k.set({paint:g[0],pat:g[1],pc:g[2],po:g[3],asset:'',dim:0});touchUp()}
function shuffle(){var i;do{i=Math.floor(Math.random()*PAL.length)}while(i==theme);var k=back(),l=['rays','mandala','spot','bokeh','stars','waves','swoosh','geo','honey','rings','lines','frame',''];k.pat=l[Math.floor(Math.random()*l.length)];k.po=/mandala|spot|bokeh|stars|frame/.test(k.pat)?.5:.16;useTheme(i)}
/* small pictures of the templates, drawn one at a time */
var thumbs={},queue=[],drawing=false;
function thumb(key,ds){var c=thumbs[key];if(!c){c=thumbs[key]=h('canvas',{width:300,height:300});queue.push([c,ds])}return c}
function drawNext(){if(drawing||!cv)return;var q=queue.shift();if(!q)return;drawing=true;var ds=q[1]();
  Promise.all([needFonts(tplFonts(ds)),needAssets(JSON.stringify(ds))]).then(function(){var s=new fabric.StaticCanvas(null,{width:300,height:300,enableRetinaScaling:false,renderOnAddRemove:false});s.setZoom(300/1080);ds.forEach(function(d){s.add(build(d))});s.renderAll();q[0].getContext('2d').drawImage(s.lowerCanvasEl,0,0,300,300);s.dispose()}).catch(function(e){console.error(e)}).then(function(){drawing=false;setTimeout(drawNext,10)})}

function resize(w,q){cv.discardActiveObject();
  /* a full-width strip stays at its edge with whatever sits on it; the rest is centred between the strips.
     The scale comes from the space the items really use, so going back to an old size gives the old look back. */
  var A=0,Z0=H,X=0,Y=0,t0=1e9,t1=-1e9,l=cv.getObjects().filter(function(o){return o.type!='pdBack'});
  function strip(o){return o.type=='pdShape'&&o.kind=='rect'&&!o.angle&&o.left<=1&&o.width*o.scaleX>=W-2}
  l.forEach(function(o){if(strip(o)){if(o.top<=1)A=Math.max(A,o.top+o.height*o.scaleY);else if(o.top+o.height*o.scaleY>=H-2)Z0=Math.min(Z0,o.top)}});
  if(A>=H||Z0<=A)A=0,Z0=H;
  function mid(o){var b=o.getBoundingRect(true,true);return b.top+b.height/2}
  l.forEach(function(o){if(strip(o))return;var b=o.getBoundingRect(true,true);X=Math.max(X,W/2-b.left,b.left+b.width-W/2);Y=Math.max(Y,H/2-b.top,b.top+b.height-H/2);var m=mid(o);if(m>=A&&m<=Z0){t0=Math.min(t0,b.top);t1=Math.max(t1,b.top+b.height)}});
  if(t1<t0)t0=A,t1=Z0;
  var bands=A||Z0<H,m0=Math.min(W,H)*.025,cw=l.length?Math.min(W,2*X+2*m0):W,ch=!l.length?H:bands?Math.min(H,A+H-Z0+t1-t0+2*m0):Math.min(H,2*Y+2*m0),k=Math.min(w/cw,q/ch),dx=(w-W*k)/2;
  var dy=bands?A*k+(q-A*k-(H-Z0)*k-(t1-t0)*k)/2-t0*k:(q-H*k)/2;
  function shift(o){var m=mid(o);return m<A?0:m>Z0?q-H*k:dy}
  cv.getObjects().forEach(function(o){if(o.type=='pdBack'){o.set({width:w,height:q});return}
    var full=o.type=='pdShape'&&o.kind=='rect'&&!o.angle&&o.left<=1&&o.width*o.scaleX>=W-2,top=full&&o.top<=1,bot=full&&o.top+o.height*o.scaleY>=H-2;
    o.set({left:o.left*k+dx,top:o.top*k+shift(o),scaleX:o.scaleX*k,scaleY:o.scaleY*k});bake(o);
    if(full){o.set({left:0,width:w});}
    o.setCoords()});W=w;H=q}
function bake(o){ /* turn a stretch into a real size */
  if(o.type=='group'||o.type=='activeSelection')return;var x=o.scaleX,y=o.scaleY;if(x==1&&y==1)return;
  if(o.type=='pdText'){var k=y;o.set({fontSize:o.fontSize*k,width:o.width*x,maxH:o.maxH*k,size0:o.size0*k,scaleX:1,scaleY:1});o.initDimensions();setFx(o)}
  else{var a=Math.min(x,y);o.set({width:o.width*x,height:o.height*y,scaleX:1,scaleY:1});if(o.r!=null)o.r*=a;if(o.bw)o.bw*=a}
  o.setCoords()}
function fit(){var s=$('.pd-stage'),pad=innerWidth<=760?20:36,k=Math.min((s.clientWidth-pad)/W,(s.clientHeight-pad)/H);Z=Math.max(.08,k*user);cv.setDimensions({width:Math.round(W*Z),height:Math.round(H*Z)});cv.setZoom(Z);$('.z').textContent=Math.round(Z*100)+'%';cv.calcOffset();cv.requestRenderAll()}
function zoom(d){user=d?Math.min(6,Math.max(.4,user*d)):1;fit()}
function add(o,at){if(!at)o.set({left:(W-o.width)/2,top:(H-o.height)/2});setLock(o,false);cv.add(o);cv.setActiveObject(o);cv.requestRenderAll();push();return o}
function sel(){return cv.getActiveObject()}
function each(f){var a=sel();if(!a)return;(a.type=='activeSelection'?a.getObjects():[a]).forEach(f)}
function touchUp(){cv.requestRenderAll();push()}
function del(){var l=cv.getActiveObjects().filter(function(o){return!o.lock});cv.discardActiveObject();l.forEach(function(o){cv.remove(o)});touchUp()}
function cloneOf(o,cb){o.clone(cb,EXTRA)}
function paste(src,off){if(!src)return;cloneOf(src,function(c){cv.discardActiveObject();c.set({left:c.left+off,top:c.top+off});
  if(c.type=='activeSelection'){c.canvas=cv;c.forEachObject(function(o){o.slot='';setLock(o,false);cv.add(o)});c.setCoords()}else{c.slot='';setLock(c,false);cv.add(c)}cv.setActiveObject(c);touchUp()})}
function copySel(cb){var a=sel();if(a)cloneOf(a,function(c){clip=c;cb&&cb()})}
function order(d){var a=sel();if(!a)return;if(d==2)cv.bringToFront(a);else if(d==1)cv.bringForward(a);else if(d==-1)cv.sendBackwards(a);else cv.sendToBack(a);var b=back();if(b)cv.sendToBack(b);touchUp()}
function group(){var a=sel();if(!a)return;if(a.type=='activeSelection')a.toGroup();else if(a.type=='group')a.toActiveSelection();touchUp();ctx()}
function alignTo(p){each(function(o){if(o.lock)return;var a=sel();if(a.type=='activeSelection')return;mv(o,p)});var a=sel();if(a&&a.type=='activeSelection')mv(a,p);touchUp()}
function mv(o,p){var b=o.getBoundingRect(true,true);if(p=='l')o.left-=b.left;if(p=='c')o.left+=W/2-b.left-b.width/2;if(p=='r')o.left+=W-b.left-b.width;if(p=='t')o.top-=b.top;if(p=='m')o.top+=H/2-b.top-b.height/2;if(p=='b')o.top+=H-b.top-b.height;o.setCoords()}
/* same style for every item of the same sort: all names, all photos ... */
function role(o){return (o.slot||'').replace(/\d+$/,'')}
var STY={pdText:['fontFamily','fontWeight','fontStyle','underline','textAlign','fill','charSpacing','lineHeight','opacity','fx','fxc','fxs','bgc','bgp','bgr','curve'],pdShape:['kind','r','paint','bw','bc','lc','opacity'],pdFrame:['shape','r','bw','bc','opacity','bri','con','sat','warm','duo','frm']};
function same(o){var r=role(o),n=0;if(!r)return;walk(function(q){if(q!=o&&q.type==o.type&&role(q)==r){restyle(q,o);n++}});touchUp();toast(n+' more changed the same way.')}

/* ---------- export ---------- */
function render(q){var a=sel();cv.discardActiveObject();exporting=true;guides=[];q=Math.min(q,Math.sqrt(16e6/(W*H)));
  var s=cv.toCanvasElement(q/Z,{left:0,top:0,width:W*Z,height:H*Z}),c=h('canvas');c.width=Math.round(W*q);c.height=Math.round(H*q);var x=c.getContext('2d');x.fillStyle='#fff';x.fillRect(0,0,c.width,c.height);x.drawImage(s,0,0,c.width,c.height);
  exporting=false;if(a)cv.setActiveObject(a);cv.requestRenderAll();return c}
function fname(x){return (($('.pd-name').value||'').replace(/[\\\/:*?"<>|]+/g,' ').trim()||'BC Cloud Poster')+'.'+x}
function toBlob(c,x){return new Promise(function(r){c.toBlob(r,x=='png'?'image/png':'image/jpeg',.94)})}
function make(x,q){var c=render(q);if(x!='pdf')return toBlob(c,x);
  return(window.jspdf?Promise.resolve():script(CDN+'jspdf@2.5.1/dist/jspdf.umd.min.js')).then(function(){var p=new window.jspdf.jsPDF({orientation:W>H?'l':'p',unit:'px',format:[W,H],hotfixes:['px_scaling']});p.addImage(c.toDataURL('image/jpeg',.94),'JPEG',0,0,W,H);return p.output('blob')})}
function save(b,n){if(window.claude&&claude.use)return claude.use('downloads').then(function(d){if(!d)throw 0;return d.save({filename:n,data:b})});
  var u=URL.createObjectURL(b),a=h('a',{href:u,download:n,css:'display:none'});document.body.appendChild(a);a.click();setTimeout(function(){a.remove();URL.revokeObjectURL(u)},60000);return Promise.resolve()}
function fail(){toast('That did not work. Please try again.')}
var ex={x:'png',q:2};
function dlMenu(){menu(function(m){
  var none=false;walk(function(o){if(o.type=='pdFrame'&&!o.asset&&o.visible)none=true});if(none)m.appendChild(note('Some photo or logo boxes are still empty.'));
  m.appendChild(h('h4',{html:L('File type')}));m.appendChild(chips([['png','PNG'],['jpg','JPG'],['pdf','PDF']],ex.x,function(v){ex.x=v}));
  m.appendChild(h('h4',{html:L('Quality')}));m.appendChild(chips([[1,L('Normal')],[2,'HD'],[3,L('Print')]],ex.q,function(v){ex.q=v}));
  m.appendChild(btn('dl','Download',function(e){var b=e.currentTarget;b.disabled=true;setTimeout(function(){make(ex.x,ex.q).then(function(f){return save(f,fname(ex.x))}).then(function(){closeMenu();toast('Poster saved.')}).catch(function(){b.disabled=false;fail()})},30)},'pd-bt p',1));
})}
function share(){make('jpg',2).then(function(b){var f=new File([b],fname('jpg'),{type:'image/jpeg'});if(navigator.canShare&&navigator.canShare({files:[f]}))return navigator.share({files:[f]}).catch(function(e){if(e.name!='AbortError')return save(b,f.name)});
  return save(b,f.name).then(function(){toast('Photo saved. Attach it in WhatsApp.')})}).catch(fail)}
function closeMenu(){var m=$('.pd-menu');if(m)m.remove()}
function menu(f,key){var had=$('.pd-menu');closeMenu();if(had&&had.k==(key||f.name))return;var m=h('div',{class:'pd-menu'});m.k=key||f.name;f(m);root.appendChild(m)}
var SIZES=[[1080,1080,'Square post'],[1080,1350,'Portrait post'],[1080,1920,'WhatsApp status'],[1280,720,'Wide, YouTube'],[1240,1754,'A4 print'],[1754,1240,'A4 wide']];
function sizeMenu(){menu(function(m){m.appendChild(h('h4',{html:L('Poster size')}));SIZES.forEach(function(s){m.appendChild(h('button',{type:'button',class:'pd-bt'+(W==s[0]&&H==s[1]?' p':''),html:s[2]+' <small>'+s[0]+' × '+s[1]+'</small>',onclick:function(){closeMenu();resize(s[0],s[1]);user=1;fit();push()}}))})},'size')}

/* ---------- small controls ---------- */
function chips(list,val,cb){var d=h('div',{class:'pd-chips'});list.forEach(function(o){var b=h('button',{type:'button',html:o[1],class:o[0]===val?'on':'',onclick:function(){[].forEach.call(d.children,function(x){x.className=''});b.className='on';cb(o[0])}});d.appendChild(b)});return d}
function slide(en,a,b,v,cb,st){var o=h('output',{text:Math.round(v)}),i=h('input',{type:'range',min:''+a,max:''+b,step:''+(st||1),'aria-label':en});i.value=v;i.oninput=function(){o.textContent=Math.round(i.value);cb(+i.value);cv.requestRenderAll()};i.onchange=push;return h('div',{class:'pd-r'},h('span',{html:en}),i,o)}
var COL=['#ffffff','#000000','#14203a','#12294f','#1f5fd0','#4fa3ff','#c62828','#7a1430','#ff5f8f','#ff8a3c','#ffd54d','#fff3c4','#1f8a4c','#0f7a6c','#8bd450','#5a1a78','#b06ae0'];
var GR=[GOLD,'g|180|#f4f7fb|#98a5b8','g|135|#ffd34d|#ff8a3c','g|135|#ff5f8f|#7a1fa2','g|135|#2356c7|#12c2e9','g|160|#1d4480|#0a1a36','g|180|#7a0f2b|#2c0410','g|160|#0f7a6c|#06352f','g|180|#ff9d2e|#d6361f'];
var GR2=['g|135|#667eea|#764ba2','g|180|#2af598|#009efd','g|135|#232526|#414345','g|90|#fa709a|#fee140','g|0|#30cfd0|#330867','g|120|#a1c4fd|#c2e9fb','g|120|#ff9a9e|#fecfef','g|0|#a18cd1|#fbc2eb','g|90|#f83600|#f9d423','g|0|#0ba360|#3cba92','g|135|#fccf31|#f55555','g|135|#abdcff|#0396ff','g|135|#ce9ffc|#7367f0','g|135|#90f7ec|#32ccbc','g|135|#ffc3a0|#ffafbd','g|135|#e2b0ff|#9f44d3','g|120|#e0c3fc|#8ec5fc','g|120|#d4fc79|#96e6a1'];
function colors(val,cb,extra,none){var d=h('div',{class:'pd-sw'});function mark(b){[].forEach.call(d.children,function(x){x.classList.remove('on')});b&&b.classList.add('on')}
  if(none)d.appendChild(h('button',{type:'button',title:P('None'),css:'background:linear-gradient(135deg,#fff 46%,#c62828 47% 53%,#fff 54%)',class:val?'':'on',onclick:function(){mark(this);cb('');touchUp()}}));
  COL.concat(extra||[]).forEach(function(c){d.appendChild(h('button',{type:'button',title:c.slice(0,2)=='g|'?P('Gradient'):c,css:'background:'+cssPaint(c),class:c==val?'on':'',onclick:function(){mark(this);cb(c);touchUp()}}))});
  var i=h('input',{type:'color','aria-label':P('Any colour')});i.value=/^#[0-9a-f]{6}$/i.test(val)?val:'#1f5fd0';i.oninput=function(){mark(l);cb(i.value);cv.requestRenderAll()};i.onchange=push;var l=h('label',{title:P('Any colour')},i);d.appendChild(l);return d}
function H4(e){return h('h4',{text:e})}
function note(e){return h('p',{class:'pd-n',text:e})}
function fillOf(o){var f=o.fill;if(typeof f=='string')return f;return f&&f.colorStops?'g|'+(f.coords.x2?90:180)+'|'+f.colorStops.map(function(c){return c.color}).join('|'):''}
function setFont(o,n){return needFonts([[n,o.fontWeight]]).then(function(){o.set('fontFamily',fam(n));o.initDimensions();if(o.maxH)fitText(o);o.setCoords();touchUp()})}
function fontSel(o){var s=h('select',{'aria-label':P('Font'),onchange:function(){setFont(o,s.value)}}),g1=h('optgroup',{label:'Telugu + English'}),g2=h('optgroup',{label:'English'});FONTS.forEach(function(f){var p=h('option',{value:f[0],text:f[0],css:'font-family:'+fam(f[0])});p.selected=famName(o.fontFamily)==f[0];(f[1]?g1:g2).appendChild(p)});s.appendChild(g2);s.appendChild(g1);return s}
function fsize(o,v){v=Math.max(6,Math.min(600,v));o.size0=v;o.fontSize=v;if(o.maxH)o.maxH=Math.max(o.maxH,v*1.25);o.initDimensions();setFx(o);o.setCoords();touchUp()}

/* ---------- bar above the poster ---------- */
var brush=null;
function ctx(){var c=$('.pd-ctx');if(!c)return;c.textContent='';var o=sel();
  function a(){[].forEach.call(arguments,function(x){x&&c.appendChild(x)})}
  if(!o){a(h('span',{class:'pd-hint',text:TOUCH?'Tap anything on the poster to change it':'Click anything to change it. Double-click text to type.'}),h('span',{class:'pd-sp'}),btn('layers','Layers',function(){show('layers')},'',1));return}
  a(btn('edit','Edit',function(){show('edit')},tab=='edit'?'on':'',1));
  if(o.type=='pdText')a(fontSel(o),btn('minus','Smaller text',function(){fsize(o,Math.round(o.fontSize)-2);ctx()}),h('span',{text:''+Math.round(o.fontSize)}),btn('plus','Bigger text',function(){fsize(o,Math.round(o.fontSize)+2);ctx()}),dot(/^#/.test(fillOf(o))?fillOf(o):'#f2c14e',function(v){o.set('fill',v)}),
    btn('bold','Bold',function(){var b=+o.fontWeight>=700?400:700;needFonts([[famName(o.fontFamily),b]]).then(function(){o.set('fontWeight',b);o.initDimensions();touchUp();ctx()})},+o.fontWeight>=700?'on':''),
    btn(o.textAlign in{left:1,right:1}?o.textAlign:'center','Left, centre or right',function(){o.set('textAlign',{left:'center',center:'right',right:'left'}[o.textAlign]||'center');o.initDimensions();touchUp();ctx()}));
  if(o.type=='pdFrame')a(o.fit=='contain'?btn('logo','Choose logo',function(){show('logos')},'',1):btn('up2',o.asset?'Change photo':'Add photo',function(){photoInto(o)},'',1),o.asset&&o.fit!='contain'&&btn('move','Move photo inside',function(){pan(panMode?null:o)},panMode?'on':'',1));
  if(o.type=='pdShape')a(dot(/^#/.test(o.paint)?o.paint:'#f2c14e',function(v){o.set('paint',v)}));
  a(h('span',{class:'pd-sep'}));
  if(o.type=='activeSelection'||o.type=='group')a(btn('group',o.type=='group'?'Ungroup':'Group',group,'',1));
  if(STY[o.type])a(btn('brush','Copy this style to another item',function(){brush=brush?null:o;if(brush)toast('Now '+(TOUCH?'tap':'click')+' the item that should look the same.');ctx()},brush?'on':''));
  a(btn('dup','Make a copy',function(){paste(sel(),24)}));
  if(o.type!='activeSelection')a(btn(o.lock?'lock':'open',o.lock?'Unlock':'Lock in place',function(){setLock(o,!o.lock);cv.requestRenderAll();push();ctx();if(tab=='edit')panel()},o.lock?'on':''));
  a(btn('del','Delete',del));
}
function dot(v,cb){var i=h('input',{type:'color','aria-label':'Colour'});i.value=/^#[0-9a-f]{6}$/i.test(v)?v:'#1f5fd0';var l=h('label',{class:'pd-dot',css:'background:'+i.value,title:'Colour'},i);i.oninput=function(){l.style.background=i.value;cb(i.value);cv.requestRenderAll()};i.onchange=push;return l}
function restyle(q,o){STY[o.type].forEach(function(k){q.set(k,o[k])});
  if(o.type=='pdText'){q.size0=o.size0||o.fontSize;q.fontSize=o.fontSize;q.initDimensions();setFx(q);if(q.maxH)fitText(q)}else q.set('shadow',o.shadow);
  if(o.type=='pdFrame'&&o.shape=='circle'){var m=Math.min(q.width,q.height);q.left+=(q.width-m)/2;q.top+=(q.height-m)/2;q.width=q.height=m}
  q.dirty=true;q.setCoords()}

function photoInto(o){pick(false,function(a){o.set({asset:a.id,zoom:1,ox:.5,oy:o.fit=='contain'?.5:.3});touchUp();ctx();panel()})}
function pan(o){panMode=o;if(o){o.lockMovementX=o.lockMovementY=true;toast('Drag the photo. Press the button again when done.')}else each(function(x){if(!x.lock)x.lockMovementX=x.lockMovementY=false});ctx()}

/* ---------- panels ---------- */
var TABS=[['tpl','Templates','form','Next: Details'],['form','Details','logos','Next: Logos'],['logos','Logos','bg','Next: Colours'],['bg','Colours','','Download'],['text','Text'],['photo','Photos'],['el','Elements'],['mine','Saved']];
function show(t){tab=t;root.classList.toggle('nopanel',!t);[].forEach.call(root.querySelectorAll('.pd-rail button'),function(b){b.classList.toggle('on',b.k==t);if(b.k==t&&b.scrollIntoView&&innerWidth<=760)b.parentNode.scrollLeft=b.offsetLeft-120});panel();fit();ctx()}
function panel(){var b=$('.pd-pb'),keep=b.k==tab?b.scrollTop:0;b.k=tab;b.textContent='';if(!tab)return;var t=TABS.filter(function(x){return x[0]==tab})[0]||['',tab=='layers'?'Layers':'Edit'];$('.pd-pt').textContent=t[1];
  var x=$('.pd-nx');x.hidden=!t[3];x.textContent=t[3]||'';x.onclick=function(){t[2]?show(t[2]):dlMenu()};
  PANELS[tab](b);b.scrollTop=keep;drawNext()}
var opened={};
function more(b,title,f){var d=h('details',{class:'pd-more'},h('summary',{text:title})),i=h('div');d.appendChild(i);function fill(){if(!i.firstChild)f(i)}if(opened[title]){d.open=true;fill()}d.addEventListener('toggle',function(){opened[title]=d.open;if(d.open){fill();drawNext()}});b.appendChild(d);return d}
function tiles(l){return h('div',{class:'pd-grid pd-tpls'},l.map(function(t){return h('button',{type:'button',class:'pd-tpl'+(t[3]?' on':''),onclick:t[2]},t[1],h('span',{text:t[0]}))}))}
function swatch(g,name,on,fn){var c=thumbs['b'+g.join()];if(!c){c=thumbs['b'+g.join()]=h('canvas',{width:120,height:120});var s=new fabric.StaticCanvas(null,{width:120,height:120,enableRetinaScaling:false});s.setZoom(1/9);s.add(new fabric.PdBack({left:0,top:0,width:1080,height:1080,paint:g[0],pat:g[1],pc:g[2],po:g[3]}));s.renderAll();c.getContext('2d').drawImage(s.lowerCanvasEl,0,0);s.dispose()}return h('button',{type:'button',class:on?'on':'','aria-label':name,title:name,onclick:fn},c)}
function logoTile(l,fn){return h('button',{type:'button',title:l[1],onclick:fn},h('i',{css:'background-image:url('+l[3]+')'}),h('span',{text:l[1]}))}
/* a logo goes to the chosen logo box, or the first empty one, or in as a new item */
function useLogo(a){decode(a).then(function(){if(!a.img){fail();return}var o=sel();if(!o||o.type!='pdFrame'||o.fit!='contain'||o.lock){o=null;walk(function(q){if(!o&&q.type=='pdFrame'&&q.fit=='contain'&&!q.asset&&q.visible&&!q.lock)o=q})}
  if(o){o.set({asset:a.id,zoom:1,ox:.5,oy:.5});cv.discardActiveObject();touchUp();ctx();panel();return}
  var k=Math.min(300/a.img.width,200/a.img.height);add(new fabric.PdFrame({shape:'free',fit:'contain',asset:a.id,width:a.img.width*k,height:a.img.height*k}));panel()})}
var PATN=[['','None'],['rays','Rays'],['mandala','Mandala'],['frame','Border'],['stars','Stars'],['fireworks','Fireworks'],['confetti','Confetti'],['bunting','Flags'],['spot','Spotlights'],['bokeh','Lights'],['swoosh','Corners'],['waves','Waves'],['geo','Triangles'],['mesh','Soft glow'],['honey','Honeycomb'],['rings','Rings'],['petals','Flowers'],['hearts','Hearts'],['splash','Splash'],['curtain','Curtain'],['snow','Snow'],['dots','Dots'],['lines','Squares'],['zigzag','Zigzag'],['stripes','Stripes']];
/* effect: name, best amount, colour with light text, colour with dark text */
var FXS=[['','None'],['shadow','Shadow',40,'#000000','#7a879b'],['hard','Hard shadow',45,'#000000','#f2c14e'],['3d','3D',40,'#5b2a00','#f2a93b'],['long','Long shadow',40,'#0a1a36','#c3cddb'],['outline','Outline',45,'#12294f','#f2a93b'],['double','Double outline',45,'#c62828','#f2c14e'],['sticker','Sticker',45,'#c62828','#f2c14e'],['glow','Glow',55,'#ffb03b','#ffd54d'],['neon','Neon',45,'#ff2fa0','#22d3ee'],['echo','Echo',45,'#b06ae0','#f2c14e'],['emboss','Raised',50,'#000000','#000000'],['hollow','Hollow',45,'#ffffff','#14203a']];
var LOOKS=[['0,0,0,0,','Original'],['12,12,12,0,','Bright'],['4,28,35,0,','Rich'],['6,-8,-25,0,','Soft'],['4,8,12,34,','Warm'],['4,8,8,-34,','Cool'],['8,-12,-45,40,','Vintage'],['0,10,-100,0,','Black & white'],['0,10,0,0,#0b1f4d|#cfe8ff','Blue'],['0,10,0,0,#2b1400|#ffe2a0','Gold']];
function setText(o,v){o.set('text',v);if(o.maxH&&!o.curve)fitText(o);else o.initDimensions();o.setCoords();cv.requestRenderAll();push()}
var PANELS={
tpl:function(b){
  b.appendChild(H4('How many people on the poster?'));
  b.appendChild(chips([1,2,3,4,5,10].map(function(n){return[n,''+n]}),people,function(n){people=n;if(fam0=='top')useTpl(topTpl(n,look));else panel()}));
  b.appendChild(tiles(LOOK.map(function(q,i){return[q.n,thumb(people+'/'+i,topTpl(people,i).d),function(){theme=-1;useTpl(topTpl(people,i))},fam0=='top'&&look==i]})));
  b.appendChild(H4('BC point posters'));
  function grid(g){return tiles(TPL.filter(function(t){return t.g==g}).map(function(t){return[t.n,thumb(t.n,t.d),function(){useTpl(t)}]}))}
  b.appendChild(grid('biz'))},
form:function(b){
  var g={},n=0;walk(function(o){if(o.slot&&/^(photo|name|id|txn|heading|sub|footer|body|line|tag|year|month)\d*$/.test(o.slot)){g[o.slot]=o;n++}});
  if(!n){b.appendChild(note('This poster has nothing to fill in. Pick a template first.'));return}
  function inp(o,en){var long=/^(body|sub|heading)$/.test(o.slot),smpl=samples()[o.text],i=h(long?'textarea':'input',long?{rows:'2'}:{type:'text'});i.value=o.text;i.setAttribute('aria-label',en);if(smpl)i.onfocus=function(){i.select()};i.oninput=function(){setText(o,i.value)};return i}
  function lab(o,en){return h('label',{class:'pd-f'},h('span',{text:en}),inp(o,en))}
  function ph(o){var a=ASSETS[o.asset];return h('button',{type:'button',class:'ph',title:'Add photo','aria-label':'Add photo',css:a?'background-image:url('+a.data+')':'',html:a?'':ic('photo'),onclick:function(){photoInto(o)}})}
  var many=!!g.name2;
  [['year','Big text'],['month','Month'],['tag','Small label'],['heading','Heading'],['sub','Second line'],['body','Message'],['footer','Bottom text']].forEach(function(k){if(g[k[0]])b.appendChild(lab(g[k[0]],k[1]))});
  for(var i=1;i<=12;i++){if(g['tag'+i])b.appendChild(lab(g['tag'+i],'Title '+i));if(g['line'+i])b.appendChild(lab(g['line'+i],'Line '+i))}
  if(many)more(b,'Fill all names from Excel',function(d){var ta=h('textarea',{rows:'3',placeholder:'Name, ID, District, Txns, Volume','aria-label':'Rows from Excel'});d.appendChild(note('In Excel, copy these columns in this order: Name, ID, District, Txns, Volume. Paste them here.'));d.appendChild(ta);d.appendChild(btn('form','Fill the poster',function(){excel(ta.value)},'pd-bt p',1))});
  for(i=1;i<=10;i++){var N=g['name'+i],I=g['id'+i],X=g['txn'+i],F1=g['photo'+i];if(!N&&!F1&&!I)continue;b.appendChild(H4(many?'Person '+i:'Name and photo'));
    b.appendChild(h('div',{class:'pd-pers',css:F1?'':'grid-template-columns:minmax(0,1fr)'},F1&&ph(F1),h('div',{},N&&inp(N,'Name'),I&&inp(I,fam0=='top'?'ID and district':'Address'),X&&inp(X,fam0=='top'?'Transactions':'Phone'))))}
},
logos:function(b){
  var o=sel(),box=o&&o.type=='pdFrame'&&o.fit=='contain',e=0;walk(function(q){if(q.type=='pdFrame'&&q.fit=='contain'&&!q.asset&&q.visible)e++});
  b.appendChild(note(box?'Pick a logo for the selected box.':e?'Pick a logo. It goes into the next empty logo box.':'Pick a logo to add it. To change one on the poster, select it first.'));
  b.appendChild(btn('up2','Upload your own logo',function(){pick(false,useLogo)},'pd-bt',1));
  [['c','CSC services'],['b','Banks'],['e','Electricity bills'],['l','Loans and insurance']].forEach(function(g){b.appendChild(H4(g[1]));b.appendChild(h('div',{class:'pd-logos'},LOGOS.filter(function(l){return l[2]==g[0]}).map(function(l){return logoTile(l,function(){useLogo(ASSETS['L'+l[0]])})})))});
  b.appendChild(note('Each logo belongs to its owner. Use only the logos of the services you really provide. Empty logo boxes do not show in the downloaded poster.'))},
bg:function(b){var k=back();if(!k)return;
  b.appendChild(btn('shuffle','Surprise me',shuffle,'pd-bt p',1));
  b.appendChild(H4('Change all colours'));b.appendChild(h('div',{class:'pd-pal'},PAL.map(function(p,i){return h('button',{type:'button',class:theme==i?'on':'',title:p.n,'aria-label':p.n,onclick:function(){useTheme(i)}},h('b',{},[p.p,p.a,p.c,p.h].map(function(c){return h('i',{css:'background:'+cssPaint(c)})})),h('span',{text:p.n}))})));
  b.appendChild(H4('Change only the background'));b.appendChild(h('div',{class:'pd-bgs'},BGS.map(function(g,i){return swatch(g,'Background '+(i+1),k.paint==g[0]&&k.pat==g[1]&&!k.asset,function(){readyBg(g);panel()})})));
  b.appendChild(H4('Your own photo behind'));b.appendChild(btn('up2',k.asset?'Change photo':'Upload photo',function(){pick(false,function(a){k.asset=a.id;k.pat='';if(!k.dim)k.dim=-35;touchUp();panel()})},'pd-bt',1));
  if(k.asset){b.appendChild(slide('Dark / light',-90,90,k.dim,function(v){k.dim=v}));b.appendChild(btn('del','Remove photo',function(){k.asset='';k.dim=0;touchUp();panel()},'pd-bt',1))}
  more(b,'Make your own background',function(d){
    d.appendChild(H4('Colour'));d.appendChild(colors(k.paint,function(c){k.paint=c;k.asset=''},GR.concat(GR2)));
    var q=k.paint.slice(0,2)=='g|'?k.paint.split('|'):['g',160,'#1d4480','#0a1a36'],c1=q[2],c2=q[q.length-1];function two(){k.paint='g|160|'+c1+'|'+c2;k.asset=''}
    d.appendChild(h('div',{class:'pd-r2'},h('span',{text:'Mix two colours'}),dot(c1,function(v){c1=v;two()}),dot(c2,function(v){c2=v;two()})));
    d.appendChild(H4('Design on top'));d.appendChild(chips(PATN,k.pat,function(v){k.pat=v;if(k.po<.1)k.po=.4;touchUp()}));
    d.appendChild(slide('Strength',0,100,k.po*100,function(v){k.po=v/100}));d.appendChild(H4('Design colour'));d.appendChild(colors(k.pc,function(c){k.pc=c||'#ffffff'}))})},
text:function(b){
  function mk(t,o){o=Object.assign({fontFamily:fam(o.f||'Montserrat'),fontWeight:700,textAlign:'center',lineHeight:1.12,width:Math.min(W*.8,800),fill:light(back().paint)?'#14203a':'#ffffff'},o);delete o.f;o.fill=textFill(o.fill);needFonts([[famName(o.fontFamily),o.fontWeight]]).then(function(){var x=new fabric.PdText(t,o);setFx(x);add(x);if(!TOUCH){x.enterEditing();x.selectAll()}show('edit')})}
  b.appendChild(btn('plus','Add text',function(){mk('Your text',{fontSize:64})},'pd-bt p',1));
  b.appendChild(H4('Ready styles'));
  [['Congratulations',{f:'Great Vibes',fontWeight:400,fontSize:120,fill:GOLD,fx:'shadow',fxc:'#000000',fxs:40},'background:#12294f;color:#f2c14e'],
   ['TOP PERFORMER',{f:'Anton',fontWeight:400,fontSize:110,fill:'#ffffff',fx:'3d',fxc:'#c62828',fxs:45},'background:#12294f;color:#fff;text-shadow:1px 1px #c62828,2px 2px #c62828,3px 3px #c62828'],
   ['BEST OFFER',{f:'Bangers',fontWeight:400,fontSize:120,fill:'g|180|#ffe45c|#ff8a00',fx:'double',fxc:'#c62828',fxs:45},'color:#ff8a00;-webkit-text-stroke:5px #c62828;paint-order:stroke'],
   ['Open Now',{f:'Pacifico',fontWeight:400,fontSize:110,fill:'#ffffff',fx:'neon',fxc:'#ff2fa0',fxs:50},'background:#1a0b45;color:#fff;text-shadow:0 0 9px #ff2fa0,0 0 3px #ff2fa0'],
   ['WE ARE OPEN',{f:'Montserrat',fontWeight:900,fontSize:52,fill:'#ffffff',bgc:'#c62828',bgp:40,bgr:100,width:470},'color:#c62828'],
   ['WINNER',{f:'Alfa Slab One',fontWeight:400,fontSize:120,fill:'#c62828',fx:'sticker',fxc:'#ffffff',fxs:55},'background:#cfe0ff;color:#c62828;-webkit-text-stroke:6px #fff;paint-order:stroke'],
   ['Special Award',{f:'Playfair Display',fontWeight:900,fontSize:90,fill:light(back().paint)?'#12294f':'#ffffff'},'color:#12294f'],
   ['STAR OF THE MONTH',{f:'Montserrat',fontWeight:900,fontSize:60,fill:GOLD,curve:45,width:760},'background:#5a0a1e;color:#f2c14e']
  ].forEach(function(s){b.appendChild(h('button',{type:'button',class:'pd-tx',text:s[0],css:'font:'+(s[1].fontWeight||700)+(s[0].length>15?' 19px/1.8 ':' 25px/1.5 ')+fam(s[1].f)+';'+s[2],onclick:function(){mk(s[0],Object.assign({},s[1]))}}))});
  b.appendChild(H4('Ready words'));
  b.appendChild(h('div',{class:'pd-chips'},['Best Performer','Star of the Month','Thank You','Contact us','Open today','Available here','Free service','Hearty congratulations'].map(function(t){return h('button',{type:'button',text:t,onclick:function(){mk(t,{fontSize:66})}})})))},
photo:function(b){
  b.appendChild(btn('up2','Upload photos',function(){pick(true,placeAsset)},'pd-bt p',1));
  b.appendChild(note('Your photos stay on this device. They are not sent anywhere.'));
  var l=Object.values(ASSETS).filter(function(a){return!a.hide}).sort(function(x,y){return y.t-x.t});
  if(l.length){b.appendChild(H4('Your photos'));b.appendChild(note('To put a photo in a frame, select the frame first, then the photo.'));b.appendChild(h('div',{class:'pd-ups'},l.map(function(a){return h('div',{},h('button',{type:'button',class:'im',css:'background-image:url('+a.data+')','aria-label':'Use this photo',onclick:function(){decode(a).then(placeAsset)}}),btn('x','Remove from this list',function(){a.hide=true;put('a',{id:a.id,data:a.data,hide:true,t:a.t});panel()},'x'))})))}
  b.appendChild(H4('Add a photo frame'));b.appendChild(shapes(['round','circle','leaf','hex','arch','heart','star','flower','shield','diamond','scallop','blob','octagon','drop','slant'],function(k){add(new fabric.PdFrame({shape:k,width:360,height:360,bw:8}))}))},
el:function(b){
  b.appendChild(H4('Shapes'));b.appendChild(shapes(['rect','round','pill','circle','star','burst','ribbon','tag','arrow','speech','heart','hex','shield','crown','tri','laurel','arcs','corners','scallop','blob'],function(k){var s={pill:[420,110],ribbon:[620,120],tag:[380,110],arrow:[300,200],crown:[260,170],speech:[420,300]}[k]||[280,280];add(new fabric.PdShape({kind:k,width:s[0],height:s[1],paint:'#1f5fd0'}))}));
  b.appendChild(h('div',{class:'pd-chips'},h('button',{type:'button',text:'Line',onclick:function(){add(new fabric.PdShape({kind:'rect',width:500,height:6,paint:light(back().paint)?'#14203a':'#ffffff'}))}}),h('button',{type:'button',text:'Rank badge',onclick:function(){add(new fabric.PdShape({kind:'burst',width:150,height:150,paint:MED[0],label:'1',lc:'#5b3a00',bw:4}))}})));
  [['Awards','\ud83c\udfc6 \ud83e\udd47 \ud83e\udd48 \ud83e\udd49 \ud83c\udfc5 \ud83d\udc51 \u2b50 \ud83c\udf1f \u2728 \ud83d\udcaf \ud83d\udd25 \ud83d\ude80 \ud83d\udc4f \ud83c\udfaf \ud83d\udcaa'],['Bank and work','\ud83c\udfe6 \ud83d\udcb0 \ud83d\udcb5 \ud83d\udcb3 \ud83e\ude99 \ud83d\udcf1 \u260e\ufe0f \ud83d\udccd \ud83d\udcc5 \u23f0 \u2705 \u274c \ud83d\udce2 \ud83d\udc49 \ud83e\udd1d \ud83d\udda8\ufe0f \ud83d\udcbb \ud83d\udd12 \ud83d\udcc8 \ud83e\uddfe'],['Celebration','\ud83c\udf89 \ud83c\udf8a \ud83c\udf82 \ud83c\udf81 \ud83c\udf88 \ud83d\udc90 \ud83c\udf38 \ud83c\udf3c \ud83e\ude94 \ud83c\udf86 \ud83e\ude81 \ud83c\udf3e \ud83c\uddee\ud83c\uddf3 \ud83d\ude4f \u2764\ufe0f']].forEach(function(g){b.appendChild(H4(g[0]));b.appendChild(h('div',{class:'pd-el'},g[1].split(' ').map(function(e){return h('button',{type:'button',text:e,onclick:function(){add(new fabric.PdText(e,{fontSize:150,width:190,textAlign:'center',fontFamily:fam('Montserrat')}))}})})))});
  b.appendChild(H4('QR code'));var i=h('input',{type:'text',placeholder:'Website link, phone number or UPI ID','aria-label':'Link, phone number or UPI ID for the QR code'});b.appendChild(i);
  b.appendChild(btn('plus','Make QR code',function(){var t=i.value.trim();if(!t){i.focus();return}qr(/^\d{10}$/.test(t)?'tel:+91'+t:/^[\w.\-]+@[a-z]+$/i.test(t)?'upi://pay?pa='+t:/^[\w\-]+(\.[\w\-]+)+(\/|$)/.test(t)?'https://'+t:t)},'pd-bt',1))},
layers:function(b){b.appendChild(note('The top one in this list is in front.'));var d=h('div',{class:'pd-ly'}),act=cv.getActiveObjects();
  cv.getObjects().slice().reverse().forEach(function(o){if(o.type=='pdBack')return;var nm=o.type=='pdText'?o.text.replace(/\n/g,' '):o.type=='pdFrame'?(o.fit=='contain'?'Logo':'Photo')+(o.slot?' '+o.slot.replace(/\D/g,''):''):o.type=='group'?'Group':'Shape'+(o.label?' '+o.label:'');
    d.appendChild(h('div',{class:act.indexOf(o)>=0?'on':''},h('button',{type:'button',class:'nm',html:ic(o.type=='pdText'?'text':o.type=='pdFrame'?'photo':o.type=='group'?'group':'el'),onclick:function(){if(!o.visible)return;cv.discardActiveObject();cv.setActiveObject(o);cv.requestRenderAll();panel()}},h('span',{text:nm})),
      btn('up','Forward',function(){cv.bringForward(o);touchUp();panel()},'ic'),btn('down','Backward',function(){cv.sendBackwards(o);var k=back();k&&cv.sendToBack(k);touchUp();panel()},'ic'),btn('eye',o.visible?'Hide':'Show',function(){o.visible=!o.visible;if(!o.visible)cv.discardActiveObject();touchUp();panel()},'ic'+(o.visible?'':' off')),btn(o.lock?'lock':'open',o.lock?'Unlock':'Lock',function(){setLock(o,!o.lock);touchUp();panel();ctx()},'ic'+(o.lock?'':' off'))))});b.appendChild(d)},
mine:function(b){
  b.appendChild(btn('save','Save this poster',function(){keepDesign(false)},'pd-bt p',1));if(cur!='auto')b.appendChild(btn('new','Save as a new copy',function(){keepDesign(true)},'pd-bt',1));
  b.appendChild(note('Saved on this device. Next month, open it and change only the names.'));
  var d=h('div',{class:'pd-grid'});b.appendChild(d);all('d').then(function(l){l.filter(function(x){return x.id!='auto'}).sort(function(x,y){return y.t-x.t}).forEach(function(x){var im=h('canvas',{width:300,height:300}),i=new Image();i.onload=function(){var k=Math.min(300/i.width,300/i.height);im.getContext('2d').drawImage(i,(300-i.width*k)/2,(300-i.height*k)/2,i.width*k,i.height*k)};i.src=x.th;
    var ask=false,db2=btn('del','Delete',function(){if(!ask){ask=true;db2.textContent='Delete for good?';return}rm('d',x.id).then(function(){if(cur==x.id)cur='auto';panel()})},'pd-bt',1);
    d.appendChild(h('div',{},h('button',{type:'button',class:'pd-tpl'+(cur==x.id?' on':''),css:'width:100%',onclick:function(){pushNow();needAssets(x.j).then(function(){cur=x.id;carry={};$('.pd-name').value=x.name;user=1;return load(x.j)})}},im,h('span',{text:x.name})),db2))})})},
edit:function(b){var o=sel();if(!o){b.appendChild(note('Select something on the poster first.'));return}
  var r=role(o),nsame=0;if(r&&STY[o.type])walk(function(q){if(q!=o&&q.type==o.type&&role(q)==r)nsame++});
  function alike(t){if(nsame)b.appendChild(btn('dup',t,function(){same(o)},'pd-bt',1))}
  function shadow(d){d.appendChild(slide('Shadow',0,60,o.shadow?o.shadow.blur:0,function(v){o.set('shadow',v?new fabric.Shadow({color:'rgba(0,0,0,.45)',blur:v,offsetX:0,offsetY:v*.4}):null)}))}
  var extra=function(){};
  if(o.type=='pdText'){
    var t=h('textarea',{rows:'2',id:'pd-txt','aria-label':'Text'});t.value=o.text;t.oninput=function(){setText(o,t.value)};b.appendChild(t);b.appendChild(fontSel(o));
    b.appendChild(slide('Size',8,300,o.fontSize,function(v){fsize(o,v)}));alike('Same style for all like this');
    b.appendChild(H4('Colour'));b.appendChild(colors(fillOf(o),function(c){o.set('fill',textFill(c||'#000000'))},GR));
    b.appendChild(H4('Effect'));b.appendChild(chips(FXS,o.fx,function(v){var f=FXS.filter(function(x){return x[0]==v})[0];o.fx=v;if(v){o.fxs=f[2];o.fxc=light(fillOf(o)||'#000000')?f[3]:f[4]}setFx(o);touchUp();panel()}));
    if(o.fx){b.appendChild(slide('Amount',5,100,o.fxs,function(v){o.fxs=v;setFx(o)}));if(o.fx!='emboss'&&!(o.fx=='hollow'&&/^#/.test(fillOf(o))))b.appendChild(colors(o.fxc,function(c){o.fxc=c||'#000000';setFx(o)}))}
    b.appendChild(H4('Box behind text'));b.appendChild(colors(o.bgc,function(c){var had=o.bgc;o.bgc=c;if(!had!=!c)setTimeout(panel)},GR,1));if(o.bgc){b.appendChild(slide('Box size',0,120,o.bgp,function(v){o.bgp=v}));b.appendChild(slide('Box corners',0,100,o.bgr,function(v){o.bgr=v}))}
    extra=function(d){d.appendChild(h('div',{class:'pd-chips'},h('button',{type:'button',text:'Italic',class:o.fontStyle=='italic'?'on':'',onclick:function(e){o.set('fontStyle',o.fontStyle=='italic'?'normal':'italic');o.initDimensions();e.currentTarget.classList.toggle('on');touchUp()}}),h('button',{type:'button',text:'Underline',class:o.underline?'on':'',onclick:function(e){o.set('underline',!o.underline);e.currentTarget.classList.toggle('on');touchUp()}}),h('button',{type:'button',text:'ALL CAPITALS',onclick:function(){t.value=o.text.toUpperCase();setText(o,t.value)}})));
      d.appendChild(slide('Curve',-100,100,o.curve,function(v){o.curve=Math.abs(v)<4?0:v}));d.appendChild(slide('Letter gap',-50,400,o.charSpacing,function(v){o.set('charSpacing',v);o.initDimensions()}));d.appendChild(slide('Line gap',70,250,o.lineHeight*100,function(v){o.set('lineHeight',v/100);o.initDimensions()}))};
  }else if(o.type=='pdFrame'){var lg=o.fit=='contain';
    b.appendChild(lg?btn('logo','Choose logo',function(){show('logos')},'pd-bt p',1):btn('up2',o.asset?'Change photo':'Add photo',function(){photoInto(o)},'pd-bt p',1));
    if(o.asset&&!lg)b.appendChild(slide('Zoom',100,400,o.zoom*100,function(v){o.zoom=v/100}));
    if(!lg){b.appendChild(H4('Frame shape'));b.appendChild(shapes(['round','circle','leaf','hex','arch','heart','star','flower','shield','scallop','blob','octagon','drop','slant','rect','free'],function(k){o.shape=k;o.r=null;if(k=='circle'){var m=Math.min(o.width,o.height);o.set({left:o.left+(o.width-m)/2,top:o.top+(o.height-m)/2,width:m,height:m});o.setCoords()}touchUp()}));
      alike('Same frame for all photos');
      if(o.asset){b.appendChild(H4('Photo look'));b.appendChild(chips(LOOKS,[o.bri,o.con,o.sat,o.warm,o.duo].join(),function(v){v=v.split(',');o.set({bri:+v[0],con:+v[1],sat:+v[2],warm:+v[3],duo:v[4]});touchUp();panel()}))}
      b.appendChild(H4('Border'));b.appendChild(slide('Thickness',0,40,o.bw,function(v){o.bw=v}));b.appendChild(colors(o.bc,function(c){o.bc=c||'#ffffff';if(!o.bw&&!o.frm)o.bw=8},GR));b.appendChild(chips([['','No extra line'],['double','Double'],['dash','Dashed'],['offset','Shifted']],o.frm,function(v){o.frm=v;if(v&&!o.bw&&/^#fff/i.test(o.bc))o.bc='#f2c14e';touchUp();panel()}))}
    if(o.asset){b.appendChild(btn('cut','Remove plain background',function(){cutBg(o)},'pd-bt',1));b.appendChild(note('Works when one plain colour, such as white, is behind the person or logo.'))}
    extra=function(d){if(o.asset&&!lg){d.appendChild(slide('Left / right',0,100,o.ox*100,function(v){o.ox=v/100}));d.appendChild(slide('Up / down',0,100,o.oy*100,function(v){o.oy=v/100}));d.appendChild(slide('Brightness',-60,60,o.bri,function(v){o.bri=v}));d.appendChild(slide('Contrast',-60,80,o.con,function(v){o.con=v}));d.appendChild(slide('Colour',-100,100,o.sat,function(v){o.sat=v}))}shadow(d)};
  }else if(o.type=='pdShape'){
    b.appendChild(H4('Colour'));b.appendChild(colors(o.paint,function(c){o.set('paint',c)},GR.concat(GR2.slice(0,9)),1));
    b.appendChild(H4('Shape'));b.appendChild(shapes(['rect','round','pill','circle','star','burst','hex','leaf','shield','ribbon'],function(k){o.set('kind',k);touchUp();panel()}));alike('Same style for all like this');
    var lb=h('input',{type:'text',maxlength:'6'});lb.value=o.label;lb.oninput=function(){o.label=lb.value;cv.requestRenderAll();push()};b.appendChild(h('label',{class:'pd-f'},h('span',{text:'Number or short text inside'}),lb));if(o.label)b.appendChild(colors(o.lc,function(c){o.lc=c||'#ffffff'}));
    b.appendChild(H4('Border'));b.appendChild(slide('Thickness',0,40,o.bw,function(v){o.bw=v}));b.appendChild(colors(o.bc,function(c){o.bc=c||'#ffffff';if(!o.bw)o.bw=6}));
    extra=function(d){if(o.kind=='round')d.appendChild(slide('Corners',0,Math.min(o.width,o.height)/2,o.r==null?Math.min(o.width,o.height)*.12:o.r,function(v){o.r=v}));shadow(d)};
  }
  b.appendChild(H4('Place on poster'));b.appendChild(h('div',{class:'pd-chips'},[['l','Left'],['c','Centre'],['r','Right'],['t','Top'],['m','Middle'],['b','Bottom']].map(function(p){return h('button',{type:'button',text:p[1],onclick:function(){alignTo(p[0])}})})));
  more(b,'More options',function(d){extra(d);
    if(o.type!='activeSelection'){d.appendChild(slide('See-through',0,95,100-o.opacity*100,function(v){o.set('opacity',1-v/100)}));d.appendChild(slide('Turn',-180,180,o.angle>180?o.angle-360:o.angle,function(v){o.rotate(v);o.setCoords()}))}
    d.appendChild(h('div',{class:'pd-chips'},[['Bring to front',function(){order(2)}],['Send to back',function(){order(-2)}],['Flip',function(){each(function(x){x.set('flipX',!x.flipX)});touchUp()}]].map(function(x){return h('button',{type:'button',text:x[0],onclick:x[1]})})))});
}};

function shapes(l,cb){var d=h('div',{class:'pd-el'});l.forEach(function(k){var c=h('canvas',{width:96,height:96}),x=c.getContext('2d');x.translate(6,6);if(k=='free'){x.strokeStyle='#566178';x.lineWidth=4;x.setLineDash([10,8]);x.strokeRect(0,6,84,72)}else{var q={ribbon:[84,34],pill:[84,40],tag:[84,38],arrow:[84,60],crown:[84,60]}[k]||[84,84];x.translate((84-q[0])/2,(84-q[1])/2);shapePath(x,k,q[0],q[1]);x.fillStyle='#2a4f8c';x.fill()}d.appendChild(h('button',{type:'button','aria-label':k=='free'?P('No frame'):k,title:k=='free'?P('No frame'):'',onclick:function(){cb(k)}},c))});return d}
function placeAsset(a){if(!a.img){fail();return}var o=sel();if(o&&o.type=='pdFrame'&&!o.lock){o.set({asset:a.id,zoom:1,ox:.5,oy:o.fit=='contain'?.5:.3});touchUp()}
  else{var k=Math.min(1,W*.5/a.img.width,H*.5/a.img.height);add(new fabric.PdFrame({shape:'free',asset:a.id,width:a.img.width*k,height:a.img.height*k}));cv.discardActiveObject();cv.requestRenderAll()}if(tab=='photo')panel()}
function needAssets(j){var ids=[];String(j).replace(/"asset":"(\w+)"/g,function(m,i){if(ASSETS[i])ids.push(decode(ASSETS[i]))});return Promise.all(ids)}
function keepDesign(copy){pushNow();var id=copy||cur=='auto'?'d'+Date.now():cur,c=render(300/Math.max(W,H)),n=$('.pd-name').value.trim()||P('Poster')+' '+new Date().toLocaleDateString('en-GB');$('.pd-name').value=n;
  put('d',{id:id,name:n,j:snap(),th:c.toDataURL('image/jpeg',.85),t:Date.now()}).then(function(){cur=id;autosave(snap());toast('Saved on this device.');if(tab=='mine')panel();else show('mine')},fail)}
function qr(t){(window.qrcode?Promise.resolve():script(CDN+'qrcode-generator@1.4.4/qrcode.js')).then(function(){var q=qrcode(0,'M');q.addData(unescape(encodeURIComponent(t)));q.make();var n=q.getModuleCount(),s=12,c=h('canvas');c.width=c.height=(n+8)*s;var x=c.getContext('2d');x.fillStyle='#fff';x.fillRect(0,0,c.width,c.width);x.fillStyle='#000';for(var i=0;i<n;i++)for(var k=0;k<n;k++)if(q.isDark(i,k))x.fillRect((k+4)*s,(i+4)*s,s,s);return addAsset(c.toDataURL('image/png'),true)}).then(function(a){add(new fabric.PdFrame({shape:'free',asset:a.id,width:260,height:260}))}).catch(fail)}
function cutBg(o){var a=ASSETS[o.asset];if(!a||!a.img)return;var c=h('canvas'),w=c.width=a.img.width,q=c.height=a.img.height,x=c.getContext('2d');x.drawImage(a.img,0,0);var d=x.getImageData(0,0,w,q),p=d.data,seen=new Uint8Array(w*q),st=[],i,n=0;
  var cs=[0,w-1,(q-1)*w,q*w-1],s=[0,1,2].map(function(k){return cs.map(function(z){return p[z*4+k]}).sort(function(m,l){return m-l})[1]});
  function near(z){var e=z*4;return p[e+3]<20||Math.abs(p[e]-s[0])+Math.abs(p[e+1]-s[1])+Math.abs(p[e+2]-s[2])<72}
  function go(z){if(!seen[z]&&near(z)){seen[z]=1;st.push(z)}}
  for(i=0;i<w;i++){go(i);go((q-1)*w+i)}for(i=0;i<q;i++){go(i*w);go(i*w+w-1)}
  while(st.length){var z=st.pop(),X=z%w;p[z*4+3]=0;n++;if(X)go(z-1);if(X<w-1)go(z+1);if(z>=w)go(z-w);if(z<w*(q-1))go(z+w)}
  if(n<w*q*.02){toast('No plain background was found in this photo.');return}
  x.putImageData(d,0,0);addAsset(c.toDataURL('image/png'),true).then(function(b){o.asset=b.id;if(o.shape!='free'&&o.fit!='contain')o.shape='free';touchUp();panel();toast('Background removed. Undo brings it back.')})}
function inr(v){var n=String(v||'').replace(/[,\s\u20b9]/g,'');return /^\d+(\.\d+)?$/.test(n)?Number(n).toLocaleString('en-IN',{maximumFractionDigits:0}):String(v||'').trim()}
function excel(t){var rows=t.split(/\r?\n/).filter(function(r){return r.trim()}).map(function(r){return r.split(r.indexOf('\t')>=0?'\t':/,(?!\d{2,3}(?:\D|$))/).map(function(c){return c.trim().replace(/^"|"$/g,'')})});
  if(rows.length&&/name|\u0c2a\u0c47\u0c30\u0c41/i.test(rows[0].join())&&!/\d{3}/.test(rows[0].join()))rows.shift();
  rows=rows.map(function(r){return r.length>3&&/^\d{1,2}$/.test(r[0])?r.slice(1):r});
  if(!rows.length){toast('Paste the rows from Excel first.');return}
  var n=0;rows.forEach(function(r,i){var N=find('name'+(i+1));if(!N)return;n++;function s(o,v){if(o&&v){o.set('text',v);fitText(o)}}s(N,r[0]);s(find('id'+(i+1)),[r[1],r[2]].filter(Boolean).join(' \u2022 '));s(find('txn'+(i+1)),[r[3]&&'Txns '+inr(r[3]),r[4]&&'Vol '+inr(r[4])].filter(Boolean).join(' \u2022 '))});
  touchUp();panel();toast(n+' people filled in.')}

/* ---------- start ---------- */
function ui(){
  root.innerHTML='';
  var nm=h('input',{type:'text',class:'pd-name','aria-label':P('Poster name'),placeholder:P('Poster name')});nm.onchange=function(){autosave(snap())};
  root.appendChild(h('div',{class:'pd-top'},nm,btn('undo','Undo',function(){step(-1)},'u'),btn('redo','Redo',function(){step(1)},'r'),btn('size','Size',sizeMenu,'',1),h('span',{class:'pd-sp'}),btn('full','Full screen',function(){document.fullscreenElement?document.exitFullscreen():root.requestFullscreen&&root.requestFullscreen().catch(function(){})},'wide'),btn('save','Save',function(){keepDesign(false)},'wide',1),btn('share','Share',share,'',innerWidth>760),btn('dl','Download',dlMenu,'pd-go',1)));
  var rail=h('div',{class:'pd-rail'});TABS.forEach(function(t){var b=btn(t[0],t[1],function(){show(tab==t[0]&&innerWidth<=760?'':t[0])},'',1);b.k=t[0];rail.appendChild(b)});root.appendChild(rail);
  root.appendChild(h('div',{class:'pd-panel'},h('div',{class:'pd-ph'},h('span',{class:'pd-pt'}),h('button',{type:'button',class:'pd-nx'}),btn('x','Close',function(){show('')})),h('div',{class:'pd-pb'})));
  root.appendChild(h('div',{class:'pd-main'},h('div',{class:'pd-ctx'}),h('div',{class:'pd-stage'},h('div',{class:'pd-hold'},h('canvas',{id:'pd-cv'}))),h('div',{class:'pd-zoom'},btn('minus','Zoom out',function(){zoom(1/1.25)}),h('button',{type:'button',class:'z',title:P('Fit'),onclick:function(){zoom(0)}}),btn('plus','Zoom in',function(){zoom(1.25)}))));
  root.appendChild(h('div',{class:'pd-load',html:L('Opening the poster designer…')}));
}
function events(){
  cv.on('selection:created',onSel);cv.on('selection:updated',onSel);cv.on('selection:cleared',onSel);
  function onSel(e){if(busy||exporting)return;if(brush){var g=brush,q=sel();brush=null;if(q&&q!=g&&q.type==g.type){restyle(q,g);touchUp();toast('Style copied.')}else if(q&&q!=g)toast('Pick the same kind of item: text to text, photo to photo.')}if(panMode&&sel()!=panMode){if(!panMode.lock)panMode.lockMovementX=panMode.lockMovementY=false;panMode=null}var a=sel();if(a&&a.type=='activeSelection')a.set({cornerStyle:'circle'});ctx();if(tab=='edit'||tab=='layers'||tab=='logos')panel()}
  cv.on('object:modified',function(e){var o=e.target;if(!o)return;if(o.type!='activeSelection')bake(o);guides=[];push();if(o.type=='pdText')ctx();if(tab=='edit'&&document.activeElement.id!='pd-txt')panel()});
  cv.on('text:changed',function(e){if(e.target.maxH&&!e.target.isEditing)fitText(e.target);push()});
  cv.on('text:editing:exited',function(e){var o=e.target;if(!o.text.trim()){cv.remove(o)}else if(o.maxH)fitText(o);cv.requestRenderAll();push()});
  cv.on('mouse:up',function(){guides=[];cv.requestRenderAll()});
  cv.on('mouse:dblclick',function(e){var o=e.target;if(!o)return;if(o.type=='pdFrame'){o.fit=='contain'?show('logos'):o.asset?pan(o):photoInto(o)}else if(o.type=='pdText'&&TOUCH)focusText()});
  cv.on('mouse:down',function(e){var p=cv.getPointer(e.e);if(panMode&&e.target==panMode)panMode._p=p;var o=e.target,now=Date.now();if(TOUCH&&o&&o==cv._lt&&now-cv._ld<350){if(o.type=='pdText')focusText();else if(o.type=='pdFrame'){o.fit=='contain'?show('logos'):o.asset?pan(o):0}}cv._lt=o;cv._ld=now});
  cv.on('mouse:move',function(e){var o=panMode;if(!o||!o._p)return;var p=cv.getPointer(e.e),im=ASSETS[o.asset]&&ASSETS[o.asset].img;if(!im)return;var w=o.width*o.scaleX,q=o.height*o.scaleY,s=Math[o.fit=='contain'?'min':'max'](w/im.width,q/im.height)*o.zoom,a=w-im.width*s,b=q-im.height*s;if(Math.abs(a)>1)o.ox=Math.max(0,Math.min(1,o.ox+(p.x-o._p.x)/a));if(Math.abs(b)>1)o.oy=Math.max(0,Math.min(1,o.oy+(p.y-o._p.y)/b));o._p=p;cv.requestRenderAll()});
  cv.on('mouse:up',function(){if(panMode&&panMode._p){panMode._p=null;push()}});
  function focusText(){show('edit');setTimeout(function(){var t=root.querySelector('#pd-txt');t&&t.focus()},60)}
  /* lines that show when an item meets the centre, an edge or another item */
  cv.on('object:moving',function(e){var o=e.target,b=o.getBoundingRect(true,true),t=7/Z,X=[0,W/2,W],Y=[0,H/2,H],inSel=cv.getActiveObjects();guides=[];
    cv.getObjects().forEach(function(q){if(q==o||q.type=='pdBack'||!q.visible||inSel.indexOf(q)>=0)return;var r=q.getBoundingRect(true,true);X.push(r.left,r.left+r.width/2,r.left+r.width);Y.push(r.top,r.top+r.height/2,r.top+r.height)});
    function best(L0,s,z){var m=null;L0.forEach(function(v){[0,.5,1].forEach(function(k){var d=v-(s+z*k);if(Math.abs(d)<t&&(!m||Math.abs(d)<Math.abs(m[0])))m=[d,v]})});return m}
    var x=best(X,b.left,b.width),y=best(Y,b.top,b.height);if(x){o.left+=x[0];guides.push([1,x[1]])}if(y){o.top+=y[0];guides.push([0,y[1]])}});
  cv.on('after:render',function(){if(!guides.length||exporting)return;var c=cv.contextContainer,r=cv.getRetinaScaling();c.save();c.setTransform(r,0,0,r,0,0);c.strokeStyle='#e0218a';c.lineWidth=1;c.beginPath();guides.forEach(function(g){var v=Math.round(g[1]*Z)+.5;if(g[0]){c.moveTo(v,0);c.lineTo(v,cv.height)}else{c.moveTo(0,v);c.lineTo(cv.width,v)}});c.stroke();c.restore()});
  var inside=true;document.addEventListener('pointerdown',function(e){inside=root.contains(e.target);var m=$('.pd-menu');if(m&&!m.contains(e.target)&&!(e.target.closest&&e.target.closest('.pd-top')))closeMenu()},true);
  function typing(){var a=document.activeElement,s=sel();return (a&&/^(INPUT|TEXTAREA|SELECT)$/.test(a.tagName)&&a.type!='range'&&a.type!='color')||(s&&s.isEditing)}
  document.addEventListener('keydown',function(e){if(!inside||typing())return;var k=e.key.toLowerCase(),m=e.ctrlKey||e.metaKey,a=sel();
    if(m&&k=='z'){e.preventDefault();step(e.shiftKey?1:-1)}else if(m&&k=='y'){e.preventDefault();step(1)}else if(m&&k=='s'){e.preventDefault();keepDesign(false)}
    else if(m&&k=='a'){e.preventDefault();cv.discardActiveObject();cv.setActiveObject(new fabric.ActiveSelection(cv.getObjects().filter(function(o){return o.type!='pdBack'&&!o.lock&&o.visible}),{canvas:cv}));cv.requestRenderAll()}
    else if(!a)return;else if(m&&k=='c')copySel();else if(m&&k=='x')copySel(del);else if(m&&k=='d'){e.preventDefault();paste(a,24)}else if(k=='delete'||k=='backspace'){e.preventDefault();del()}else if(k=='escape'){cv.discardActiveObject();cv.requestRenderAll()}
    else if(k.slice(0,5)=='arrow'){e.preventDefault();if(a.lock)return;var s=e.shiftKey?10:1;if(k=='arrowleft')a.left-=s;if(k=='arrowright')a.left+=s;if(k=='arrowup')a.top-=s;if(k=='arrowdown')a.top+=s;a.setCoords();touchUp()}});
  document.addEventListener('paste',function(e){if(!inside||typing())return;var f=[].filter.call(e.clipboardData.files||[],function(x){return /^image/.test(x.type)});if(f.length){e.preventDefault();takeFiles(f,placeAsset)}else if(clip){e.preventDefault();paste(clip,30)}});
  var st=$('.pd-stage');['dragenter','dragover'].forEach(function(n){st.addEventListener(n,function(e){e.preventDefault();st.classList.add('pd-drop')})});st.addEventListener('dragleave',function(){st.classList.remove('pd-drop')});
  st.addEventListener('drop',function(e){e.preventDefault();st.classList.remove('pd-drop');var t=cv.findTarget(e);if(t&&t.type=='pdFrame'){cv.setActiveObject(t)}else cv.discardActiveObject();takeFiles(e.dataTransfer.files,placeAsset)});
  st.addEventListener('mousedown',function(e){if(e.target==st||e.target.className=='pd-hold'){cv.discardActiveObject();cv.requestRenderAll()}});
  if(window.ResizeObserver)new ResizeObserver(function(){fit()}).observe(st);
  st.addEventListener('scroll',function(){cv.calcOffset()});addEventListener('scroll',function(){cv.calcOffset()},{passive:true});
  addEventListener('pagehide',function(){if(!busy)put('d',{id:'auto',name:$('.pd-name').value,cur:cur,j:snap(),t:Date.now()}).catch(function(){})});
}
function start(){
  setupFabric();cv=new fabric.Canvas('pd-cv',{preserveObjectStacking:true,selectionColor:'#1f5fd022',selectionBorderColor:'#1f5fd0',uniScaleKey:null,altActionKey:null,targetFindTolerance:TOUCH?8:2,stopContextMenu:true,fireRightClick:false});
  events();
  return dbOpen().then(function(){return Promise.all([all('a'),all('d')])}).catch(function(){return[[],[]]}).then(function(r){
    var used=r[1].map(function(d){return d.j}).join();r[0].forEach(function(a){if(a.hide&&used.indexOf(a.id)<0)rm('a',a.id).catch(function(){});else ASSETS[a.id]=a});
    LOGOS.forEach(function(l){ASSETS['L'+l[0]]={id:'L'+l[0],data:l[3],hide:true,t:0}});
    var au=r[1].filter(function(d){return d.id=='auto'})[0];
    if(!au)return useTpl(topTpl(5,0)).then(function(){hist=[hist[hi]];hi=0;topState()});
    return needAssets(au.j).then(function(){cur=au.cur||'auto';$('.pd-name').value=au.name||'';return load(au.j)}).catch(function(){return useTpl(topTpl(5,0))})
  }).then(function(){$('.pd-load').remove();fit();setTimeout(drawNext,60)});
}
ui();
for(var e0=root.parentElement;e0&&e0!=document.body;e0=e0.parentElement){e0.style.padding='0';e0.style.margin='0';e0.style.maxWidth='100%'}
cssReady=new Promise(function(r){document.head.appendChild(h('link',{rel:'stylesheet',href:FCSS,onload:r,onerror:r}));setTimeout(r,8000)});
function tall(){root.style.setProperty('--top',Math.round(root.getBoundingClientRect().top+scrollY)+'px')}tall();addEventListener('load',tall);addEventListener('resize',tall);
tab='tpl';root.querySelector('.pd-rail button').classList.add('on');
(window.fabric&&fabric.Textbox?Promise.resolve():script(CDN+'fabric@5.3.0/dist/fabric.min.js')).then(start).then(function(){panel();ctx()}).catch(function(e){if(window.console)console.error(e);var l=$('.pd-load');if(l)l.innerHTML=L('The poster designer could not open. Check the internet and refresh the page.')});
