/* ---------- drawing engine: shapes, backgrounds, photo frames, text ---------- */
var FONTS=['Montserrat','Poppins','Raleway','Oswald','Anton','Bebas Neue','Archivo Black','Alfa Slab One','Black Ops One','Rubik Mono One','Orbitron','Righteous','Bangers','Fredoka','Monoton','Playfair Display','Abril Fatface','Cinzel','Cinzel Decorative','Shrikhand','Lobster','Pacifico','Satisfy','Dancing Script','Great Vibes','Kaushan Script','Yellowtail','Permanent Marker','Teko','Bungee','Russo One','Titan One','Luckiest Guy','Lilita One','Passion One','Paytone One','Changa One','Fugaz One','Racing Sans One','Staatliches','Barlow Condensed','Exo 2','Audiowide','Rowdies','Bungee Shade','DM Serif Display','Yeseva One','Merriweather','Marcellus','Limelight','Courgette','Kalam','Caveat','Allura','Alex Brush','Parisienne','Sacramento'].map(function(n){return[n]}).concat(['Noto Sans Telugu','Noto Serif Telugu','Ramabhadra','Baloo Tammudu 2','Mandali','NTR','Suranna','Timmana','Tenali Ramakrishna','Dhurjati','Gidugu','Ramaraja','Suravaram','Sree Krushnadevaraya','Peddana','Ravi Prakash','Lakki Reddy'].map(function(n){return[n,1]}));
var WG={'Noto Sans Telugu':'400;700;900','Noto Serif Telugu':'400;700;900','Baloo Tammudu 2':'400;700',Montserrat:'400;700;900',Poppins:'400;700;900',Raleway:'400;700;900',Oswald:'400;700','Playfair Display':'400;700;900','Cinzel Decorative':'700',Cinzel:'700','Dancing Script':'700',Orbitron:'700',Fredoka:'600',Teko:'500;700','Barlow Condensed':'500;700','Exo 2':'500;800',Merriweather:'400;700',Kalam:'400;700',Caveat:'700',Rowdies:'400;700','Passion One':'400;700'};
var FCSS='https://fonts.googleapis.com/css2?'+FONTS.map(function(f){return 'family='+f[0].replace(/ /g,'+')+(WG[f[0]]?':wght@'+WG[f[0]]:'')}).join('&')+'&display=swap';
function fam(n){return '"'+n+'"'+(n=='Noto Sans Telugu'?'':',"Noto Sans Telugu"')+',sans-serif'}
function famName(s){return String(s).split(',')[0].replace(/"/g,'')}
var fontOk={},cssReady=Promise.resolve();
function needFonts(list){ /* list of [family name, weight] */
  var ps=[];
  list.concat([['Noto Sans Telugu',700]]).forEach(function(f){var k=f[0]+f[1];if(fontOk[k])return;
    ps.push(cssReady.then(function(){return document.fonts.load((f[1]||400)+' 40px "'+f[0]+'"','Aa1\u0c05\u0c15\u20b9')}).then(function(l){if(l.length)fontOk[k]=1},function(){}))});
  if(!ps.length)return Promise.resolve(false);
  return Promise.race([Promise.all(ps),new Promise(function(r){setTimeout(r,6000)})]).then(function(){fabric.util.clearFabricFontCache();return true});
}
function rnd(seed){var s=seed;return function(){s=(s*16807)%2147483647;return s/2147483647}}
/* a colour is '#rrggbb' or a gradient 'g|angle|c1|c2|...' */
function paint(ctx,f,w,h){
  if(!f||f.slice(0,2)!='g|')return f||'transparent';
  var p=f.split('|'),a=(+p[1]-90)*Math.PI/180,c=p.slice(2),L=Math.abs(w*Math.cos(a))+Math.abs(h*Math.sin(a)),x=Math.cos(a)*L/2,y=Math.sin(a)*L/2,
  g=ctx.createLinearGradient(w/2-x,h/2-y,w/2+x,h/2+y);
  c.forEach(function(k,i){g.addColorStop(i/(c.length-1),k)});return g;
}
function cssPaint(f){if(!f||f.slice(0,2)!='g|')return f||'transparent';var p=f.split('|');return 'linear-gradient('+p[1]+'deg,'+p.slice(2).join(',')+')'}
function poly(c,w,h,pts){pts.forEach(function(p,i){c[i?'lineTo':'moveTo'](p[0]*w,p[1]*h)});c.closePath()}
function rr(c,x,y,w,h,r){r=Math.max(0,Math.min(r,w/2,h/2));c.moveTo(x+r,y);c.arcTo(x+w,y,x+w,y+h,r);c.arcTo(x+w,y+h,x,y+h,r);c.arcTo(x,y+h,x,y,r);c.arcTo(x,y,x+w,y,r);c.closePath()}
function star(c,w,h,n,k){for(var i=0;i<n*2;i++){var a=Math.PI*i/n-Math.PI/2,r=i%2?k:1;c[i?'lineTo':'moveTo'](w/2+Math.cos(a)*r*w/2,h/2+Math.sin(a)*r*h/2)}c.closePath()}
function shapePath(c,k,w,h,r){
  c.beginPath();
  switch(k){
    case 'round':rr(c,0,0,w,h,r==null?Math.min(w,h)*.12:r);break;
    case 'pill':rr(c,0,0,w,h,Math.min(w,h)/2);break;
    case 'circle':c.ellipse(w/2,h/2,w/2,h/2,0,0,7);break;
    case 'tri':poly(c,w,h,[[.5,0],[1,1],[0,1]]);break;
    case 'diamond':poly(c,w,h,[[.5,0],[1,.5],[.5,1],[0,.5]]);break;
    case 'hex':poly(c,w,h,[[.5,0],[1,.25],[1,.75],[.5,1],[0,.75],[0,.25]]);break;
    case 'star':star(c,w,h,5,.45);break;
    case 'burst':star(c,w,h,18,.86);break;
    case 'spark':c.moveTo(w/2,0);c.quadraticCurveTo(w*.56,h*.44,w,h/2);c.quadraticCurveTo(w*.56,h*.56,w/2,h);c.quadraticCurveTo(w*.44,h*.56,0,h/2);c.quadraticCurveTo(w*.44,h*.44,w/2,0);break;
    case 'arrow':poly(c,w,h,[[0,.3],[.6,.3],[.6,0],[1,.5],[.6,1],[.6,.7],[0,.7]]);break;
    case 'ribbon':poly(c,w,h,[[0,0],[1,0],[.95,.5],[1,1],[0,1],[.05,.5]]);break;
    case 'tag':poly(c,w,h,[[0,0],[.88,0],[1,.5],[.88,1],[0,1]]);break;
    case 'crown':poly(c,w,h,[[0,.2],[.25,.55],[.5,0],[.75,.55],[1,.2],[.9,1],[.1,1]]);break;
    case 'shield':c.moveTo(0,h*.08);c.quadraticCurveTo(w*.3,h*.1,w/2,0);c.quadraticCurveTo(w*.7,h*.1,w,h*.08);c.bezierCurveTo(w,h*.65,w*.8,h*.85,w/2,h);c.bezierCurveTo(w*.2,h*.85,0,h*.65,0,h*.08);c.closePath();break;
    case 'heart':c.moveTo(w/2,h);c.bezierCurveTo(-w*.35,h*.45,w*.1,-h*.25,w/2,h*.22);c.bezierCurveTo(w*.9,-h*.25,w*1.35,h*.45,w/2,h);break;
    case 'speech':rr(c,0,0,w,h*.8,Math.min(w,h)*.14);poly(c,w,h,[[.18,.79],[.4,.79],[.2,1]]);break;
    case 'leaf':var q=Math.min(w,h)*.3;c.moveTo(q,0);c.lineTo(w,0);c.lineTo(w,h-q);c.quadraticCurveTo(w,h,w-q,h);c.lineTo(0,h);c.lineTo(0,q);c.quadraticCurveTo(0,0,q,0);c.closePath();break;
    case 'arch':c.moveTo(0,h);c.lineTo(0,Math.min(w/2,h));c.ellipse(w/2,Math.min(w/2,h),w/2,Math.min(w/2,h),0,Math.PI,0);c.lineTo(w,h);c.closePath();break;
    case 'flower':for(var i=0;i<8;i++){var a=i*Math.PI/4,x=w/2+Math.cos(a)*w*.32,y=h/2+Math.sin(a)*h*.32;c.moveTo(x+w*.18,y);c.ellipse(x,y,w*.18,h*.18,0,0,7)}c.moveTo(w*.85,h/2);c.ellipse(w/2,h/2,w*.35,h*.35,0,0,7);break;
    case 'octagon':poly(c,w,h,[[.29,0],[.71,0],[1,.29],[1,.71],[.71,1],[.29,1],[0,.71],[0,.29]]);break;
    case 'slant':poly(c,w,h,[[.16,0],[1,0],[.84,1],[0,1]]);break;
    case 'drop':var q=Math.min(w,h)/2;c.moveTo(q,0);c.lineTo(w-q,0);c.arcTo(w,0,w,q,q);c.lineTo(w,h);c.lineTo(q,h);c.arcTo(0,h,0,h-q,q);c.lineTo(0,q);c.arcTo(0,0,q,0,q);c.closePath();break;
    case 'scallop':case 'blob':for(var i=0;i<216;i++){var a=i*Math.PI/108,q=k=='blob'?.9+.07*Math.sin(2*a+.7)+.045*Math.cos(3*a+.4):.945+.055*Math.cos(12*a);c[i?'lineTo':'moveTo'](w/2+Math.cos(a)*q*w/2,h/2+Math.sin(a)*q*h/2)}c.closePath();break;
    case 'arcs':for(var i=0;i<3;i++){var a=i*Math.PI*2/3-1.2,z=a+1.75;c.moveTo(w/2+Math.cos(a)*w/2,h/2+Math.sin(a)*h/2);c.ellipse(w/2,h/2,w/2,h/2,0,a,z);c.ellipse(w/2,h/2,w*.455,h*.455,0,z,a,true);c.closePath()}break;
    case 'laurel':[-1,1].forEach(function(d){for(var i=0;i<11;i++){var a=Math.PI/2+d*(.2+i*.225),R=.43,s=.068*(1-i*.022);[-1,1].forEach(function(v){var x=w/2+Math.cos(a)*(R+v*.032)*w,y=h/2+Math.sin(a)*(R+v*.032)*h,t=a+d*(Math.PI/2-v*.5*1);c.moveTo(x+Math.cos(t)*w*s,y+Math.sin(t)*w*s);c.ellipse(x,y,w*s,w*s*.36,t,0,7)})}});break;
    case 'corners':[[0,0,1,1],[w,0,-1,1],[w,h,-1,-1],[0,h,1,-1]].forEach(function(p){var L=Math.min(w,h)*.22,t=Math.max(3,Math.min(w,h)*.022),X=p[0],Y=p[1],u=p[2],v=p[3];c.moveTo(X,Y);c.lineTo(X+u*L,Y);c.lineTo(X+u*L,Y+v*t);c.lineTo(X+u*t,Y+v*t);c.lineTo(X+u*t,Y+v*L);c.lineTo(X,Y+v*L);c.closePath()});break;
    default:c.rect(0,0,w,h);
  }
}
/* background patterns, all drawn with one colour */
var PATS={
  rays:function(c,w,h,col){c.fillStyle=col;var R=Math.hypot(w,h);for(var i=0;i<24;i++){var a=i*Math.PI/12;c.beginPath();c.moveTo(w/2,h*.45);c.lineTo(w/2+Math.cos(a)*R,h*.45+Math.sin(a)*R);c.lineTo(w/2+Math.cos(a+.13)*R,h*.45+Math.sin(a+.13)*R);c.fill()}},
  dots:function(c,w,h,col){c.fillStyle=col;c.beginPath();for(var y=20;y<h;y+=40)for(var x=20;x<w;x+=40){c.moveTo(x+4,y);c.arc(x,y,4,0,7)}c.fill()},
  stripes:function(c,w,h,col){c.strokeStyle=col;c.lineWidth=16;c.beginPath();for(var x=-h;x<w;x+=56){c.moveTo(x,h);c.lineTo(x+h,0)}c.stroke()},
  waves:function(c,w,h,col){c.fillStyle=col;[[.80,38,0],[.87,30,2],[.93,22,4]].forEach(function(q){c.beginPath();c.moveTo(0,h);for(var x=0;x<=w;x+=12)c.lineTo(x,h*q[0]+Math.sin(x/w*7+q[2])*q[1]);c.lineTo(w,h);c.fill()})},
  bokeh:function(c,w,h,col){var r=rnd(77);c.fillStyle=col;for(var i=0;i<46;i++){c.globalAlpha*=1;c.beginPath();c.arc(r()*w,r()*h,14+r()*70,0,7);c.save();c.globalAlpha=c.globalAlpha*(.15+r()*.4);c.fill();c.restore()}},
  stars:function(c,w,h,col){var r=rnd(31);c.fillStyle=col;for(var i=0;i<90;i++){var s=5+Math.pow(r(),3)*40;c.save();c.translate(r()*w,r()*h);shapePath(c,'spark',s,s);c.globalAlpha*=.35+r()*.65;c.fill();c.restore()}},
  confetti:function(c,w,h){var r=rnd(12),k=['#f94144','#f9c74f','#43aa8b','#4895ef','#f3722c','#ffffff','#e05cb5'];for(var i=0;i<130;i++){c.save();c.translate(r()*w,r()*h);c.rotate(r()*6);c.fillStyle=k[i%7];if(i%3)c.fillRect(0,0,7+r()*9,14+r()*12);else{c.beginPath();c.arc(0,0,4+r()*6,0,7);c.fill()}c.restore()}},
  snow:function(c,w,h,col){var r=rnd(5);c.fillStyle=col;c.beginPath();for(var i=0;i<170;i++){var x=r()*w,y=r()*h,s=1.5+r()*6;c.moveTo(x+s,y);c.arc(x,y,s,0,7)}c.fill()},
  mandala:function(c,w,h,col){c.strokeStyle=col;c.lineWidth=3;[[0,0],[w,0],[0,h],[w,h]].forEach(function(p){c.save();c.translate(p[0],p[1]);[[90,12,34],[150,16,40],[215,20,46],[285,28,46]].forEach(function(q){c.beginPath();c.arc(0,0,q[0]-q[2]/2,0,7);c.stroke();for(var i=0;i<q[1];i++){c.save();c.rotate(i*2*Math.PI/q[1]);c.beginPath();c.ellipse(q[0]+4,0,q[2]*.62,q[2]*.36,0,0,7);c.stroke();c.restore()}});c.restore()})},
  spot:function(c,w,h,col){[[.18,-.25],[.5,0],[.82,.25]].forEach(function(q){c.save();c.translate(w*q[0],-h*.03);c.rotate(-q[1]*1.2);var g=c.createLinearGradient(0,0,0,h*.95);g.addColorStop(0,col);g.addColorStop(1,col+'00');c.fillStyle=g;c.globalAlpha*=.7;c.beginPath();c.moveTo(-w*.02,0);c.lineTo(w*.02,0);c.lineTo(w*.2,h*.95);c.lineTo(-w*.2,h*.95);c.fill();c.restore()})},
  mesh:function(c,w,h,col){[[.1,.1,.6,col],[.95,.2,.55,'#ff4fa0'],[.15,.95,.6,'#22d3ee'],[.9,.9,.6,col],[.5,.5,.4,'#ffffff']].forEach(function(q,i){var R=q[2]*Math.max(w,h),g=c.createRadialGradient(w*q[0],h*q[1],0,w*q[0],h*q[1],R);g.addColorStop(0,q[3]);g.addColorStop(1,q[3]+'00');c.save();c.globalAlpha*=i==4?.25:.8;c.fillStyle=g;c.fillRect(0,0,w,h);c.restore()})},
  geo:function(c,w,h,col){var r=rnd(19),s=135;c.fillStyle=col;for(var y=0;y<h;y+=s)for(var x=0;x<w;x+=s)for(var i=0;i<2;i++){c.save();c.globalAlpha*=r();c.beginPath();c.moveTo(x,y+(i?s:0));c.lineTo(x+s,y+(i?s:0));c.lineTo(i?x+s:x,y+(i?0:s));c.fill();c.restore()}},
  honey:function(c,w,h,col){var s=74,r=rnd(8);c.strokeStyle=c.fillStyle=col;c.lineWidth=3;for(var j=0,y=-s;y<h+s;y+=s*.75,j++)for(var x=j%2?-s*.43:-s*.86;x<w+s;x+=s*.87){c.save();c.translate(x,y);shapePath(c,'hex',s*.87,s);c.stroke();if(r()>.82){c.globalAlpha*=.45;c.fill()}c.restore()}},
  rings:function(c,w,h,col){c.strokeStyle=col;[[0,0],[w,h]].forEach(function(p){for(var i=1;i<9;i++){c.lineWidth=2+i*1.4;c.beginPath();c.arc(p[0],p[1],i*62,0,7);c.stroke()}})},
  swoosh:function(c,w,h,col){c.fillStyle=col;[[.36,.5],[.28,.75],[.2,1]].forEach(function(q){c.save();c.globalAlpha*=q[1];for(var i=0;i<2;i++){c.beginPath();c.moveTo(0,0);c.lineTo(w*q[0]*1.5,0);c.quadraticCurveTo(w*q[0]*.35,h*q[0]*.35,0,h*q[0]*1.2);c.fill();c.translate(w,h);c.rotate(Math.PI)}c.restore()})},
  fireworks:function(c,w,h,col){var r=rnd(44),k=[col,'#ff6b9a','#5fe3ff','#fff3b0','#a7ff83'];[[.16,.16,150],[.84,.13,170],[.5,.07,90],[.08,.55,100],[.93,.5,110],[.2,.88,110],[.8,.9,130]].forEach(function(q,n){c.strokeStyle=c.fillStyle=k[n%5];for(var i=0;i<28;i++){var a=i*Math.PI/14,R=q[2]*(.75+r()*.35);c.lineWidth=2.5;c.beginPath();c.moveTo(w*q[0]+Math.cos(a)*R*.3,h*q[1]+Math.sin(a)*R*.3);c.lineTo(w*q[0]+Math.cos(a)*R*.88,h*q[1]+Math.sin(a)*R*.88);c.stroke();c.beginPath();c.arc(w*q[0]+Math.cos(a)*R,h*q[1]+Math.sin(a)*R,4,0,7);c.fill()}})},
  bunting:function(c,w,h,col){var k=['#f94144','#f9c74f','#43aa8b','#4895ef','#f3722c',col];[[0,130],[60,215]].forEach(function(q,n){c.strokeStyle=col;c.lineWidth=3;c.beginPath();c.moveTo(0,q[0]);c.quadraticCurveTo(w/2,q[1]*2-q[0],w,q[0]);c.stroke();for(var i=0;i<15;i++){var t=(i+.5)/15,x=t*w,y=q[0]+2*t*(1-t)*(q[1]*2-2*q[0]);c.fillStyle=k[(i+n*2)%6];c.beginPath();c.moveTo(x-25,y);c.lineTo(x+25,y);c.lineTo(x,y+52);c.fill()}})},
  zigzag:function(c,w,h,col){c.strokeStyle=col;c.lineWidth=9;for(var y=20;y<h+40;y+=56){c.beginPath();for(var x=0,i=0;x<=w+40;x+=40,i++)c[i?'lineTo':'moveTo'](x,y+(i%2?-24:0));c.stroke()}},
  lines:function(c,w,h,col){c.strokeStyle=col;c.lineWidth=1.5;c.beginPath();for(var x=54;x<w;x+=54){c.moveTo(x,0);c.lineTo(x,h)}for(var y=54;y<h;y+=54){c.moveTo(0,y);c.lineTo(w,y)}c.stroke()},
  curtain:function(c,w,h){for(var x=0;x<w;x+=w/12){var g=c.createLinearGradient(x,0,x+w/12,0);g.addColorStop(0,'#000');g.addColorStop(.5,'rgba(255,255,255,.55)');g.addColorStop(1,'#000');c.fillStyle=g;c.fillRect(x,0,w/12+1,h)}},
  hearts:function(c,w,h,col){var r=rnd(61);c.fillStyle=col;for(var i=0;i<46;i++){var s=16+r()*50;c.save();c.translate(r()*w,r()*h);c.rotate(r()-.5);shapePath(c,'heart',s,s);c.globalAlpha*=.3+r()*.7;c.fill();c.restore()}},
  petals:function(c,w,h,col){var r=rnd(23);for(var i=0;i<40;i++){var s=22+r()*52;c.save();c.translate(r()*w,r()*h);c.rotate(r()*6);shapePath(c,'flower',s,s);c.globalAlpha*=.35+r()*.65;c.fillStyle=col;c.fill();c.beginPath();c.arc(s/2,s/2,s*.13,0,7);c.fillStyle='#ffd54d';c.fill();c.restore()}},
  splash:function(c,w,h){var r=rnd(3),k=['#ff3d7f','#ffb400','#22c55e','#3b82f6','#a855f7','#ff6a00'];for(var i=0;i<22;i++){var e=r()<.5,x=e?(r()<.5?r()*.16:1-r()*.16):r(),y=e?r():(r()<.5?r()*.14:1-r()*.14),R=30+r()*95;c.fillStyle=k[i%6];c.save();c.globalAlpha*=.75;c.beginPath();c.arc(x*w,y*h,R*.5,0,7);c.fill();for(var j=0;j<9;j++){var a=r()*7,d=R*(.5+r()*.7);c.beginPath();c.arc(x*w+Math.cos(a)*d,y*h+Math.sin(a)*d,3+r()*R*.17,0,7);c.fill()}c.restore()}},
  frame:function(c,w,h,col){c.strokeStyle=col;c.lineWidth=5;c.strokeRect(26,26,w-52,h-52);c.lineWidth=2;c.strokeRect(38,38,w-76,h-76);c.fillStyle=col;[[32,32],[w-32,32],[32,h-32],[w-32,h-32]].forEach(function(p){c.save();c.translate(p[0]-17,p[1]-17);shapePath(c,'diamond',34,34);c.fill();c.restore()})}
};
var ASSETS={}; /* id -> {id,data,img,hide} */
var fxCache={};
function photo(o){ /* photo with brightness, contrast, colour applied */
  var a=ASSETS[o.asset];if(!a||!a.img)return null;
  if(!o.bri&&!o.con&&!o.sat&&!o.warm&&!o.duo)return a.img;
  var k=[o.asset,o.bri,o.con,o.sat,o.warm,o.duo].join();if(fxCache[o.asset]&&fxCache[o.asset].k==k)return fxCache[o.asset].c;
  var c=document.createElement('canvas');c.width=a.img.width;c.height=a.img.height;var x=c.getContext('2d');x.drawImage(a.img,0,0);
  var d=x.getImageData(0,0,c.width,c.height),p=d.data,b=o.bri*1.3,m=1+o.con/100,s=1+o.sat/100,i,g,t=o.warm*.5,u=o.duo&&o.duo.split('|').map(function(k){return[1,3,5].map(function(n){return parseInt(k.substr(n,2),16)})});
  for(i=0;i<p.length;i+=4){g=p[i]*.3+p[i+1]*.59+p[i+2]*.11;for(var j=0;j<3;j++)p[i+j]=u?u[0][j]+(u[1][j]-u[0][j])*Math.max(0,Math.min(1,((g-128)*m+128+b)/255)):((g+(p[i+j]-g)*s)-128)*m+128+b+(j==0?t:j==2?-t:0)}
  x.putImageData(d,0,0);fxCache[o.asset]={k:k,c:c};return c;
}
function setupFabric(){
  var P=fabric.Object.prototype;
  P.set({transparentCorners:false,cornerColor:'#fff',cornerStrokeColor:'#1f5fd0',borderColor:'#1f5fd0',cornerStyle:'circle',cornerSize:TOUCH?17:12,touchCornerSize:34,borderScaleFactor:2,objectCaching:false});
  if(window.Intl&&Intl.Segmenter){var sg=new Intl.Segmenter('te',{granularity:'grapheme'});fabric.util.string.graphemeSplit=function(t){var r=[];for(var s of sg.segment(t))r.push(s.segment);return r}}
  function cls(n,def,props,draw){
    fabric[n]=fabric.util.createClass(fabric.Object,Object.assign({type:n.charAt(0).toLowerCase()+n.slice(1),strokeWidth:0,
      toObject:function(p){return this.callSuper('toObject',props.concat(p||[]))},shouldCache:function(){return false},
      _render:function(c){var sx=this.scaleX||1,sy=this.scaleY||1,w=this.width*sx,h=this.height*sy;c.save();c.scale(1/sx,1/sy);c.translate(-w/2,-h/2);draw.call(this,c,w,h);c.restore()}},def));
    fabric[n].fromObject=function(o,cb){var k=new fabric[n](o);cb&&cb(k);return k};
  }
  cls('PdShape',{kind:'rect',r:null,paint:'#1f5fd0',bw:0,bc:'#ffffff',label:'',lc:'#ffffff'},['kind','r','paint','bw','bc','label','lc'],function(c,w,h){
    shapePath(c,this.kind,w,h,this.r);if(this.paint){c.fillStyle=paint(c,this.paint,w,h);c.fill()}
    if(this.paint)c.shadowColor='transparent';
    if(this.bw){c.lineWidth=this.bw;c.strokeStyle=this.bc;c.lineJoin='round';c.stroke()}
    if(this.label){var s=Math.min(w,h)*(this.label.length>2?.34:.5);c.fillStyle=this.lc;c.font='900 '+s+'px "Montserrat","Noto Sans Telugu",sans-serif';c.textAlign='center';c.textBaseline='middle';c.fillText(this.label,w/2,h*(this.kind=='crown'?.68:.53))}
  });
  cls('PdBack',{paint:'#12294f',pat:'',pc:'#ffffff',po:.15,asset:'',dim:0,selectable:false,evented:false},['paint','pat','pc','po','asset','dim'],function(c,w,h){
    c.fillStyle=paint(c,this.paint,w,h);c.fillRect(0,0,w,h);
    var a=ASSETS[this.asset];if(a&&a.img){var s=Math.max(w/a.img.width,h/a.img.height),x=a.img.width*s,y=a.img.height*s;c.drawImage(a.img,(w-x)/2,(h-y)/2,x,y)}
    if(this.dim){c.fillStyle=(this.dim<0?'rgba(0,0,0,':'rgba(255,255,255,')+Math.abs(this.dim)/100+')';c.fillRect(0,0,w,h)}
    if(PATS[this.pat]){c.save();c.beginPath();c.rect(0,0,w,h);c.clip();c.globalAlpha*=this.po;PATS[this.pat](c,w,h,this.pc);c.restore()}
  });
  cls('PdFrame',{shape:'round',r:null,asset:'',zoom:1,ox:.5,oy:.5,fit:'cover',bw:0,bc:'#ffffff',bri:0,con:0,sat:0,warm:0,duo:'',frm:'',hint:'',shd:0},['shape','r','asset','zoom','ox','oy','fit','bw','bc','bri','con','sat','warm','duo','frm','hint','shd'],function(c,w,h){
    var im=photo(this),free=this.shape=='free';
    if(!im&&exporting&&this.fit=='contain')return;
    if(!im){
      shapePath(c,free?'round':this.shape,w,h,this.r);c.fillStyle=this.fit=='contain'?'#eef2f8':'#d5dde9';c.fill();c.shadowColor='transparent';
      if(this.fit=='contain'){c.setLineDash([9,7]);c.lineWidth=2;c.strokeStyle='#8798b3';c.stroke();c.setLineDash([]);
        c.fillStyle='#4b5d7a';var fs=Math.min(h*.26,w/6);c.font='700 '+fs+'px "Noto Sans Telugu",sans-serif';c.textAlign='center';c.textBaseline='middle';c.fillText(this.hint||'+ Logo',w/2,h/2)}
      else{c.save();c.clip();c.fillStyle='#a3b1c6';var m=Math.min(w,h);c.beginPath();c.arc(w/2,h/2-m*.1,m*.19,0,7);c.fill();c.beginPath();c.ellipse(w/2,h/2+m*.5,m*.38,m*.36,0,0,7);c.fill();
        if(!exporting&&!this.shd){c.fillStyle='#fff';c.beginPath();c.arc(w/2,h/2+m*.32,m*.1,0,7);c.fill();c.strokeStyle='#1f5fd0';c.lineWidth=m*.022;c.beginPath();c.moveTo(w/2-m*.05,h/2+m*.32);c.lineTo(w/2+m*.05,h/2+m*.32);c.moveTo(w/2,h/2+m*.27);c.lineTo(w/2,h/2+m*.37);c.stroke()}
        c.restore()}
    }else{
      var s=Math[this.fit=='contain'?'min':'max'](w/im.width,h/im.height)*this.zoom,x=im.width*s,y=im.height*s;
      c.save();
      if(!free){shapePath(c,this.shape,w,h,this.r);if(this.shadow){c.fillStyle='#fff';c.fill();c.shadowColor='transparent'}c.clip()}
      else if(this.fit!='contain'&&(x>w+1||y>h+1)){c.shadowColor='transparent';c.beginPath();c.rect(0,0,w,h);c.clip()}
      c.drawImage(im,(w-x)*this.ox,(h-y)*this.oy,x,y);c.restore();
    }
    if(this.shd){c.save();c.shadowColor='transparent';shapePath(c,free?'rect':this.shape,w,h,this.r);var sg=c.createLinearGradient(0,h*(1-this.shd),0,h);sg.addColorStop(0,'rgba(0,0,0,0)');sg.addColorStop(.45,'rgba(0,0,0,.72)');sg.addColorStop(1,'rgba(0,0,0,.92)');c.fillStyle=sg;c.fill();c.restore()}
    if(this.bw){c.shadowColor='transparent';shapePath(c,free?'rect':this.shape,w,h,this.r);c.lineWidth=this.bw;c.strokeStyle=paint(c,this.bc,w,h);c.lineJoin='round';c.stroke()}
    if(this.frm){c.shadowColor='transparent';var m=Math.min(w,h),g=m*.05+this.bw/2;c.strokeStyle=paint(c,this.bc,w,h);c.lineJoin='round';
      if(this.frm=='double'||this.frm=='dash'){c.save();c.translate(-g,-g);c.lineWidth=Math.max(2,m*.014);if(this.frm=='dash'){c.setLineDash([m*.04,m*.03]);c.lineWidth*=1.6}shapePath(c,free?'rect':this.shape,w+2*g,h+2*g,this.r==null?null:this.r+g);c.stroke();c.restore()}
      if(this.frm=='offset'){c.save();c.globalCompositeOperation='source-over';c.lineWidth=Math.max(3,m*.022);c.translate(g,g);shapePath(c,free?'rect':this.shape,w,h,this.r);c.stroke();c.restore()}}
  });
  var TX=['curve','fx','fxc','fxs','bgc','bgp','bgr','maxH','size0'];
  var asc=/^[\u0000-\u024f\u2010-\u203a\u20b9]*$/;
  fabric.PdText=fabric.util.createClass(fabric.Textbox,{type:'pdText',curve:0,fx:'',fxc:'#0a1a36',fxs:40,bgc:'',bgp:30,bgr:30,maxH:0,size0:0,paintFirst:'stroke',strokeLineJoin:'round',strokeUniform:true,
    toObject:function(p){return this.callSuper('toObject',TX.concat(p||[]))},
    _setTextStyles:function(c,s,f){c.textBaseline='alphabetic';c.font=this._getFontDeclaration(s,f)},
    shouldCache:function(){return false},needsItsOwnCache:function(){return false},
    _measureWord:function(w,l,o){var t=w.join('');if(asc.test(t))return this.callSuper('_measureWord',w,l,o);
      var c=fabric.util.createCanvasElement().getContext('2d');c.font=this._getFontDeclaration();return c.measureText(t).width+this._getWidthOfCharSpacing()*w.length},
    /* Telugu letters join, so a line is measured whole and the letter boxes are fitted to it */
    _measureLine:function(i){var r=this.callSuper('_measureLine',i),t=this._textLines[i].join('');
      if(!t||asc.test(t)||this.charSpacing||!r.width)return r;
      var c=fabric.util.createCanvasElement().getContext('2d');c.font=this._getFontDeclaration();var w=c.measureText(t).width,k=w/r.width;
      this.__charBounds[i].forEach(function(b){b.left*=k;b.width*=k;b.kernedWidth*=k});r.width=w;return r},
    _render:function(c){
      var me=this,F0=this.fill,S0=this.stroke,W0=this.strokeWidth,z=this.fontSize,k=this.fxs/100,x=this.fxc,F=F0,i,n;
      /* a gradient is laid over the real height, so tails such as g are not cut */
      if(F0&&F0.colorStops){var q=F0.coords;F=new fabric.Gradient({type:'linear',gradientUnits:'pixels',coords:{x1:q.x1*this.width,y1:q.y1*this.height,x2:q.x2*this.width,y2:q.y2*this.height},colorStops:F0.colorStops})}
      function off(){c.shadowColor='transparent'}
      function pass(f,s,w,dx,dy,al){c.save();if(al!=null)c.globalAlpha*=al;c.translate(dx||0,dy||0);
        if(me.curve)me._arc(c,f===F&&F0.colorStops?F0:f,s,w);else{me.fill=f;me.stroke=s;me.strokeWidth=w||0;me.callSuper('_render',c)}c.restore()}
      function hol(f,s,w){pass(f,s,w)}
      if(this.bgc){var p=z*this.bgp/100,w=this.width+p*2,h=this.height+p*1.1;c.save();c.translate(-w/2,-h/2);c.beginPath();rr(c,0,0,w,h,Math.min(w,h)/2*this.bgr/100);c.fillStyle=paint(c,this.bgc,w,h);c.fill();c.restore();if(this.fx!='glow'&&this.fx!='shadow')off()}
      switch(this.fx){
        case '3d':n=Math.max(2,Math.round(z*k/6));for(i=n;i>0;i--){pass(x,null,0,i*.55,i);off()}pass(F);break;
        case 'long':n=Math.max(4,Math.round(z*k*1.3));var st=Math.max(1,n/90);for(i=n;i>0;i-=st){pass(x,null,0,i,i);off()}pass(F);break;
        case 'hard':pass(x,null,0,z*.16*k,z*.16*k);pass(F);break;
        case 'echo':for(i=3;i>0;i--)pass(x,null,0,z*.2*k*i,z*.2*k*i,.75-i*.18);pass(F);break;
        case 'outline':pass(null,x,Math.max(1,z*.28*k));pass(F);break;
        case 'double':pass(null,x,Math.max(3,z*.46*k));pass(null,'#ffffff',Math.max(1.5,z*.22*k));pass(F);break;
        case 'sticker':pass(null,x,Math.max(3,z*.42*k));off();pass(F);break;
        case 'hollow':/* the line is drawn round the letters, then the letters are cut out, so joined strokes do not show */
          var tr=c.getTransform(),q=Math.min(4,Math.hypot(tr.a,tr.b)||1),pw=this.width*1.5+z*2,ph=this.height*2+z*2+(this.curve?this.width:0),oc=document.createElement('canvas');oc.width=Math.ceil(pw*q);oc.height=Math.ceil(ph*q);var o2=oc.getContext('2d'),c0=c;o2.scale(q,q);o2.translate(pw/2,ph/2);
          c=o2;hol(null,typeof F0=='string'?F0:x,Math.max(1.5,z*.13*k));o2.globalCompositeOperation='destination-out';hol('#000',null,0);c=c0;c.drawImage(oc,-pw/2,-ph/2,pw,ph);break;
        case 'neon':pass(null,x,Math.max(2,z*.1*k+1));pass(null,x,Math.max(2,z*.1*k+1));off();pass(F);break;
        case 'emboss':pass('#ffffff',null,0,-z*.035*k-1,-z*.035*k-1,.75);pass('#000000',null,0,z*.035*k+1,z*.035*k+1,.55);pass(F);break;
        case 'glow':pass(F);pass(F);off();pass(F);break;
        default:pass(F);
      }
      this.fill=F0;this.stroke=S0;this.strokeWidth=W0},
    /* one line of text bent along a circle */
    _arc:function(c,f,s,w){
      var t=this.text.replace(/\n/g,' '),z=this.fontSize,g=fabric.util.string.graphemeSplit(t),gap=this._getWidthOfCharSpacing(),self=this;c.font=this._getFontDeclaration();c.textAlign='center';c.textBaseline='alphabetic';c.lineJoin='round';
      var ws=g.map(function(k){return c.measureText(k).width+gap}),T=ws.reduce(function(m,k){return m+k},0),up=this.curve>0?1:-1,A=Math.abs(this.curve)/100*Math.PI*1.5,R=T/A,at=-T/2;
      if(f&&f.colorStops){var G=c.createLinearGradient(0,-z*.85,0,z*.2);f.colorStops.forEach(function(k){G.addColorStop(k.offset,k.color)});f=G}
      var sag=R*(1-Math.cos(Math.min(A,2*Math.PI)/2));
      g.forEach(function(k,i){var a=(at+ws[i]/2)/R;at+=ws[i];c.save();c.translate(Math.sin(a)*R,up*(R-Math.cos(a)*R)-up*sag/2+z*.32);c.rotate(a*up);
        if(s&&w){c.lineWidth=w;c.strokeStyle=s;c.strokeText(k,0,0)}if(f){c.fillStyle=f;c.fillText(k,0,0)}c.restore()})}
  });
  fabric.PdText.fromObject=function(o,cb){var k=fabric.util.object.clone(o);k.styles={};return fabric.Object._fromObject('PdText',k,cb,'text')};
  ['mt','mb'].forEach(function(k){fabric.PdText.prototype.controls=Object.assign({},fabric.PdText.prototype.controls);});
  delete fabric.PdText.prototype.controls.mt;delete fabric.PdText.prototype.controls.mb;
}
/* text colours can be gradients too */
function textFill(f){if(!f||f.slice(0,2)!='g|')return f;var p=f.split('|'),c=p.slice(2),a=+p[1]%180;
  return new fabric.Gradient({type:'linear',gradientUnits:'percentage',coords:a==90?{x1:0,y1:0,x2:1,y2:0}:{x1:0,y1:0,x2:0,y2:1},colorStops:c.map(function(k,i){return{offset:i/(c.length-1),color:k}})})}
function setFx(o){ /* turn fx, fxc, fxs into fabric shadow and stroke */
  var s=o.fxs/100,z=o.fontSize;o.set({shadow:null,stroke:null,strokeWidth:0});
  function sh(b,x,y,c){o.set('shadow',new fabric.Shadow({color:c||o.fxc,blur:b,offsetX:x,offsetY:y}))}
  if(o.fx=='shadow')sh(z*.16*s,z*.1*s,z*.12*s);if(o.fx=='glow'||o.fx=='neon')sh(z*1.1*s+4,0,0);if(o.fx=='sticker')sh(z*.2,0,z*.08,'rgba(0,0,0,.45)');
}
function fitText(o){ /* keep a name inside its card */
  if(!o.maxH)return;o.fontSize=o.size0||o.fontSize;o.initDimensions();
  while(o.height>o.maxH&&o.fontSize>9){o.fontSize-=1;o.initDimensions()}
  setFx(o);o.setCoords();
}
