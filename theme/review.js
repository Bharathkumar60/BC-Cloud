document.addEventListener('DOMContentLoaded',function(){
if(!document.getElementById('app-wrapper')||typeof renderBcOnboardingTable!='function')return;
var SEND='https://script.google.com/macros/s/AKfycbxryjljqn8XZJ7uq3vysjlyccPImMWXMe5Vqleaqs9SkV6smNE737iVyU3P44bmKkw28g/exec';
/* Saved values stay as they were; only the words shown are new. */
var STAGES=[['Application PDF Mailed','1. Application Mailed'],['Documents Pending with CSP','2. Documents Pending with CSP'],['Physical Documents Received','3. Documents Received'],['KO Code Under Process','4. KO Code Under Process'],['KO Code Generated','5. KO Code Generated']];
var OTHER=['Verification Pending','Sent to Zonal Office','Application Upload Done','Rejected','Duplicate'];
var S=null,seq=0,root;
function esc(v){return String(v==null?'':v).replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;').replace(/"/g,'&quot;').replace(/'/g,'&#39;')}
function q(s){return root.querySelector(s)}
function stageOptions(cur){
  var o='<option value="">Select stage</option>',known=[''];
  STAGES.forEach(function(s){known.push(s[0]);o+='<option value="'+s[0]+'"'+(cur==s[0]?' selected':'')+'>'+s[1]+'</option>'});
  var more=OTHER.slice();if(cur&&known.concat(OTHER).indexOf(cur)<0)more.unshift(cur);
  return o+'<optgroup label="Other">'+more.map(function(s){return '<option'+(cur==s?' selected':'')+' value="'+esc(s)+'">'+esc(s)+'</option>'}).join('')+'</optgroup>';
}
function api(action,more){
  var b=new URLSearchParams({action:action,ref:S.ref,mob:S.mob||''});
  for(var k in more||{})b.set(k,more[k]);
  return fetch(scriptUrl,{method:'POST',cache:'no-store',body:b}).then(function(r){return r.json()}).then(function(d){
    if(!d||!d.success)throw new Error(d&&d.unauthorized?'Login time అయిపోయింది. మళ్ళీ login అవ్వండి.':(d&&d.error)||'Server error');return d});
}
/* ---------- groups on the left ---------- */
var GROUPS=[
 ['Application',/^(date|timestamp|reference|csc_?id|vendor|bca)/i],
 ['Children',/^(son|daughter)_/i],
 ['Nominee',/^nominee/i],
 ['References',/^(ref\d|years_known)/i],
 ['Family',/^(father|mother|spouse|other_father)/i],
 ['Shop, location and branch',/(branch|ifsc|sol_?id|^shop|^office|^bc_|rbo|circle|location|population|households|expected|distance|latitude|longitude|proposed|ssa_|area_|^place|office_address|bank_name|existing_|previous_bc)/i],
 ['Certificates, CIBIL and experience',/(iibf|dra|pvr|pvc|police|cibil|credit|exp_|experience|qualification|education|computer|languages|digipay|kyc_|^poi$|^poa$|occupation|income|revenue)/i],
 ['Bank account and schemes',/(acc_|account|_ac_no|savings|pmsby|pmjjby|apy|contact_details)/i],
 ['Applicant',/./]];
var ORDER=['Application','Applicant','Family','Children','Nominee','Shop, location and branch','Certificates, CIBIL and experience','Bank account and schemes','References'];
function nice(k){return k.replace(/_/g,' ').replace(/\bNo\b/,'No.').replace(/\s+/g,' ').trim()}
function isLink(v){return /^https:\/\//i.test(v)}
function details(f){
  var g={},docs=[];
  f.forEach(function(x){
    if(isLink(x[1])||/_link$|^(photo_of_bc|iibf_certificate|kyc_masked|credit_report|proof_of|education_proof|residence_proof|police_verification$)/i.test(x[0])&&S.app.bank=='INDIAN'||/_link$/i.test(x[0])){docs.push(x);return}
    var n=GROUPS.filter(function(r){return r[1].test(x[0])})[0][0];
    if(!x[1]&&n=='Children')return;
    if(/^(status|state fi status|remarks?|updated date)$/i.test(x[0].replace(/_/g,' ')))return;
    (g[n]=g[n]||[]).push(x)});
  if(g.Children)g.Children.sort(function(a,b){var k=function(s){var m=/^(\w+?)_(.+)_(\d+)$/.exec(s)||[0,s,'',0];return m[1]+m[3]+(m[2]=='Name'?'0':m[2])};return k(a[0])<k(b[0])?-1:1});
  S.docs=docs;
  return ORDER.filter(function(n){return g[n]}).map(function(n){return '<section><h3>'+n+'</h3><dl>'+g[n].map(function(x){
    var id='bcx-f'+(S.fid=(S.fid||0)+1);
    if(S.edit&&!LOCKED.test(x[0]))return '<div><dt><label for="'+id+'">'+esc(nice(x[0]))+'</label></dt><dd><input id="'+id+'" data-f="'+esc(x[0])+'" value="'+esc(S.edit[x[0]]!==undefined?S.edit[x[0]]:x[1])+'"></dd></div>';
    return '<div><dt>'+esc(nice(x[0]))+'</dt><dd'+(x[1]?'':' class="no"')+'>'+(x[1]?esc(x[1])+(S.edit?'':'<button class="cp" data-a="copy" data-v="'+esc(x[1])+'" aria-label="Copy '+esc(nice(x[0]))+'">Copy</button>'):'Not filled')+'</dd></div>'}).join('')+'</dl></section>'}).join('');
}
var LOCKED=/^(date|timestamp|reference|status|state.?fi|remarks?$|updated|mail_status|merged|link to|document merge|pdf_)|_link$/i;
/* ---------- checks on the right ---------- */
function aadhaarOk(n){
  if(!/^[2-9]\d{11}$/.test(n))return false;
  var d=[[0,1,2,3,4,5,6,7,8,9],[1,2,3,4,0,6,7,8,9,5],[2,3,4,0,1,7,8,9,5,6],[3,4,0,1,2,8,9,5,6,7],[4,0,1,2,3,9,5,6,7,8],[5,9,8,7,6,0,4,3,2,1],[6,5,9,8,7,1,0,4,3,2],[7,6,5,9,8,2,1,0,4,3],[8,7,6,5,9,3,2,1,0,4],[9,8,7,6,5,4,3,2,1,0]],
  p=[[0,1,2,3,4,5,6,7,8,9],[1,5,7,6,2,8,3,0,9,4],[5,8,0,3,7,9,6,1,4,2],[8,9,1,6,0,4,3,5,2,7],[9,4,5,3,1,2,6,8,7,0],[4,2,8,6,5,7,3,9,0,1],[2,7,9,3,8,0,6,4,1,5],[7,0,4,6,9,1,3,2,5,8]],c=0;
  n.split('').reverse().forEach(function(x,i){c=d[c][p[i%8][+x]]});return c===0}
function checks(a){
  var get=function(re){var x=a.fields.filter(function(f){return re.test(f[0])})[0];return x?x[1]:null},out=[];
  var add=function(ok,t,m){out.push('<li'+(ok?'':' class="bad"')+'><i>'+(ok?'✓':'!')+'</i><span><b>'+t+':</b> '+esc(m)+'</span></li>')};
  var ad=(get(/^aadhaar(_card)?$/i)||'').replace(/\D/g,''),pan=(get(/^pan(_card)?$/i)||'').toUpperCase().trim(),ifsc=get(/^ifsc$/i);
  add(/^[6-9]\d{9}$/.test(a.mobile),'Mobile',/^[6-9]\d{9}$/.test(a.mobile)?a.mobile:'నంబర్ సరిగ్గా లేదు');
  add(/^[^\s@,;]+@[^\s@,;]+\.[^\s@,;]+$/.test(a.email),'Email',a.email||'మెయిల్ ID లేదు, మెయిల్ పంపలేం');
  if(aadhaarOk(ad))add(1,'Aadhaar','నంబర్ సరిగ్గా ఉంది');else add(0,'Aadhaar',ad?'నంబర్ తప్పుగా ఉంది, కార్డుతో చూడండి':'నింపలేదు');
  add(/^[A-Z]{5}\d{4}[A-Z]$/.test(pan),'PAN',/^[A-Z]{5}\d{4}[A-Z]$/.test(pan)?'ఫార్మాట్ సరిగ్గా ఉంది':pan?'ఫార్మాట్ తప్పుగా ఉంది':'నింపలేదు');
  if(ifsc!==null)add(/^[A-Z]{4}0[A-Z0-9]{6}$/i.test(ifsc),'IFSC',/^[A-Z]{4}0[A-Z0-9]{6}$/i.test(ifsc)?ifsc:ifsc?ifsc+' (తప్పుగా ఉంది)':'నింపలేదు');
  var c=get(/cibil/i);if(c!==null)add(+c>=650||!/\d/.test(c)&&!!c,'CIBIL score',c||'నింపలేదు');
  var ii=get(/^iibf_(no|cert_number|certified|cert_no_date)$/i);if(ii!==null)add(!!ii,'IIBF',ii||'నింపలేదు');
  var same=(liveOnboardingData||[]).filter(function(x){return a.mobile&&String(x.mob||'').replace(/\D/g,'').slice(-10)==a.mobile&&String(x.ref).toUpperCase().replace(/\s/g,'')!=a.ref.toUpperCase().replace(/\s/g,'')});
  add(1,'Same mobile',same.length?'ఇదే మొబైల్‌తో: '+same.map(function(x){return x.ref}).join(', '):'లేవు');
  var blank=a.fields.filter(function(f){return !f[1]&&!/^(son|daughter)_|^(status|remarks?|state fi status|updated date|middle_name|father_middle|mother_middle)$/i.test(f[0])}).length;
  add(!blank,'Not filled',blank?blank+' details నింపలేదు. కింద ఎరుపులో ఉన్నాయి':'అన్నీ నింపారు');
  return out.join('');
}
/* ---------- screen ---------- */
function build(){
  root=document.createElement('div');root.id='bcx-rv';root.setAttribute('role','dialog');root.setAttribute('aria-modal','true');root.setAttribute('aria-label','Application review');
  document.body.appendChild(root);
  root.addEventListener('click',function(e){var b=e.target.closest('[data-a]');if(b&&!b.disabled)act(b.getAttribute('data-a'),b)});
  root.addEventListener('change',function(e){if(e.target.id=='bcx-st'){var k=q('.ko');k.hidden=!koNeed(e.target.value);if(!k.hidden)q('#bcx-ko').focus()}});
  document.addEventListener('keydown',function(e){if(e.key=='Escape'&&root.classList.contains('on'))act('close')});
}
function draw(){
  var a=S.app,r=S.rev||{};
  root.innerHTML='<div class="hd"><div><h2>'+esc(a?a.name:S.name||'Application')+'</h2><p>'+esc([S.ref,a?a.bankName:S.bank,a&&a.date].filter(Boolean).join('  |  '))+'</p></div><button data-a="close">Close</button></div>'+
  '<div class="bd"><div class="lf" tabindex="-1"></div><div class="rt">'+(a?'<div class="ax"></div><div class="pv"></div><div class="ct"></div>':S.err?'':'<p class="wait">Checking...</p>')+'</div></div>'+
  '<div class="ft"></div>';
  left();if(a){ax();q('.ct').innerHTML=side(r);pdfView()}foot();
}
/* what the list already knows, shown while the full details load */
function quickInfo(){
  var k=key(S.ref),x=(liveOnboardingData||[]).filter(function(i){return key(i.ref)==k})[0],b=((liveBobOnboardingObj||{}).rows||[]).filter(function(i){return key(i._ref)==k})[0],g=function(m){for(var i=1;i<arguments.length;i++)if(arguments[i]&&arguments[i]!='N/A')return arguments[i];return ''};
  x=x||{};b=b||{};
  var l=[['Name',g(0,x.name,b._fullName,S.name)],['Mobile',g(0,x.mob,b._mobile,S.mob)],['District',g(0,x.dist,b._dist,b.District)],['Branch',[g(0,x.branchName),g(0,x.code)].filter(Boolean).join(', ')],['Applied on',g(0,x.date,b._date)],['Status',g(0,x.bcStatus,b._status)],['Remarks',g(0,x.obRemarks,b._remarks)]].filter(function(i){return i[1]});
  return '<p class="hint" role="status">మిగతా వివరాలు వస్తున్నాయి...</p><dl class="qk">'+l.map(function(i){return '<dt>'+i[0]+'</dt><dd>'+esc(i[1])+'</dd>'}).join('')+'</dl>'}
function left(){
  var a=S.app;S.fid=0;
  q('.lf').innerHTML=(S.err?'<p class="er">'+esc(S.err)+'</p>':'')+(!a?S.err?'':quickInfo():
  reqBox()+'<div class="eb">'+(S.edit?'<button class="go" data-a="esave">Save changes</button><button class="sv" data-a="ecancel">Cancel</button>':'<button class="sv" data-a="edit">Edit details</button>')+'<p role="status">'+(S.note||(S.edit?'తప్పులు సరిచేసి Save నొక్కండి. బ్యాంక్ షీట్‌లో కూడా మారుతుంది.':''))+'</p></div>'+
  (S.edit?'':'<section><h3>Check</h3><ul>'+checks(a)+'</ul></section>')+details(a.fields));
}
/* changes the applicant asked for */
function reqBox(){
  var r=S.req;if(!r||S.edit)return '';
  return '<section class="rq"><h3>CSP అడిగిన మార్పులు</h3><p class="hint">'+esc(r.at)+' న అడిగారు. Approve చేస్తేనే మారతాయి.</p><table><thead><tr><th>వివరం</th><th>ఇప్పుడు</th><th>కొత్తది</th></tr></thead><tbody>'+r.changes.map(function(c){
    var v=function(x){return !x?'<i>ఖాళీ</i>':isLink(x)?'<a target="_blank" rel="noopener noreferrer" href="'+esc(x)+'">Open</a>':esc(x)};return '<tr><th scope="row">'+esc(nice(c[0]).replace(/ Link$/,''))+'</th><td>'+v(c[1])+'</td><td><b>'+v(c[2])+'</b></td></tr>'}).join('')+'</tbody></table>'+
  (S.rqno?'<label for="bcx-rqx">కారణం (CSP కి మెయిల్ వెళ్తుంది)</label><textarea id="bcx-rqx" maxlength="400"></textarea><div class="ap"><button class="no" data-a="rqreject">Reject changes</button><button class="sv" data-a="rqback">Cancel</button></div>':
  '<div class="ap"><button class="go" data-a="rqok">Approve changes</button><button class="rj" data-a="rqask">Reject</button></div>')+'</section>'}
/* what came with the application */
function ax(){
  var docs=(S.docs||[]).filter(function(d){return isLink(d[1])}),miss=(S.docs||[]).filter(function(d){return !isLink(d[1])});
  q('.ax').innerHTML='<h3>Documents</h3>'+(docs.length?'<div class="docs">'+docs.map(function(d){return '<a target="_blank" rel="noopener noreferrer" href="'+esc(d[1])+'">'+esc(nice(d[0]).replace(/ Link$/,''))+'</a>'}).join('')+'</div>':'')+
  (miss.length?'<p class="hint">రాలేదు: '+esc(miss.map(function(d){return nice(d[0]).replace(/ Link$/,'')}).join(', '))+'</p>':docs.length?'':'<p class="hint">ఈ బ్యాంక్ ఫారమ్‌లో documents upload లేదు. CSP నుంచి WhatsApp లేదా hard copy లో వస్తాయి.</p>');
}
/* the bank form exactly as it will be sent */
var LIB='https://cdnjs.cloudflare.com/ajax/libs/pdf.js/3.11.174/',lib;
function pdfLib(){return lib=lib||new Promise(function(ok,no){if(window.pdfjsLib)return ok(window.pdfjsLib);var e=document.createElement('script');e.src=LIB+'pdf.min.js';e.onload=function(){window.pdfjsLib.GlobalWorkerOptions.workerSrc=LIB+'pdf.worker.min.js';ok(window.pdfjsLib)};e.onerror=function(){lib=null;no(Error('PDF viewer load అవ్వలేదు'))};document.head.appendChild(e)})}
function bytes(d){var s=atob(d.pdfBase64),u=new Uint8Array(s.length);for(var i=0;i<s.length;i++)u[i]=s.charCodeAt(i);return u}
function pdfView(){
  var me=S,p=q('.pv');
  if(!me.app.form){p.classList.add('nf');p.innerHTML='<h3>Application</h3><p class="hint">'+esc(me.app.bankName)+' కి ఇంతకుముందు పంపిన అప్లికేషన్ ఫారమ్ ఏదీ లేదు. అందుకే ఇక్కడ WhatsApp, Mail ద్వారా PDF వెళ్ళదు. Approve, Reject, tracking పనిచేస్తాయి.</p>';return}
  p.innerHTML='<div class="pt"><h3>పంపే అప్లికేషన్</h3><span></span><button data-a="zo" aria-label="Zoom out">−</button><button data-a="zi" aria-label="Zoom in">+</button><button class="fs" data-a="full">Full screen</button></div><div class="pp" tabindex="0" aria-label="Application PDF"><p class="wait">అప్లికేషన్ ఫారమ్ నింపుతున్నాం, కొన్ని సెకన్లు పడుతుంది. ఈలోపు వివరాలు చూడండి...</p></div>';
  if(me.pdfData){show(me);return}
  me.load=1;foot();
  var p0=me.pre||ticket('download');me.pre=null;
  p0.then(function(d){me.load=0;me.pdfData=d;PDFC[key(me.ref)]=d;if(S!==me)return;foot();show(me)}).catch(function(e){me.load=0;if(S!==me)return;foot();q('.pp').innerHTML='<p class="er">అప్లికేషన్ రాలేదు: '+esc(e.message)+'</p><button class="sv" data-a="again">మళ్ళీ ప్రయత్నించండి</button>'});
}
function show(me){
  var box=q('.pp'),run=me.draw=(me.draw||0)+1;
  pdfLib().then(function(L){return me.doc||L.getDocument({data:bytes(me.pdfData)}).promise}).then(function(doc){
    if(S!==me||run!=me.draw)return;me.doc=doc;q('.pt span').textContent=doc.numPages+' pages';
    var z=me.zoom||1,at=box.scrollHeight>box.clientHeight?box.scrollTop/box.scrollHeight:0,w=(box.clientWidth-18)*z,dpr=Math.min(2,window.devicePixelRatio||1);
    return doc.getPage(1).then(function(p1){
      if(S!==me||run!=me.draw)return;var v=p1.getViewport({scale:1}),h=w*v.height/v.width;box.innerHTML='';if(me.seen)me.seen.disconnect();
      me.seen=new IntersectionObserver(function(es){es.forEach(function(e){if(!e.isIntersecting||e.target.done)return;var c=e.target;c.done=1;me.seen.unobserve(c);
        doc.getPage(+c.dataset.n).then(function(pg){var s=w/pg.getViewport({scale:1}).width,vp=pg.getViewport({scale:s*dpr});c.width=vp.width;c.height=vp.height;c.style.height=vp.height/dpr+'px';return pg.render({canvasContext:c.getContext('2d'),viewport:vp}).promise}).catch(function(){})})},{root:box,rootMargin:'600px'});
      for(var i=1;i<=doc.numPages;i++){var c=document.createElement('canvas');c.dataset.n=i;c.style.width=w+'px';c.style.height=h+'px';box.appendChild(c);me.seen.observe(c)}
      box.scrollTop=at*box.scrollHeight});
  }).catch(function(e){if(S===me&&run==me.draw)box.innerHTML='<p class="er">'+esc(e.message)+'. కింద Download నొక్కి చూడండి.</p>'});
}
function koNeed(v){return v=='KO Code Generated'&&(S.rev||{}).status!='KO Code Generated'}
function side(r){
  var ok=r.approval=='Approved',no=r.approval=='Rejected';
  if(S.rej)return '<label for="bcx-rr">Reject కారణం</label><select id="bcx-rr">'+REASONS.map(function(x){return '<option>'+x+'</option>'}).join('')+'</select><textarea id="bcx-rx" maxlength="900" aria-label="Reject details" placeholder="ఇంకా వివరాలు (ఏ డీటెయిల్ తప్పు)"></textarea><div class="ap"><button class="no" data-a="reject">Reject</button><button class="sv" data-a="rback">Cancel</button></div>';
  return '<div class="two"><div><label for="bcx-rm">Remarks</label><textarea id="bcx-rm" maxlength="1000" placeholder="Track Application లో CSP కి కనిపిస్తాయి">'+esc(r.remark)+'</textarea></div>'+
  '<div><label for="bcx-st">Tracking stage</label><select id="bcx-st">'+stageOptions(S.want||(r.status=='Pending'?'':r.status))+'</select></div></div>'+
  '<div class="ko"'+(koNeed(S.want||r.status)?'':' hidden')+'><label for="bcx-ko">KO Code</label><input id="bcx-ko" maxlength="14" autocomplete="off" autocapitalize="characters" placeholder="ఉదా: 1A68XXXX"><p>Save చేయగానే ఈ కోడ్ Main Data లోకి ఒక్కసారే వెళ్తుంది.</p></div>'+
  (ok||no?'<p class="'+(ok?'ok':'er rj')+'">'+(ok?'Approved: ':'Rejected: ')+esc(r.approvedBy)+', '+esc(r.approvedAt)+'<button data-a="undo">'+(ok?'Cancel approval':'Reject తీసేయండి')+'</button></p>':'');
}
/* Approve, Save and Reject sit in the bottom bar. While a reject reason is being written, its own buttons are used. */
function decide(r){
  var ok=r.approval=='Approved',no=r.approval=='Rejected',d=S.busy?' disabled':'';
  if(!S.app||S.rej)return '';
  return '<div class="dc">'+(no?'':'<button class="rj" data-a="rask"'+d+'>Reject</button>')+'<button class="sv" data-a="save"'+d+'>'+(ok||no?'Save':'Save only')+'</button>'+(ok?'':'<button class="go" data-a="approve"'+d+'>Approve</button>')+'</div>';
}
var REASONS=['అప్లికేషన్ సరిగ్గా నింపలేదు','డాక్యుమెంట్స్ సరిగ్గా లేవు','Aadhaar లేదా PAN తప్పుగా ఉంది','CIBIL score తక్కువగా ఉంది','బ్రాంచ్ వివరాలు తప్పుగా ఉన్నాయి','ఇతర కారణం'];
function foot(msg){
  var a=S.app,r=S.rev||{},ok=a&&r.approval=='Approved',no=a&&r.approval=='Rejected',m='',can=ok&&a.form&&S.pdfData&&!S.busy&&!S.edit;
  if(msg)m=msg;
  else if(!a)m='';
  else if(S.load)m='అప్లికేషన్ ఫారమ్ వస్తోంది...';
  else if(no)m='Reject చేశారు. కారణం CSP కి WhatsApp లో పంపొచ్చు.';
  else if(!a.form)m=ok?'Approve చేశారు.':'';
  else if(!ok)m='Approve చేశాకే WhatsApp, Mail పని చేస్తాయి.'+(a.earlierMail&&/sent/i.test(a.earlierMail)?' (ఇంతకు ముందు automatic mail వెళ్ళింది)':'');
  else if(r.sentAt)m='<b>'+esc(r.sentBy)+' లో పంపారు:</b> '+esc(r.sentAt);
  else m='<b>Send to:</b> '+esc(a.email||'మెయిల్ ID లేదు')+', '+esc(a.mobile);
  q('.ft').innerHTML='<p role="status">'+m+'</p>'+decide(r)+
  '<button class="wa" data-a="whatsapp"'+(can||no&&!S.busy?'':' disabled')+'>'+(S.pdf&&S.touch?'Open WhatsApp':'WhatsApp')+'</button><button class="ml" data-a="mail"'+(can&&a.email?'':' disabled')+'>'+(S.again?'Send again?':'Mail')+'</button><button class="dl" data-a="download"'+(S.pdfData&&!S.busy?'':' disabled')+'>Download</button>';
}
function mark(rev){
  S.rev=rev;lastLocalMutationTs=Date.now();
  var k=function(x){return String(x||'').toUpperCase().replace(/\s/g,'')},it=(liveOnboardingData||[]).filter(function(x){return k(x.ref)==k(S.ref)})[0],day=String(rev.updatedAt||'').split(' ')[0];
  if(it){it.bcStatus=rev.status;it.obRemarks=rev.remark;it.approval=rev.approval;it.sentAt=rev.sentAt;if(rev.stateFi)it.stateFiStatus=rev.stateFi;if(day){it.updatedDate=day;it.updatedAt=rev.updatedAt;it.updatedBy=rev.updatedBy}}
  var bo=((liveBobOnboardingObj||{}).rows||[]).filter(function(x){return k(x._ref)==k(S.ref)})[0];
  if(bo){bo._status=rev.status;bo._remarks=rev.remark;bo._approval=rev.approval;if(day){bo._updatedDate=bo['UPDATED DATE']=day;bo._updatedAt=rev.updatedAt;bo._updatedBy=rev.updatedBy}}
  try{renderBcOnboardingTable()}catch(e){}try{renderBobNewOnboardingTable()}catch(e){}
}
function saveBlob(d){
  var u=bytes(d),l=document.createElement('a');l.href=URL.createObjectURL(new Blob([u],{type:'application/pdf'}));l.download=d.pdfName||'application.pdf';document.body.appendChild(l);l.click();l.remove();setTimeout(function(){URL.revokeObjectURL(l.href)},60000);
}
function ticket(kind){return api('sendApplicationTicket',{kind:kind}).then(function(t){
  return fetch(SEND,{method:'POST',body:new URLSearchParams({action:'sendApplication',key:t.key})}).then(function(r){return r.json()}).then(function(d){if(!d||d.status!='ok')throw new Error((d&&d.message)||'Send error');return d})})}
function waText(a){return 'నమస్కారం '+a.name+' గారు,\nRef No: '+a.ref+'\n\n📄 మీ '+a.bankName+' BC Point అప్లికేషన్ PDF ఈ చాట్‌లో పంపుతున్నాం. ప్రింట్ తీసుకోండి.\n✍️ అప్లికేషన్ పత్రంపై Bank Manager, Applicant మరియు Gazetted Officer సంతకాలు చేయించండి.\n🖊️ Reference వ్యక్తుల సంతకాలు కూడా తప్పనిసరిగా చేయించాలి.\n\n📑 క్రింది డాక్యుమెంట్స్ జత చేయండి:\n🪪 Applicant Aadhaar – Self Signature తో\n🪪 Reference Aadhaar (Both) – Reference Signatures తో\n💳 PAN Card – Signature తో\n🎓 Education Certificates\n👮 Police Verification Certificate (PVC)\n📘 IIBF Certificate\n📊 CIBIL Report – Bank Manager (BM) Signature తో\n\n📂 అన్నీ కలిపి ఒకే Single PDF గా స్కాన్ చేసి ఇదే నంబర్‌కు పంపండి.\n\n- CSC AP Team'}
function act(k,b){
  if(k=='close'){if(S&&S.busy)return;if(S&&S.edit&&!S.ask&&Array.prototype.some.call(root.querySelectorAll('.lf [data-f]'),function(i){return i.value!=i.defaultValue})){S.ask=1;q('.eb p').innerHTML='<b>మార్పులు సేవ్ కాలేదు.</b> వదిలేయాలంటే Close మళ్ళీ నొక్కండి.';q('.lf').scrollTop=0;return}root.classList.remove('on');document.documentElement.style.overflow='';seq++;S&&S.back&&S.back.isConnected&&S.back.focus();return}
  if(!S.app)return;
  var me=S,run=function(p,msg,done){me.busy=1;foot(msg);Array.prototype.forEach.call(root.querySelectorAll('.ct button,.eb button'),function(x){x.disabled=true});
    return p.then(function(d){me.busy=0;if(S!==me)return;var m=done(d);draw2(m)},function(e){me.busy=0;if(S!==me)return;var st=q('#bcx-st'),kv=q('#bcx-ko'),v=st&&st.value,c=kv&&kv.value;draw2('<b>కాలేదు:</b> '+esc(e.message||'Internet చూడండి'));if(st&&q('#bcx-st')){q('#bcx-st').value=v;q('.ko').hidden=!koNeed(v);q('#bcx-ko').value=c}})};
  if(k=='copy'){navigator.clipboard&&navigator.clipboard.writeText(b.getAttribute('data-v')).then(function(){b.textContent='Copied';setTimeout(function(){b.textContent='Copy'},1200)});return}
  if(k=='zi'||k=='zo'){me.zoom=Math.max(1,Math.min(3,(me.zoom||1)+(k=='zi'?.5:-.5)));if(me.doc)show(me);return}
  if(k=='full'){b.textContent=q('.bd').classList.toggle('big')?'Back':'Full screen';if(me.doc)show(me);return}
  if(k=='again'){pdfView();return}
  if(k=='edit'){me.edit={};me.note='';left();foot();var f1=q('.lf input');f1&&f1.focus();return}
  if(k=='ecancel'){me.edit=null;me.note='';left();foot();return}
  if(k=='esave'){
    var ch=[],old={};me.app.fields.forEach(function(f){if(!(f[0] in old))old[f[0]]=f[1]});
    Array.prototype.forEach.call(root.querySelectorAll('.lf [data-f]'),function(i){var n=i.getAttribute('data-f'),v=i.value.trim();me.edit[n]=v;if(v!=old[n])ch.push([n,old[n],v])});
    if(!ch.length){me.edit=null;left();foot();return}
    me.busy=1;foot('Saving...');q('.eb button').disabled=true;
    api('saveApplicationFields',{changes:JSON.stringify(ch)}).then(function(d){me.busy=0;if(S!==me)return;me.app=d.application;me.mob=d.application.mobile||me.mob;me.edit=null;me.note='<b>Saved.</b> '+ch.length+' డీటెయిల్స్ మారాయి. అప్లికేషన్ చూసి Approve చేయండి.';delete PDFC[key(me.ref)];me.pre=null;me.pdfData=me.doc=null;me.pdf=0;mark(d.review);draw()},
      function(e){me.busy=0;if(S!==me)return;me.note='<b>కాలేదు:</b> '+esc(e.message);left();foot()});return}
  if(k=='rqask'||k=='rqback'){me.rqno=k=='rqask';left();var x1=q('#bcx-rqx');if(x1)x1.focus();return}
  if(k=='rqok'||k=='rqreject'){
    var yes=k=='rqok',why=yes?'':q('#bcx-rqx').value.trim();me.busy=1;Array.prototype.forEach.call(root.querySelectorAll('.rq button,.eb button,.ct button'),function(x){x.disabled=true});foot(yes?'మార్పులు సేవ్ చేస్తున్నాం...':'Saving...');
    api(yes?'approveEdit':'rejectEdit',{id:me.req.id,reason:why}).then(function(d){
      me.busy=0;me.req=null;me.rqno=0;asked(me.ref);if(S!==me)return;
      me.app=d.application;me.mob=d.application.mobile||me.mob;mark(d.review);if(yes){delete PDFC[key(me.ref)];me.pre=null;me.pdfData=me.doc=null;me.pdf=0}
      me.note='<b>'+(yes?'మార్పులు Approve చేశారు.':'మార్పులు Reject చేశారు.')+'</b>'+(d.mailed?' '+esc(d.mailed)+' కి మెయిల్ వెళ్ళింది.':d.sendPdf?' కొత్త అప్లికేషన్ మెయిల్ వెళ్తోంది...':' మెయిల్ వెళ్ళలేదు.');draw();
      if(d.sendPdf)ticket('mail').then(function(x){if(S!==me)return;mark(Object.assign({},me.rev,{sentAt:x.sentAt,sentBy:'Mail',status:x.stage||me.rev.status}));me.note='<b>మార్పులు Approve చేశారు.</b> కొత్త అప్లికేషన్ '+esc(me.app.email)+' కి మెయిల్ వెళ్ళింది.';left()},function(e){if(S!==me)return;me.note='<b>మార్పులు సేవ్ అయ్యాయి, మెయిల్ వెళ్ళలేదు.</b> కింద Mail నొక్కండి.';left()});
    },function(e){me.busy=0;if(S!==me)return;left();q('.ct').innerHTML=side(me.rev);foot('<b>కాలేదు:</b> '+esc(e.message))});return}
  if(k!='mail')me.again=0;
  if(k=='rask'){me.keep=q('#bcx-rm').value;me.rej=1;q('.ct').innerHTML=side(me.rev);foot();q('#bcx-rr').focus();return}
  if(k=='rback'){me.rej=0;q('.ct').innerHTML=side(me.rev);foot();q('#bcx-rm').value=me.keep;return}
  if(k=='reject'){
    var o=q('#bcx-rr').value,x=q('#bcx-rx').value.trim();if(o=='ఇతర కారణం'){if(!x){q('#bcx-rx').focus();foot('కారణం రాయండి.');return}o=x}else if(x)o+=': '+x;
    run(api('rejectApplication',{reason:o}),'Saving...',function(d){me.rej=0;mark(d.review);q('.ct').innerHTML=side(me.rev);return ''});return}
  var form=function(){return {remark:q('#bcx-rm').value.trim(),status:q('#bcx-st').value||(me.rev.status=='Pending'?'Pending':'')}};
  if(k=='save'||k=='approve'||k=='undo'){
    var f=form();if(k!='save')f.approve=k=='approve';
    if(k!='undo'&&koNeed(f.status)){var kc=q('#bcx-ko').value.toUpperCase().replace(/[^A-Z0-9]/g,'');if(!/^(?=.*\d{3})[A-Z0-9]{8,12}$/.test(kc)){q('#bcx-ko').focus();foot('<b>KO కోడ్ రాయండి.</b> కోడ్ లేకుండా KO Code Generated చేయలేరు.');return}f.koCode=kc}if(f.status==me.rev.status)delete f.status;me.again=0;
    run(api(k=='save'?'saveApplicationReview':'approveApplication',f),'Saving...',function(d){var was=me.rev.approval;me.want='';mark(d.review);return k=='save'?'<b>Saved.</b>':k=='undo'?was=='Rejected'?'<b>Reject తీసేశాం.</b>':'<b>Approval తీసేశాం.</b> ఇప్పుడు మెయిల్ వెళ్ళదు.':''});
  }else if(k=='download'){
    saveBlob(me.pdfData);foot('<b>PDF download అయింది.</b>');
  }else if(k=='mail'){
    if(me.rev.sentAt&&!me.again){me.again=1;foot('ఇప్పటికే '+esc(me.rev.sentBy)+' లో పంపారు ('+esc(me.rev.sentAt)+'). మళ్ళీ పంపాలంటే ఇంకోసారి నొక్కండి.');return}
    me.again=0;
    run(ticket('mail'),'<b>'+esc(me.app.email)+'</b> కి మెయిల్ పంపుతున్నాం...',function(d){var r=Object.assign({},me.rev,{sentAt:d.sentAt,sentBy:'Mail',status:d.stage||me.rev.status});mark(r);return '<b>మెయిల్ వెళ్ళింది:</b> '+esc(me.app.email)});
  }else if(k=='whatsapp'){
    var no=me.rev.approval=='Rejected',open=function(){window.open('https://wa.me/91'+me.app.mobile+'?text='+encodeURIComponent(no?rejText(me.app,me.rev):waText(me.app)),'_blank','noopener')};
    if(no){open();return}
    if(me.touch&&!me.pdf){saveBlob(me.pdfData);me.pdf=1;foot('<b>PDF download అయింది.</b> Open WhatsApp నొక్కి, ఆ PDF జత చేసి పంపండి.');return}
    if(!me.touch)saveBlob(me.pdfData);open();
    run(api('sendApplicationTicket',{kind:'whatsapp'}).then(function(d){mark(d.review)}),'WhatsApp చాట్ తెరిచాం...',function(){me.pdf=0;return '<b>PDF download అయింది.</b> WhatsApp చాట్‌లో ఆ PDF జత చేసి Send నొక్కండి.'});
  }
}
function rejText(a,r){return 'నమస్కారం '+a.name+' గారు,\nRef No: '+a.ref+'\n\nమీ '+a.bankName+' BC Point అప్లికేషన్ reject అయింది.\nకారణం: '+r.remark+'\n\nసరిచేసి మళ్ళీ పంపండి.\n\n- CSC AP Team'}
function draw2(m){
  var rm=q('#bcx-rm'),keep=rm&&(rm.value.trim()!=(S.rev.remark||''))?rm.value:null;
  if(S.rej)Array.prototype.forEach.call(root.querySelectorAll('.ct button'),function(x){x.disabled=false});
  else{q('.ct').innerHTML=side(S.rev);if(keep!==null)q('#bcx-rm').value=keep}
  Array.prototype.forEach.call(root.querySelectorAll('.eb button'),function(x){x.disabled=false});foot(m);
}
var PDFC={};function key(v){return String(v||'').toUpperCase().replace(/\s/g,'')}
function openReview(o){
  if(!root)build();
  S={ref:o.ref,mob:String(o.mob||'').replace(/\D/g,'').slice(-10),name:o.name,bank:o.bank,back:document.activeElement,touch:matchMedia('(pointer:coarse)').matches};
  var me=S,n=++seq;me.want=o.want||'';var kept=PDFC[key(me.ref)];if(kept)me.pre=Promise.resolve(kept);else{me.pre=ticket('download');me.pre.catch(function(){})}root.classList.add('on');document.documentElement.style.overflow='hidden';draw();q('.lf').focus();
  api('getApplication').then(function(d){if(n!=seq)return;me.app=d.application;me.rev=d.review||{};me.req=d.request||null;draw()},function(e){if(n!=seq)return;me.err=/not found/i.test(e.message)?'ఈ రిఫరెన్స్ నంబర్ బ్యాంక్ షీట్‌లో దొరకలేదు. బ్యాంక్ షీట్‌లో ఉన్న నంబర్ చూడండి.':e.message;draw()});
}
window.bcxReview=openReview;
/* ---------- list ---------- */
function wrap(k,f){var o=window[k];if(typeof o=='function')window[k]=function(){return f.call(this,o,arguments)}}
wrap('normalizeOnboardingItem',function(o,a){var r=o.apply(this,a),i=a[0]||{};if(r){r.approval=i.approval||'';r.sentAt=i.sentAt||'';r.editRequest=i.editRequest||''}return r});
/* One application per person is kept by Aadhaar and PAN on the server. The same mobile number alone marks nobody. */
window.autoDeduplicateOnboardingList=function(list){
  return (Array.isArray(list)?list:[]).map(function(x){var y=Object.assign({},x),d=/^duplicate$/i.test(String(x.bcStatus||'').trim())||/^duplicate$/i.test(String(x.stateFiStatus||'').trim());y.isAutoDuplicate=d;y.dupGroupCount=1;if(d)y.bcStatus='Duplicate';return y})};
function asked(ref){(liveOnboardingData||[]).forEach(function(x){if(key(x.ref)==key(ref))x.editRequest=''});((liveBobOnboardingObj||{}).rows||[]).forEach(function(x){if(key(x._ref)==key(ref))x._editRequest=''});reqBar()}
function reqBar(){
  var old=document.getElementById('bcx-rqs');if(old)old.remove();if(!isSuperAdmin)return;
  var l=[],seen={},put=function(o){if(o.at&&!seen[key(o.ref)]){seen[key(o.ref)]=1;l.push(o)}};
  (liveOnboardingData||[]).forEach(function(x){put({ref:x.ref,mob:x.mob,name:x.name,bank:x.bank,at:x.editRequest})});
  ((liveBobOnboardingObj||{}).rows||[]).forEach(function(x){put({ref:x._ref,mob:x._mobile,name:x._fullName,bank:'BOB',at:x._editRequest})});
  var box=document.getElementById('bcStatusSummaryContainer');if(!l.length||!box)return;
  var d=document.createElement('div');d.id='bcx-rqs';var t=document.createElement('b');t.textContent='వివరాలు మార్చమని అడిగినవి: '+l.length;d.appendChild(t);
  l.slice(0,12).forEach(function(o){var b=document.createElement('button');b.type='button';b.textContent=o.name||o.ref;b.title=o.ref;b.onclick=function(){openReview(o)};d.appendChild(b)});
  box.parentNode.insertBefore(d,box)}
/* Quick save in the table: waits for the real answer, and a KO code is always asked for. */
function quick(ref,sfi,bcs,rem,btn,was,item,done){
  if(bcs=='KO Code Generated'&&was!='KO Code Generated'){item.want=bcs;openReview(item);return}
  var txt=btn?btn.innerHTML:'';if(btn){btn.innerHTML='Wait...';btn.disabled=true}lastLocalMutationTs=Date.now();
  fetch(scriptUrl,{method:'POST',cache:'no-store',body:new URLSearchParams({action:'updateOnboarding',ref:ref,stateFiStatus:sfi,bcStatus:bcs,remark:rem})}).then(function(r){return r.json()}).then(function(d){
    if(!d||d.success===false||d.error)throw new Error(d&&d.unauthorized?'Login time అయిపోయింది. మళ్ళీ login అవ్వండి.':(d&&d.error)||'Server error');
    var t=new Date(),p=function(n){return ('0'+n).slice(-2)};var day=p(t.getDate())+'-'+p(t.getMonth()+1)+'-'+t.getFullYear();done(day,day+' '+p(t.getHours())+':'+p(t.getMinutes()),window.loggedInUserName||'');lastLocalMutationTs=Date.now();
    try{persistCurrentStateToLocalCache();updateSidebarBadges()}catch(e){}
    if(btn){btn.innerHTML='\u2714 Saved';btn.style.background='#059669'}showToast('Saved: '+ref,'success');
    setTimeout(function(){if(btn){btn.innerHTML=txt;btn.style.background='';btn.disabled=false}refreshBcOnboardingInPlace()},1000);
  }).catch(function(e){if(btn){btn.innerHTML=txt;btn.disabled=false}showToast('సేవ్ కాలేదు: '+(e.message||'Internet చూడండి'),'error')})}
var val=function(i){var e=document.getElementById(i);return e?e.value:''};
window.saveInlineBcUpdate=function(ref,btn){
  var it=(liveOnboardingData||[]).filter(function(x){return x.ref===ref})[0]||{},sfi=val('sfi-'+ref),bcs=val('bcs-'+ref),rem=val('rem-'+ref);
  quick(ref,sfi,bcs,rem,btn,it.bcStatus,{ref:ref,mob:it.mob,name:it.name,bank:it.bank},function(day,at,by){var dup=bcs=='Duplicate'||sfi=='Duplicate';it.stateFiStatus=sfi;it.bcStatus=dup?'Duplicate':bcs;it.isAutoDuplicate=dup;it.obRemarks=rem;it.updatedDate=day;it.updatedAt=at;it.updatedBy=by})};
window.saveInlineBobNewUpdate=function(i,ref,btn){
  var x=((liveBobOnboardingObj||{}).rows||[])[i]||{},sfi=val('bobnew-sfi-'+i)||'Pending',bcs=val('bobnew-bcs-'+i),rem=val('bobnew-rem-'+i).trim();
  quick(ref,sfi,bcs,rem,btn,x._status,{ref:ref,mob:x._mobile,name:x._fullName,bank:'BOB'},function(day,at,by){x._stateFiStatus=x['STATE FI STATUS']=sfi;x._status=x.Status=bcs;x._remarks=x.REMARKS=rem;x._updatedDate=x['UPDATED DATE']=day;x._updatedAt=at;x._updatedBy=by;var u=document.getElementById('bobnew-up-'+i);if(u)u.innerHTML=window.onboardingStampHtml?onboardingStampHtml(day,at,by):'Updated: '+day})};
wrap('getOnboardingProgressScore',function(o,a){var s=o.apply(this,a),t=String((a[0]||{}).bcStatus||'').trim();return t=='Documents Pending with CSP'?s+55:t=='KO Code Under Process'?s+90:s});
wrap('renderBcOnboardingTable',function(o,a){
  var r=o.apply(this,a);if(!isSuperAdmin)return r;
  Array.prototype.forEach.call(document.querySelectorAll('#bcTableBody select[id^="bcs-"]'),function(s){
    var ref=s.id.slice(4),it=liveOnboardingData.filter(function(x){return x.ref==ref})[0],tr=s.closest('tr'),cell=tr.lastElementChild,old=cell.querySelector('button[onclick^="openIndianBankViewModal"]');
    s.innerHTML=stageOptions(it?it.bcStatus:s.value);if(old)old.remove();
    var b=document.createElement('button');b.type='button';b.className='bcx-vw';b.textContent='View';b.title='Full details, remarks, approval';b.onclick=function(e){e.stopPropagation();openReview(it||{ref:ref})};if(innerWidth<900){b.style.marginLeft='8px';tr.children[1].appendChild(b)}else cell.insertBefore(b,cell.firstChild);
    tr.removeAttribute('onclick');tr.style.cursor='default';tr.title='';
    if(it&&it.approval=='Approved'&&it.bcStatus!='Rejected')tr.children[1].insertAdjacentHTML('beforeend','<span class="bcx-ok">Approved</span>');
    if(it&&it.editRequest)tr.children[1].insertAdjacentHTML('beforeend','<span class="bcx-ok bcx-rq">Edit request</span>');
  });
  reqBar();
  var box=document.getElementById('bcStatusSummaryContainer'),first=box&&box.children[1];
  if(first){
    var list=liveOnboardingData.filter(function(i){return (selectedBcBank=='ALL'||!selectedBcBank||i.bank==selectedBcBank)&&i.bcStatus!='Duplicate'&&i.stateFiStatus!='Duplicate'&&!i.isAutoDuplicate});
    var d=(document.getElementById('bcDistSelect')||{}).value;if(d&&d!='ALL')list=list.filter(function(i){return isMultiDistMatch(i.dist,d)});
    var dup=function(v,label,before){var c=before.cloneNode(true),n=c.children,on=activeStatusChip==v;c.setAttribute('onclick',"filterByChip('"+v+"')");n[0].textContent=label;n[1].textContent=list.filter(function(i){return i.bcStatus==v}).length;
      c.style.background=on?'#312e81':'#f8fafc';c.style.borderColor=on?'#312e81':'#e2e8f0';n[0].style.color=on?'#fff':'#334155';n[1].style.color=on?'#fff':'#312e81';n[1].style.background=on?'rgba(255,255,255,.22)':'#eef2ff';box.insertBefore(c,before)};
    dup('Application PDF Mailed','Application Mailed',first);dup('Documents Pending with CSP','Docs Pending with CSP',first);
    var ko=Array.prototype.filter.call(box.children,function(x){return /KO Code Generated/.test(x.textContent)})[0];if(ko)dup('KO Code Under Process','KO Code Under Process',ko);
  }
  return r});
wrap('renderBobNewOnboardingTable',function(o,a){
  var r=o.apply(this,a);if(!isSuperAdmin)return r;
  Array.prototype.forEach.call(document.querySelectorAll('#bobNewOnboardingBody select[id^="bobnew-bcs-"]'),function(s){
    var row=liveBobOnboardingObj.rows[+s.id.slice(11)]||{},tr=s.closest('tr'),v=tr.querySelector('button[onclick^="openBobNewViewModal"]');
    s.innerHTML=stageOptions(row._status||'');if(v){v.className='bcx-vw';v.textContent='View';tr.removeAttribute('onclick');tr.style.cursor='default'}
    if(row._editRequest)tr.children[2].insertAdjacentHTML('beforeend','<span class="bcx-ok bcx-rq">Edit request</span>');
    if(row._approval=='Approved')tr.children[2].insertAdjacentHTML('beforeend','<span class="bcx-ok">Approved</span>');
  });reqBar();return r});
wrap('openBobNewViewModal',function(o,a){var x=((liveBobOnboardingObj||{}).rows||[])[a[0]];if(!isSuperAdmin||!x)return o.apply(this,a);openReview({ref:x._ref,mob:x._mobile,name:x._fullName,bank:'BOB'})});
wrap('sendBcStatusWa',function(o,a){
  var s=document.getElementById('bcs-'+a[3]),v=s?s.value:'',m=String(a[0]||'').replace(/\D/g,'').slice(-10);
  if(!v){var i=((liveBobOnboardingObj||{}).rows||[]).filter(function(x){return x._ref==a[3]})[0];v=i?i._status:''}
  var t={'Documents Pending with CSP':'మీ '+a[2]+' BC Point అప్లికేషన్ డాక్యుమెంట్స్ ఇంకా మాకు అందలేదు. సంతకాలు చేసిన అప్లికేషన్, డాక్యుమెంట్స్ త్వరగా పంపండి.','KO Code Under Process':'మీ '+a[2]+' BC Point డాక్యుమెంట్స్ అందాయి. KO Code ప్రాసెస్‌లో ఉంది.'}[v];
  if(!t||m.length<10)return o.apply(this,a);
  window.open('https://wa.me/91'+m+'?text='+encodeURIComponent('నమస్కారం '+a[1]+' గారు,\nRef No: '+a[3]+'\n\n'+t+'\n\n- CSC AP Team'),'_blank','noopener')});
if(document.querySelector('#bcTableBody tr'))try{renderBcOnboardingTable()}catch(e){}
});
