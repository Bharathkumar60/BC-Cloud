/* BC Cloud: one application per person. Runs only on the six bank application forms. */
(function(){
if(window.BCOne)return;window.BCOne=1;
var real=window.fetch,EDIT='https://www.bccloud.in/p/track-application.html';
if(!real)return;
function el(t,c,x){var e=document.createElement(t);if(c)e.className=c;if(Array.isArray(x))['te','en'].forEach(function(l,i){var b=el('bdi','bcx-'+l,x[i]);b.lang=l;e.appendChild(b)});else if(x!=null)e.textContent=x;return e}
var CSS='#bco{position:fixed;inset:0;z-index:2147483000;background:rgba(15,23,42,.55);display:flex;align-items:center;justify-content:center;padding:16px;font-family:Inter,"Noto Sans Telugu",system-ui,sans-serif}'
+'#bco .b{background:#fff;color:#0f172a;border-radius:14px;max-width:460px;width:100%;max-height:92vh;overflow:auto;padding:22px;box-shadow:0 18px 50px rgba(15,23,42,.3);box-sizing:border-box;text-align:left}'
+'#bco h2{font-size:19px;line-height:1.35;margin:0 0 10px;color:#0b3b82;font-weight:700}#bco p{font-size:15px;line-height:1.55;margin:0 0 12px;color:#334155}'
+'#bco .r{background:#eef4ff;border:1px solid #c9dafc;border-radius:10px;padding:10px 12px;margin:0 0 14px;font-size:15px}#bco .r b{display:block;font-size:17px;color:#0b3b82;word-break:break-word}'
+'#bco .k{display:flex;gap:10px;align-items:flex-start;font-size:15px;line-height:1.5;margin:0 0 14px;color:#0f172a;cursor:pointer}#bco .k input{width:20px;height:20px;min-width:20px;margin:2px 0 0;flex:none;accent-color:#0b57d0}'
+'#bco .f{display:flex;gap:10px;flex-wrap:wrap}#bco button,#bco a{flex:1 1 150px;min-height:46px;border-radius:10px;border:1px solid #0b57d0;font:600 15px/1.2 inherit;font-family:inherit;padding:10px 14px;cursor:pointer;text-align:center;text-decoration:none;display:flex;align-items:center;justify-content:center;box-sizing:border-box;margin:0;width:auto}'
+'#bco .p{background:#0b57d0;color:#fff}#bco .d{background:#c62828;border-color:#c62828;color:#fff}#bco .s{background:#fff;color:#0b57d0}#bco button:disabled{opacity:.45;cursor:not-allowed}#bco button:focus-visible,#bco a:focus-visible{outline:3px solid #93b4f5;outline-offset:2px}';
function open(title,lines,ref,build){
 var o=document.getElementById('bco');if(o)o.remove();
 if(!document.getElementById('bcocss')){var s=el('style');s.id='bcocss';s.textContent=CSS;document.head.appendChild(s)}
 o=el('div');o.id='bco';var b=el('div','b');b.setAttribute('role','dialog');b.setAttribute('aria-modal','true');b.setAttribute('aria-labelledby','bcot');
 var h=el('h2','',title);h.id='bcot';b.appendChild(h);
 if(ref){var r=el('div','r',ref[0]);r.appendChild(el('b','',ref[1]));b.appendChild(r)}
 lines.forEach(function(t){b.appendChild(el('p','',t))});
 var f=el('div','f');build(b,f,function(){o.remove()});b.appendChild(f);o.appendChild(b);document.body.appendChild(o);
 var x=b.querySelector('button,a,input');if(x)x.focus();
}
function link(ref,text){var a=el('a','p',text);a.href=EDIT+'#'+ref;return a}
function ask(d,yes,no){
 var ref=[['మీ రిఫరెన్స్ నంబర్ ('+d.bank+')','Your reference number ('+d.bank+')'],d.refNumber],btn=function(c,t,fn){var b=el('button',c,t);b.type='button';b.onclick=fn;return b};
 if(d.ko)return open(['మీరు ఇప్పటికే అప్లై చేశారు','You have already applied'],[['మీకు '+d.bank+' లో KO కోడ్ వచ్చింది. కాబట్టి ఇంకో బ్యాంకుకి అప్లై చేయడం కుదరదు.','You already have a KO code with '+d.bank+', so you cannot apply to another bank.']],ref,function(b,f,c){f.appendChild(link(d.refNumber,['స్టేటస్ చూడండి','See status']));f.appendChild(btn('s',['మూసేయి','Close'],function(){c();no()}))});
 if(d.sameBank)return open(['మీరు ఇప్పటికే అప్లై చేశారు','You have already applied'],[['ఇదే ఆధార్ లేదా పాన్‌తో '+d.bank+' అప్లికేషన్ ఉంది. మళ్ళీ అప్లై చేయాల్సిన పని లేదు. వివరాలు మార్చాలంటే పాత అప్లికేషన్‌నే ఎడిట్ చేయండి.','There is already a '+d.bank+' application with this Aadhaar or PAN. You do not need to apply again. To change any detail, edit that application.']],ref,function(b,f,c){f.appendChild(link(d.refNumber,['స్టేటస్ / ఎడిట్','Status / Edit']));f.appendChild(btn('s',['మూసేయి','Close'],function(){c();no()}))});
 open(['మీ డేటా ఇప్పటికే '+d.bank+' లో ఉంది','You already have an application with '+d.bank],[['ఒకరికి ఒకే బ్యాంకులో అప్లికేషన్ ఉంటుంది. '+d.newBank+' కి మారాలంటే '+d.bank+' అప్లికేషన్ తీసేయాలి. '+d.newBank+' లో మీకు కొత్త రిఫరెన్స్ నంబర్ వస్తుంది.','Each person can apply to one bank only. To move to '+d.newBank+', the '+d.bank+' application must be deleted. You will get a new reference number for '+d.newBank+'.']],ref,function(b,f,c){
  var k=el('label','k'),i=el('input');i.type='checkbox';k.appendChild(i);k.appendChild(el('span','',['నా '+d.bank+' అప్లికేషన్ తీసేసి, '+d.newBank+' కి అప్లై చేయండి. తీసేసినది మళ్ళీ రాదు.','Delete my '+d.bank+' application and apply to '+d.newBank+'. A deleted application cannot be brought back.']));b.appendChild(k);
  var y=btn('d',[d.newBank+' కి మార్చు','Move to '+d.newBank],function(){c();yes()});y.disabled=true;i.onchange=function(){y.disabled=!i.checked};
  f.appendChild(btn('s',['వద్దు, '+d.bank+' లోనే ఉంచు','No, keep '+d.bank],function(){c();no()}));f.appendChild(y)});
}
function add(body,refs){
 if(body instanceof FormData){var n=new FormData();body.forEach(function(v,k){if(k!=='replace_ref')n.append(k,v)});n.append('replace_ref',refs);return n}
 if(typeof body==='string'){try{var j=JSON.parse(body);j.replace_ref=refs;return JSON.stringify(j)}catch(e){}}
 return null}
/* The form is put back as it was, so the person can go on or close it. */
function back(btn,label){
 IV.forEach(function(i){clearInterval(i)});IV=[];
 ['loadingPopup','uploadProgressPopup'].forEach(function(i){var e=document.getElementById(i);if(e)e.style.display='none'});
 if(btn){btn.disabled=false;if(label)btn.textContent=label}}
var LB={},IV=[],rec=false,si=window.setInterval;
/* Progress bars started by the form are stopped too. */
window.setInterval=function(){var i=si.apply(window,arguments);if(rec)IV.push(i);return i};
document.addEventListener('submit',function(){IV=[];rec=true;['submitBtn','subB'].forEach(function(i){var b=document.getElementById(i);if(b&&!b.disabled)LB[i]=b.textContent})},true);
window.fetch=function(url,opt){
 var u=String(url&&url.url||url),self=this;
 if(!opt||String(opt.method).toUpperCase()!=='POST'||!/^https:\/\/script\.google\.com\/macros\//.test(u)||!(document.getElementById('submitBtn')||document.getElementById('subB')))return real.apply(self,arguments);
 rec=false;
 if(!(opt.body instanceof FormData)&&typeof opt.body!=='string')return real.apply(self,arguments);
 return real.call(self,url,opt).then(function(res){return res.text().then(function(t){
  var d=null;try{d=JSON.parse(t)}catch(e){}
  var same=function(){return new Response(t,{status:200,headers:{'Content-Type':'application/json'}})};
  if(!d)return same();
  var btn=document.getElementById('submitBtn')||document.getElementById('subB'),label=LB[btn&&btn.id];
  var err=d.result==='error'||d.status==='error';
  if(!d.oneApp)return same();
  return new Promise(function(ok,bad){
   var stop=function(){back(btn,label)};
   if(err)return open(['కొంచెం ఆగండి','Please wait'],[['మీ అప్లికేషన్ ఇప్పటికే సేవ్ అవుతోంది. ఒక నిమిషం తర్వాత చూడండి.','Your application is already being saved. Check again after a minute.']],null,function(b,f,c){var x=el('button','p',['సరే','OK']);x.type='button';x.onclick=function(){c();stop()};f.appendChild(x)});
   ask(d,function(){var b2=add(opt.body,(d.refs||[d.refNumber]).join(','));if(!b2)return stop();
    var o2={};for(var k in opt)o2[k]=opt[k];o2.body=b2;window.fetch(url,o2).then(ok,bad)},stop);
  })})})};
})();
