/* ---------- templates, drawn on 1080 x 1080 ---------- */
var GOLD='g|180|#fff3b0|#f2c14e|#b9770e',SILVER='g|180|#ffffff|#c3cddb|#8794a8',ROSE='g|180|#ffe3dc|#e8a08f|#a8503f',RED='#c62828';
function T(slot,text,x,y,w,size,o){o=o||{};return Object.assign({_:'t',slot:slot,text:text,left:x,top:y,width:w,fontSize:size,textAlign:'center',lineHeight:1.12,fontWeight:700},o,{fontFamily:fam(o.f||'Montserrat')})}
function S(kind,x,y,w,h,p,o){return Object.assign({_:'s',kind:kind,left:x,top:y,width:w,height:h,paint:p},o)}
function F(slot,shape,x,y,w,h,o){return Object.assign({_:'f',slot:slot,shape:shape,left:x,top:y,width:w,height:h},o)}
function B(p,pat,pc,po){return{_:'b',paint:p,pat:pat||'',pc:pc||'#ffffff',po:po==null?.12:po}}
function logos(){var y=9,o={fit:'contain',r:10};return[S('rect',0,0,1080,104,'#ffffff'),F('logo1','free',50,y,200,86,Object.assign({},o,{hint:'+ CSC',asset:'Lcsc'})),F('logo2','free',440,y,200,86,Object.assign({},o,{hint:'+ Logo',asset:'Ldigitalindia'})),F('logo3','free',830,y,200,86,Object.assign({},o,{hint:'+ Bank',asset:'Lsbin'}))]}
function fitT(slot,text,x,y,w,size,o){return T(slot,text,x,y,w,size,Object.assign({maxH:size*1.3,size0:size},o))}
var SH={color:'rgba(0,0,0,.35)',blur:18,offsetX:0,offsetY:8};
var MED=['g|160|#ffe27a|#d99400','g|160|#f4f7fb|#98a5b8','g|160|#f7b98a|#b65f1e','g|160|#a9c8ff|#3f74d8','g|160|#ffc2d6|#d4447c'];
var FIG=['Txns 6,565 \u2022 Vol 6,98,06,851','Txns 5,870 \u2022 Vol 5,42,54,570','Txns 4,695 \u2022 Vol 4,02,75,036','Txns 4,451 \u2022 Vol 3,98,18,403','Txns 3,506 \u2022 Vol 2,71,38,435'];
/* looks for the Top VLE posters. h heading, s text on the background, nc and tc text on a card, a/at ribbon and its text */
var LOOK=[
 {n:'Navy gold',st:'medal',pl:'ribbon',md:'bg',ly:1,bg:B('g|160|#1d4480|#0a1a36','rays','#ffffff',.07),h:{fill:GOLD,fx:'shadow',fxc:'#000000',fxs:30},s:'#ffffff',card:'#ffffff',nc:'#12294f',tc:RED,badge:'circle',a:'g|90|#8e1230|#d0264f|#8e1230',at:'#ffffff',ff:GOLD},
 {n:'Royal maroon',st:'laurel',pl:'ribbon',md:'bg',ly:0,bg:B('g|180|#7a0f2b|#2c0410','mandala','#f2c14e',.4),h:{fill:GOLD,fx:'shadow',fxc:'#000000',fxs:30},s:'#ffffff',card:'g|180|#fffdf4|#fbe9bd',cb:'#e0b040',nc:'#5a0a1e',tc:'#9b1c1c',badge:'burst',pb:'#e0b040',a:GOLD,at:'#4a0818',ff:GOLD},
 {n:'Black luxury',st:'octo',pl:'pill',md:'card',ly:1,bg:B('g|145|#2b2b2f|#050506','geo','#d4a63a',.13),h:{fill:GOLD,f:'Cinzel'},s:'#f5e6bd',card:'g|160|#1f1f23|#0c0c0e',cb:'#d4a63a',nc:'#ffffff',tc:'#f2c14e',badge:'octagon',pb:'#d4a63a',a:GOLD,at:'#1a1408',ff:GOLD},
 {n:'Sunrise',st:'blob',pl:'pill',md:'card',ly:0,bg:B('g|135|#ffd34d|#ff7a3c','bokeh','#ffffff',.55),h:{fill:'#7a1430'},s:'#4a1020',card:'#ffffff',nc:'#7a1430',tc:'#0b6b3a',badge:'circle',a:'#7a1430',at:'#ffffff',ff:'#7a1430'},
 {n:'Emerald party',st:'scallop',pl:'ribbon',md:'bg',ly:1,bg:B('g|160|#0f7a6c|#06352f','confetti','#ffffff',.55),h:{fill:'#ffe08a',fx:'hard',fxc:'#032b26',fxs:45},s:'#ffffff',card:'#ffffff',nc:'#06443b',tc:RED,badge:'star',a:'#ffe08a',at:'#06352f',ff:'#ffe08a'},
 {n:'Purple night',st:'arcs',pl:'pill',md:'bg',ly:0,bg:B('g|180|#4a1fa8|#12062f','spot','#d9b8ff',.55),h:{fill:'#ffffff',fx:'neon',fxc:'#c04bff',fxs:35},s:'#f0e2ff',card:'g|160|#ffffff|#eadcff',nc:'#2d1069',tc:'#b0125b',badge:'burst',pb:'#8b45f0',a:'g|90|#ff4fa0|#8b45f0',at:'#ffffff',ff:'#ffd76a'},
 {n:'Clean white',st:'drop',pl:'pill',md:'card',ly:1,bg:B('#f4f7fc','swoosh','#1f5fd0',.9),h:{fill:'#12294f',f:'Archivo Black',fontWeight:400},s:'#1f5fd0',strip:0,card:'#ffffff',cb:'#cfdcf2',nc:'#12294f',tc:'#1f5fd0',badge:'circle',a:'#1f5fd0',at:'#ffffff',ff:'#12294f'},
 {n:'Pink rose',st:'arch',pl:'pill',md:'card',ly:0,bg:B('g|150|#ffd6e3|#ff86ad','petals','#ffffff',.5),h:{fill:'#8a1048'},s:'#6d0b39',card:'#ffffff',nc:'#8a1048',tc:'#c2185b',badge:'heart',a:'#c2185b',at:'#ffffff',ff:'#8a1048'},
 {n:'Ocean',st:'hex',pl:'pill',md:'bg',ly:1,bg:B('g|160|#12b5d6|#0b3f8a','waves','#ffffff',.22),h:{fill:'#ffffff',fx:'long',fxc:'#0a4f96',fxs:14},s:'#e4fbff',card:'#ffffff',nc:'#0b3f8a',tc:'#e0461c',badge:'hex',a:'#ffc93c',at:'#0b2e66',ff:'#ffffff'},
 {n:'Tricolour',st:'tri',pl:'ribbon',md:'card',ly:0,bg:B('g|180|#ff9933|#fff7ec|#ffffff|#eaf7ea|#138808','','#ffffff',0),h:{fill:'#0b2a80'},s:'#0b2a80',card:'#ffffff',cb:'#ff9933',nc:'#0b2a80',tc:'#0f6b08',badge:'circle',a:'#0b2a80',at:'#ffffff',ff:'#ffffff'},
 {n:'Fire red',st:'shield',pl:'ribbon',md:'bg',ly:1,bg:B('g|160|#ff5a1f|#8c0b0b','rays','#ffd54d',.2),h:{fill:'#ffffff',fx:'3d',fxc:'#4f0505',fxs:35,f:'Anton',fontWeight:400},s:'#ffe9a8',card:'g|180|#ffffff|#fff0d6',nc:'#6e0a0a',tc:'#c62828',badge:'shield',a:'#ffd54d',at:'#6e0a0a',ff:'#ffe08a'},
 {n:'Neon mesh',st:'slant',pl:'slant',md:'bg',ly:0,bg:B('#1a1147','mesh','#6d5bff',.95),h:{fill:'#ffffff',fx:'hard',fxc:'#1a1147',fxs:40,f:'Poppins'},s:'#ffffff',card:'#ffffff',nc:'#1a1147',tc:'#d4147a',badge:'hex',a:'#1a1147',at:'#ffffff',ff:'#ffffff'},
 {n:'Photo wall',st:'polaroid',ly:1,bg:B('g|160|#6b4226|#2e1a0e','geo','#ffcf8a',.13),h:{fill:'#ffe2a8',f:'Titan One',fontWeight:400,fx:'hard',fxc:'#1a0d05',fxs:35},s:'#ffffff',card:'#fffdf8',nc:'#3a2110',tc:'#b3261e',badge:'star',a:'#ffcf8a',at:'#3a2110',ff:'#ffe2a8'},
 {n:'Magazine',st:'cover',ly:0,bg:B('g|160|#12b886|#053b33','swoosh','#d6ff6b',.5),h:{fill:'#ffffff',f:'Archivo Black',fontWeight:400},s:'#eafff6',card:'#ffffff',nc:'#06443b',tc:'#b3261e',badge:'round',pb:'#d6ff6b',a:'#d6ff6b',at:'#053b33',ff:'#d6ff6b'},
 {n:'Zigzag',st:'row',ly:0,bg:B('g|135|#ff5f6d|#7a1fa2','waves','#ffffff',.16),h:{fill:'#ffffff',f:'Poppins',fx:'shadow',fxc:'#3a0a4a',fxs:40},s:'#fff2c9',card:'#ffffff',nc:'#5b1382',tc:'#d11a4a',badge:'burst',a:'g|90|#ffb300|#ffe066',at:'#5b1382',ff:'#ffe9a8'},
 {n:'Royal portrait',st:'oval',pl:'ribbon',md:'bg',ly:0,bg:B('g|160|#0d4a3a|#031a14','frame','#d9b04a',.9),h:{fill:GOLD,f:'Cinzel Decorative'},s:'#fdf3d3',card:'#fffaf0',nc:'#06382c',tc:'#9b1c1c',badge:'shield',a:GOLD,at:'#06281f',ff:GOLD}
];
function deco(k,i,x,y,w,h,p,o){return S(k,x,y,w,h,p,Object.assign({slot:'deco'+i},o))}
/* the photo of one person in its frame, inside a box s wide and s high */
function pic(i,x,y,s,q){
  var a=q.a,g=q.pb||'#f2c14e',r=[],wh='#ffffff',b=Math.max(4,s*.02);
  function f(k,m,o){r.push(F('photo'+i,k,x+s*m,y+s*m,s*(1-2*m),s*(1-2*m),Object.assign({bw:b,bc:wh},o)))}
  switch(q.st){
    case 'medal':r.push(deco('scallop',i,x,y,s,s,GOLD,{shadow:SH}));f('circle',.085);break;
    case 'laurel':r.push(deco('laurel',i,x-s*.05,y-s*.03,s*1.1,s*1.1,GOLD));f('circle',.1,{bc:g});break;
    case 'octo':r.push(deco('octagon',i,x,y,s,s,GOLD,{shadow:SH}));f('octagon',.05,{bw:b*1.2,bc:'#141416'});break;
    case 'blob':r.push(deco('blob',i,x+s*.02,y-s*.01,s*.98,s*.98,a,{angle:0}),deco('blob',i,x-s*.02,y+s*.03,s*.98,s*.98,'#ffffff99'));f('blob',.05);break;
    case 'scallop':r.push(deco('scallop',i,x,y,s,s,a,{shadow:SH}));f('scallop',.05);break;
    case 'arcs':r.push(deco('arcs',i,x,y,s,s,a));f('circle',.085);break;
    case 'drop':r.push(deco('drop',i,x+s*.07,y+s*.07,s*.93,s*.93,a));r.push(F('photo'+i,'drop',x,y,s*.93,s*.93,{bw:b,bc:wh,shadow:SH}));break;
    case 'arch':r.push(F('photo'+i,'arch',x+s*.1,y+s*.05,s*.8,s*.95,{bw:b,bc:wh,frm:'double'}));break;
    case 'hex':r.push(deco('hex',i,x+s*.12,y+s*.05,s*.87,s*.95,a),deco('hex',i,x+s*.01,y,s*.87,s*.95,'#ffffff66'));r.push(F('photo'+i,'hex',x+s*.065,y+s*.025,s*.87,s*.95,{bw:b,bc:wh}));break;
    case 'tri':r.push(S('circle',x,y,s,s,'g|180|#ff9933|#ff9933|#ffffff|#ffffff|#138808|#138808',{slot:'ring'+i,shadow:SH}));f('circle',.055);break;
    case 'shield':r.push(deco('shield',i,x+s*.02,y,s*.96,s*1.02,GOLD,{shadow:SH}));r.push(F('photo'+i,'shield',x+s*.07,y+s*.045,s*.86,s*.92,{bw:b*.7,bc:wh}));break;
    case 'slant':r.push(deco('slant',i,x-s*.05,y,s,s*.94,'#22d3ee'),deco('slant',i,x+s*.05,y+s*.06,s,s*.94,'#ff4fa0'));r.push(F('photo'+i,'slant',x,y+s*.03,s,s*.94,{bw:b,bc:wh}));break;
    case 'oval':r.push(deco('laurel',i,x-s*.04,y+s*.02,s*1.08,s*1.04,GOLD));r.push(F('photo'+i,'circle',x+s*.14,y,s*.72,s*.94,{bw:b*1.3,bc:GOLD}));break;
    case 'cover':r.push(deco('corners',i,x-s*.04,y-s*.04,s*1.08,s*1.08,a));f('round',.02,{r:s*.07});break;
    case 'polaroid':r=r.concat(tilt([S('rect',x,y,s,s,q.card,{slot:'card'+i,shadow:SH}),F('photo'+i,'rect',x+s*.05,y+s*.05,s*.9,s*.9),deco('rect',i,x+s*.36,y-s*.04,s*.28,s*.08,'#ffe9b0cc')],x+s/2,y+s/2,-4));break;
    default:r.push(deco('arcs',i,x,y,s,s,a));f('circle',.075);
  }
  return r;
}
function tilt(l,cx,cy,d){var a=d*Math.PI/180,c=Math.cos(a),s=Math.sin(a);l.forEach(function(o){var x=o.left-cx,y=o.top-cy;o.left=cx+x*c-y*s;o.top=cy+x*s+y*c;o.angle=(o.angle||0)+d});return l}
function badge(i,x,y,z,q){if(q.badge=='star'||q.badge=='heart'){x-=z*.15;y-=z*.15;z*=1.3}return S(q.badge,x,y,z,z,MED[i-1],{slot:'badge'+i,label:''+i,lc:i<4?'#3d2600':'#ffffff',bw:Math.max(2,z*.05),bc:'#ffffff',shadow:SH})}
function one(slot,t,x,y,w,z,o){return T(slot,t,x,y,w,z,Object.assign({maxH:z*1.3,size0:z},o))} /* always one line */
/* one person inside the box x,y,w,h; low: stand on the bottom of the box */
function card(i,x,y,w,h,q,low){
  var k=Math.min(w/300,h/330,1.55),r=[],N='VLE NAME '+i,I='CSP ID \u2022 DISTRICT',X=FIG[i-1],B9={fontWeight:900},s,c=x+w/2,y0,t;
  if(q.st=='cover'){
    r.push(F('photo'+i,'round',x+6,y+6,w-12,h-12,{r:26,bw:5,bc:q.pb||'#ffffff',shd:.5,shadow:SH}),
      one('name'+i,N,x+18,y+h-112*k,w-36,25*k,{fontWeight:900,fill:'#ffffff'}),one('id'+i,I,x+18,y+h-76*k,w-36,17.5*k,{fill:'#ffffff'}),one('txn'+i,X,x+18,y+h-48*k,w-36,17*k,{fontWeight:900,fill:'#ffe27a'}),
      badge(i,x-4,y-6,58*k,q));return r}
  if(q.st=='polaroid'){
    s=Math.min(w-34*k,h-128*k);t=s+34*k;y0=y+(h-s-122*k)/2;
    r=[S('rect',c-t/2,y0,t,s+122*k,q.card,{slot:'card'+i,shadow:SH}),F('photo'+i,'rect',c-s/2,y0+17*k,s,s),deco('rect',i,c-46*k,y0-13*k,92*k,27*k,'#ffe9b0cc'),
      one('name'+i,N,c-t/2+6,y0+s+22*k,t-12,27*k,{f:'Kalam',fill:q.nc}),one('id'+i,I,c-t/2+6,y0+s+62*k,t-12,16.5*k,{fill:q.nc}),one('txn'+i,X,c-t/2+6,y0+s+88*k,t-12,16*k,{fontWeight:900,fill:q.tc}),
      badge(i,c+t/2-44*k,y0+6*k,60*k,q)];
    return tilt(r,c,y+h/2,[-4,3,-2.5,3.5,-3][i-1])}
  if(q.st=='row'){
    var L=i%2,z=h*.98,sx=x+z*.42,ax=x+(L?z+14:26),aw=w-z-40,al=L?'left':'right',u=Math.min(h/140,1.9),cy=y+h/2,O={textAlign:al};if(!L)sx=x;
    r.push(S('pill',sx,y+h*.1,w-z*.42,h*.8,q.card,{slot:'card'+i,shadow:SH}));
    r=r.concat(pic(i,L?x:x+w-z,y+h*.01,z,{st:'arcs',a:q.a}));
    r.push(one('name'+i,N,ax,cy-50*u,aw,34*u,Object.assign({fontWeight:900,fill:q.nc},O)),one('id'+i,I,ax,cy-7*u,aw,20*u,Object.assign({fill:q.nc},O)),one('txn'+i,X,ax,cy+21*u,aw,20*u,Object.assign({fontWeight:900,fill:q.tc},O)),badge(i,L?x-4:x+w-52*u+4,y,52*u,q));return r}
  var md=q.md=='card',base=(md?88:84)*k;s=Math.min(w*.97,h-base);t=s+base;y0=low?y+h-t:y+(h-t)/2;
  if(md)r.push(S('round',x,y0+s*.52,w,t-s*.52,q.card,{slot:'card'+i,r:22,shadow:SH,bw:q.cb?3:0,bc:q.cb||'#ffffff'}));
  r=r.concat(pic(i,c-s/2,y0,s,q));
  r.push(S(q.pl,x+w*.02,y0+s-22*k,w*.96,44*k,q.a,{slot:'band'+i,shadow:{color:'rgba(0,0,0,.3)',blur:8,offsetX:0,offsetY:4}}));
  r.push(T('name'+i,N,x+w*.08,y0+s,w*.84,23*k,{originY:'center',fontWeight:900,fill:q.at,maxH:33*k,size0:23*k}));
  r.push(one('id'+i,I,x+8,y0+s+(md?28:29)*k,w-16,17.5*k,{fill:md?q.nc:q.s}));
  r.push(one('txn'+i,X,x+6,y0+s+(md?54:55)*k,w-12,16.5*k,{fontWeight:900,fill:md?q.tc:q.s}));
  r.push(badge(i,c-s/2-(q.st=='slant'?-6*k:2*k),y0+(q.st=='shield'||q.st=='slant'?-8*k:2*k),62*k,q));
  return r;
}
function top(n,q){
  var r=[Object.assign({},q.bg)],H=function(t,y,z){return fitT('heading',t,40,y,1000,z,Object.assign({fontWeight:900},q.h))},sub=function(t,y,z){return fitT('sub',t,90,y,900,z,{fill:q.s})},foot=function(t,y){return T('footer',t,90,y||968,900,66,{f:'Satisfy',fontWeight:400,fill:q.ff,maxH:92,size0:66})},A=[].concat,d0=new Date(),mn=(d0.getDate()<16&&d0.setDate(0),d0.toLocaleDateString('en-GB',{month:'long',year:'numeric'}).toUpperCase()),mon='FOR THE MONTH OF '+mn;
  if(n==1){r=r.concat(logos(),[H('STAR PERFORMER',128,88),sub('OF THE MONTH \u2022 '+mn,250,32),
     ].concat(q.st=='cover'?[F('photo1','round',300,316,480,500,{r:36,bw:8,bc:q.a})]:pic(1,300,326,480,q),[S('crown',475,276,130,82,'g|180|#fff3b0|#f0b429',{slot:'badge1',label:'1',lc:'#7a4b00',bw:3,bc:'#7a4b00'}),
     S('ribbon',140,790,800,108,q.a,{slot:'band',shadow:SH}),fitT('name1','VLE NAME 1',200,814,680,52,{fontWeight:900,fill:q.at}),
     S('round',200,916,680,126,q.card,{slot:'card1',r:22,shadow:SH,bw:q.cb?3:0,bc:q.cb||'#ffffff'}),fitT('id1','CSP ID \u2022 DISTRICT',220,930,640,32,{fill:q.nc}),fitT('txn1',FIG[0],220,980,640,34,{fontWeight:900,fill:q.tc})]));return r}
  r=r.concat(logos());
  if(n==10){r.push(H("TOP 10 VLE'S",122,60),sub(mon,200,27));for(var i=1;i<=10;i++){var y=250+(i-1)*79;r.push(S('round',50,y,980,68,q.card,{r:14,slot:'card'+i,bw:q.cb?2:0,bc:q.cb||'#ffffff'}),S('circle',62,y+7,54,54,i<4?MED[i-1]:q.a==GOLD?'#7a4b00':q.a,{slot:'badge'+i,label:''+i,lc:i<4||q.a==GOLD?'#ffffff':q.at}),
     T('name'+i,'VLE NAME '+i,134,y+7,440,27,{fontWeight:900,textAlign:'left',fill:q.nc,maxH:32,size0:27}),T('id'+i,'CSP ID \u2022 DISTRICT',134,y+40,440,17,{textAlign:'left',fill:q.nc,maxH:23,size0:17}),T('txn'+i,'Txns 0,000 \u2022 Vol 0,00,000',590,y+21,424,23,{fontWeight:900,textAlign:'right',fill:q.tc,maxH:30,size0:23}))}return r}
  r.push(H('ANDHRA PRADESH TOP '+n+" TRANSACTING VLE'S",124,42),sub('SBI '+mon,182,27));
  /* two layouts for each count: a plain one and one with the winner bigger */
  var ly=q.ly,P,j;
  if(q.st=='row'){P=[];var rh=720/n;for(j=0;j<n;j++)P.push([50,238+j*rh+rh*.03,980,rh*.94])}
  else P={2:[[[50,240,480,700],[550,240,480,700]],[[40,232,540,690],[600,340,430,610]]],
     3:[0,[[320,232,440,385],[80,626,430,335],[570,626,430,335]]],
     4:[[[115,234,400,360],[565,234,400,360],[115,602,400,360],[565,602,400,360]],[[320,232,440,390],[30,632,325,330],[378,632,325,330],[725,632,325,330]]],
     5:[[[190,234,335,360],[555,234,335,360],[30,602,325,360],[378,602,325,360],[725,602,325,360]],[[355,232,370,390],[30,270,310,335],[740,270,310,335],[190,632,335,330],[555,632,335,330]]]}[n][ly];
  if(n==3&&!P){r.push(S('rect',370,806,340,154,MED[0],{slot:'step1'}),S('rect',35,866,335,94,MED[1],{slot:'step2'}),S('rect',710,892,335,68,MED[2],{slot:'step3'}));P=[[370,248,340,548],[40,400,325,456],[715,426,325,456]]}
  P.forEach(function(p,i){r=r.concat(card(i+1,p[0],p[1],p[2],p[3],q,n==3&&!ly))});
  r.push(foot('Congratulations'+(n>2?' all':'')));return r;
}
function contact(y,c,o){return[fitT('name1','YOUR NAME',90,y,900,46,Object.assign({fontWeight:900,fill:c},o)),fitT('id1','BC Point \u2022 Village, District \u2022 90000 00000',90,y+62,900,29,Object.assign({f:'Poppins',fill:c},o))]}
var TPL=[
 {n:'New BC point',g:'biz',d:function(){return [B('g|150|#4a1fa8|#12062f','rays','#ffffff',.08)].concat(logos(),[S('pill',330,150,420,76,'#ffe08a',{slot:'band'}),fitT('tag','GRAND OPENING',345,166,390,38,{fill:'#2d1069',fontWeight:900}),fitT('heading','NEW BC POINT',40,250,1000,140,{f:'Anton',fontWeight:400,fill:'#ffffff',fx:'3d',fxc:'#0a0320',fxs:35}),F('photo1','round',140,460,800,350,{r:26,bw:8,bc:'#ffe08a'}),fitT('sub','Date 00-00-2027 \u2022 10:00 AM',90,836,900,40,{f:'Poppins',fill:'#ffe08a'})],contact(900,'#ffffff'))}},
 {n:'Blank',g:'biz',d:function(){return [B('#ffffff')]}}
];
/* one-click colours: p background, h heading, s other text on it, a ribbon, t its text, c card, n and m text on a card */
var PAL=[
 {n:'Navy gold',p:'g|160|#1d4480|#0a1a36',h:GOLD,s:'#ffffff',a:'#d0264f',t:'#ffffff',c:'#ffffff',k:'#12294f',m:'#c62828',d:'#0a1a36'},
 {n:'Maroon gold',p:'g|180|#7a0f2b|#2c0410',h:GOLD,s:'#fff3d6',a:'#f2c14e',t:'#4a0818',c:'#fffaf0',k:'#5a0a1e',m:'#9b1c1c',d:'#2c0410'},
 {n:'Black gold',p:'g|145|#2b2b2f|#050506',h:GOLD,s:'#f5e6bd',a:'#d4a63a',t:'#141006',c:'#1b1b1f',k:'#ffffff',m:'#f2c14e',d:'#000000'},
 {n:'Violet',p:'g|160|#6a35e8|#1c0a52',h:'#ffffff',s:'#f0e2ff',a:'#ff4fa0',t:'#ffffff',c:'#ffffff',k:'#2d1069',m:'#b0125b',d:'#1c0a52'},
 {n:'Ocean',p:'g|160|#12b5d6|#0b3f8a',h:'#ffffff',s:'#e4fbff',a:'#ffc93c',t:'#0b2e66',c:'#ffffff',k:'#0b3f8a',m:'#c23a12',d:'#08306b'},
 {n:'Emerald',p:'g|160|#0f8a62|#04341f',h:'#ffe08a',s:'#ffffff',a:'#ffe08a',t:'#04341f',c:'#ffffff',k:'#06443b',m:'#c62828',d:'#022015'},
 {n:'Sunrise',p:'g|135|#ffd34d|#ff8a3c',h:'#7a1430',s:'#4a1020',a:'#7a1430',t:'#ffffff',c:'#ffffff',k:'#7a1430',m:'#0b6b3a',d:'#ffc672'},
 {n:'Fire',p:'g|160|#f04a1a|#7c0909',h:'#ffffff',s:'#ffe9a8',a:'#ffd54d',t:'#6e0a0a',c:'#ffffff',k:'#6e0a0a',m:'#c62828',d:'#3d0303'},
 {n:'Rose',p:'g|150|#ffd6e3|#ff9ebc',h:'#8a1048',s:'#6d0b39',a:'#c2185b',t:'#ffffff',c:'#ffffff',k:'#8a1048',m:'#c2185b',d:'#ffb3ca'},
 {n:'White blue',p:'#f4f7fc',h:'#12294f',s:'#1f4fa8',a:'#1f5fd0',t:'#ffffff',c:'#ffffff',k:'#12294f',m:'#1f5fd0',d:'#cfdcf2'},
 {n:'Mint',p:'g|135|#d7ffe9|#7fe3c0',h:'#064e3b',s:'#0a5c47',a:'#0f7a6c',t:'#ffffff',c:'#ffffff',k:'#064e3b',m:'#c2410c',d:'#a3e2c9'},
 {n:'Steel',p:'g|160|#4b5a70|#141b27',h:SILVER,s:'#eaf0f8',a:'#38bdf8',t:'#0b1a2a',c:'#ffffff',k:'#1e293b',m:'#0369a1',d:'#0b1018'}
];
/* ready backgrounds: colour, design on top, its colour, strength */
var BGS=[['g|160|#1d4480|#0a1a36','rays','#ffffff',.1],['g|180|#7a0f2b|#2c0410','mandala','#f2c14e',.45],['g|145|#2b2b2f|#050506','geo','#d4a63a',.18],['g|180|#1a0b45|#5a1a78','fireworks','#ffe08a',.8],['#1a1147','mesh','#6d5bff',.95],['g|180|#4a1fa8|#12062f','spot','#d9b8ff',.6],['g|135|#ffd34d|#ff7a3c','bokeh','#ffffff',.6],['g|160|#12b5d6|#0b3f8a','waves','#ffffff',.25],['#f4f7fc','swoosh','#1f5fd0',.9],['#fff8ee','splash','#ffffff',1],['g|180|#7c0909|#a51515','curtain','#ffffff',.35],['g|150|#ffd6e3|#ff86ad','petals','#ffffff',.6],['g|160|#0f8a62|#04341f','honey','#ffe08a',.3],['g|180|#0b1026|#243b7a','stars','#ffd76a',.8],['g|160|#ff5f8f|#7a1fa2','confetti','#ffffff',.85],['g|180|#c2185b|#4a0a3a','bunting','#ffe08a',.95],['#fff6df','frame','#a3182f',1],['g|135|#667eea|#764ba2','rings','#ffffff',.3],['g|180|#b3132b|#4a0510','snow','#ffffff',.8],['g|135|#ff9a9e|#fecfef','hearts','#ffffff',.7],['#0b1a33','lines','#38bdf8',.4],['#ffe45c','zigzag','#ffffff',.5],['g|135|#12c2e9|#c471ed|#f64f59','geo','#ffffff',.22],['g|180|#ff9933|#ffffff|#ffffff|#138808','','#ffffff',0],['#ffffff','dots','#1f5fd0',.25],['#eaf2ff','mesh','#8fb8ff',.8],['g|160|#3d2b1f|#120b07','frame','#d4a63a',.9],['g|160|#14532d|#052e16','swoosh','#facc15',.55],['#fdf2f8','stripes','#f9a8d4',.35],['g|180|#ff9d2e|#d6361f','rays','#fff2b0',.25]];
function build(d){ /* template line -> canvas object */
  d=Object.assign({},d);var k=d._;delete d._;delete d.f;
  if(k=='b')return new fabric.PdBack(Object.assign({left:0,top:0,width:1080,height:1080},d));
  if(k=='s')return new fabric.PdShape(d);
  if(k=='f')return new fabric.PdFrame(d);
  var t=d.text;delete d.text;d.fill=textFill(d.fill||'#14203a');var o=new fabric.PdText(t,d);setFx(o);fitText(o);return o;
}
function tplFonts(ds){return ds.filter(function(d){return d._=='t'}).map(function(d){return[famName(d.fontFamily),d.fontWeight]}).concat([['Montserrat',900]])}
