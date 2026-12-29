/* BC Cloud: Telugu / English for the public pages.
   1. First visit: a small window asks for the language. English is shown until something is chosen.
   2. The words come from the page /p/language-data.html, are kept in the browser, and are put in place of the page's own words.
   Pieces that already carry both languages (.bcx-en / .bcx-te) are left to the style sheet. Names, posters and typed text are not touched. */
(function(){
if(window.BCLang||/state-dashboard|csp-login|language-data/.test(location.pathname))return;window.BCLang=1;
var V='1',URL_='/p/language-data.html',H=document.documentElement,KEY='bcxLang',CK='bcxWords',
 SKIP='script,style,noscript,textarea,.bcx-en,.bcx-te,.bcx-lang,#bcxPick,.bct-who,[translate=no]'+(/poster-design/.test(location.pathname)?',.post-body':''),
 ATT=['placeholder','title','aria-label','alt'],TEL=/[\u0c00-\u0c7f]/,M=null,B=null,P=[],rec=new WeakMap(),arec=new WeakMap(),lang;
function get(k){try{return localStorage.getItem(k)}catch(e){return null}}
function put(k,v){try{localStorage.setItem(k,v)}catch(e){}}
function now(){return H.classList.contains('bcx-tel')?'te':'en'}
function dec(s){return s.indexOf('&')<0?s:s.replace(/&(?:amp;)*#(\d{4,6});/g,function(m,n){n=+n;return n>1114111?m:String.fromCodePoint(n)})}
function norm(s){return dec(s).replace(/\s+/g,' ').trim()}
function load(a){M=new Map();B=new Map();P=[];
 a.forEach(function(r){var o=[r[0],r[1]===0?null:r[1],r[2]===0?null:r[2]];
  if(r[0].indexOf('{}')>=0)P.push([new RegExp('^'+r[0].replace(/[.*+?^${}()|[\]\\]/g,'\\$&').replace(/\\\{\\\}/g,'(.{1,80}?)')+'$'),o]);
  else{M.set(r[0],o);[r[1],r[2]].forEach(function(x){if(x&&!B.has(x))B.set(x,o)})}})}
/* The words for this text in the language now chosen, or null to leave it as it is. */
function look(k){
 if(!M||!k)return null;var i=lang=='te'?2:1,o=M.get(k)||B.get(k);
 if(o)return o[i]!=null?o[i]:o[0]===k?null:o[0];
 if(k.length<200)for(var j=0;j<P.length;j++){var m=P[j][0].exec(k);if(m){var t=P[j][1][i],n=1;return t==null?null:t.replace(/\{\}/g,function(){return m[n++]||''})}}
 return null}
function swap(v){var t=look(norm(v));if(t==null)return null;return(/^[.,;:!?)]/.test(t)?'':/^\s*/.exec(v)[0]&&' ')+t+(/\s$/.test(v)?' ':'')}
function text(n){var v=n.data;if(!/[A-Za-z\u0c00-\u0c7f]|&#/.test(v)&&!rec.has(n))return;
 var r=rec.get(n),src=r&&r[1]===v?r[0]:v,t=swap(src),out=t==null?src:t;
 if(out===v&&!r)return;
 var p=n.parentNode;if(p&&p.nodeName=='OPTION'&&!p.hasAttribute('value')&&out!==v)p.setAttribute('value',p.value);
 rec.set(n,[src,out]);if(out!==v)n.data=out}
function atts(e){for(var i=0;i<ATT.length;i++){var a=ATT[i],v=e.getAttribute(a);if(!v)continue;
 var all=arec.get(e)||{},r=all[a],src=r&&r[1]===v?r[0]:v,t=look(norm(src)),out=t==null?src:t;
 if(out===v&&!r)continue;all[a]=[src,out];arec.set(e,all);if(out!==v)e.setAttribute(a,out)}}
function walk(n){
 if(n.nodeType==3){var p=n.parentElement;if(p&&!p.closest(SKIP))text(n);return}
 if(n.nodeType!=1||n.closest(SKIP))return;go(n)}
function go(e){if(e.hasAttributes())atts(e);for(var c=e.firstChild;c;c=c.nextSibling)if(c.nodeType==3)text(c);else if(c.nodeType==1&&!c.matches(SKIP))go(c)}
function all(){lang=now();H.lang=lang;if(M&&document.body)walk(document.body)}
var tries=0;
function need(){if(M||tries)return;tries=1;
 try{var c=get(CK);if(c&&c.slice(0,V.length+1)===V+'|'){load(JSON.parse(c.slice(V.length+1)));return}}catch(e){M=null}
 fetch(URL_+'?v='+V).then(function(r){if(!r.ok)throw 0;return r.text()}).then(function(h){
  var d=new DOMParser().parseFromString(h,'text/html').getElementById('bcx-words'),t=d.textContent,a=JSON.parse(t);load(a);put(CK,V+'|'+JSON.stringify(a));all()
 }).catch(function(){tries=0;M=null})}
lang=now();need();
/* Space between letters, and fonts without Telugu, break joined Telugu letters. The poster page keeps its own fonts. */
if(!/poster-design/.test(location.pathname))(function(){var c=document.createElement('style');c.textContent='html.bcx-tel body *{letter-spacing:0!important}html.bcx-tel body :not(i):not([class*="icon"]):not([class*="fa-"]){font-family:"Anek Telugu","Nirmala UI","Noto Sans Telugu","Segoe UI",sans-serif!important}';(document.head||H).appendChild(c)})();
new MutationObserver(function(l){
 var t=now();if(t!==lang){if(!M)need();return all()}
 if(!M)return;
 l.forEach(function(m){if(m.type=='characterData')walk(m.target);else if(m.type=='attributes'){if(m.target!==H&&!m.target.closest(SKIP))atts(m.target)}else m.addedNodes.forEach(walk)})
}).observe(H,{childList:true,subtree:true,characterData:true,attributes:true,attributeFilter:['class'].concat(ATT)});
['alert','confirm'].forEach(function(k){var o=window[k];window[k]=function(m){var t=typeof m=='string'?look(norm(m)):null;return o.call(window,t==null?m:t)}});
/* ---- the window */
function pick(){
 if(get(KEY)||document.getElementById('bcxPick'))return;
 var s=document.createElement('style');s.textContent='#bcxPick{position:fixed;inset:0;z-index:2147483600;background:rgba(10,26,54,.5);display:flex;align-items:center;justify-content:center;padding:16px}#bcxPick .b{background:#fff;border-radius:18px;max-width:350px;width:100%;box-sizing:border-box;padding:24px 22px 22px;text-align:center;box-shadow:0 20px 60px rgba(10,26,54,.35);font-family:"Anek Telugu","Segoe UI",sans-serif;color:#14203a;position:relative}#bcxPick b{display:block;font-size:20px;line-height:1.35;font-weight:700}#bcxPick p{margin:2px 0 18px;font-size:16px;line-height:1.5;color:#566178}#bcxPick .r{display:flex;gap:10px}#bcxPick .r button{flex:1;min-height:54px;border-radius:12px;border:1.5px solid #12294f;background:#fff;color:#12294f;font:700 18px/1.3 "Anek Telugu","Segoe UI",sans-serif;cursor:pointer;padding:8px}#bcxPick .r button:first-child,#bcxPick .r button:hover{background:#12294f;color:#fff}#bcxPick .x{position:absolute;top:6px;right:6px;width:44px;height:44px;border:0;background:none;color:#566178;font:400 26px/1 sans-serif;cursor:pointer}#bcxPick button:focus-visible{outline:3px solid #c9982e;outline-offset:2px}';
 var o=document.createElement('div');o.id='bcxPick';o.innerHTML='<div class="b" role="dialog" aria-modal="true" aria-labelledby="bcxPickT"><button type="button" class="x" aria-label="Close">\u00d7</button><b id="bcxPickT">Choose your language</b><p lang="te">\u0c2e\u0c40 \u0c2d\u0c3e\u0c37 \u0c0e\u0c02\u0c1a\u0c41\u0c15\u0c4b\u0c02\u0c21\u0c3f</p><div class="r"><button type="button" data-l="en">English</button><button type="button" data-l="te" lang="te">\u0c24\u0c46\u0c32\u0c41\u0c17\u0c41</button></div></div>';
 function done(l){put(KEY,l);H.classList.toggle('bcx-tel',l=='te');o.remove();s.remove();document.removeEventListener('keydown',key,true)}
 function key(e){if(e.key=='Escape')done('en');if(e.key=='Tab'){var q=[].slice.call(o.querySelectorAll('button')),i=q.indexOf(document.activeElement);e.preventDefault();q[(i+(e.shiftKey?-1:1)+q.length)%q.length].focus()}}
 o.addEventListener('click',function(e){var b=e.target.closest('button');if(b)done(b.getAttribute('data-l')||'en')});
 document.head.appendChild(s);document.body.appendChild(o);document.addEventListener('keydown',key,true);o.querySelector('[data-l=en]').focus({preventScroll:true})}
function ready(){all();pick()}
if(document.readyState=='loading')document.addEventListener('DOMContentLoaded',ready);else ready();
})();
