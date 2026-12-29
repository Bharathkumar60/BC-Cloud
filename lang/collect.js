const {chromium}=require('playwright-core');const fs=require('fs');
(async()=>{
const urls=fs.readFileSync('/tmp/w/urls','utf8').trim().split('\n').filter(u=>!/state-dash|csp-login/.test(u));urls.unshift('https://www.bccloud.in/');
const b=await chromium.launch({executablePath:'/opt/pw-browsers/chromium-1243/'+fs.readdirSync('/opt/pw-browsers/chromium-1243').find(x=>/chrome/.test(x))+'/chrome',proxy:process.env.HTTPS_PROXY?{server:process.env.HTTPS_PROXY}:undefined});
const c=await b.newContext({viewport:{width:1300,height:900},ignoreHTTPSErrors:false});
const seen={},out=[];
for(const u of urls){const p=await c.newPage();try{await p.goto(u,{waitUntil:'load',timeout:45000})}catch(e){console.log('ERR',u,e.message.slice(0,90))}
await p.waitForTimeout(1200);
const r=await p.evaluate(()=>{const o=[];const w=document.createTreeWalker(document.documentElement,5);let n;while(n=w.nextNode()){const e=n.nodeType==3?n.parentElement:n;if(!e||e.closest('script,style,noscript,head,.bcx-en,.bcx-te,.bcx-lang,textarea'))continue;
if(n.nodeType==3){const t=n.data.replace(/\s+/g,' ').trim();if(t&&/[a-z\u0c00-\u0c7f]/i.test(t))o.push([e.tagName=='OPTION'?'O'+(e.hasAttribute('value')?'':'!'):'T',t])}
else for(const k of['placeholder','title','aria-label','alt','data-label'])if(e.getAttribute(k)&&/[a-z\u0c00-\u0c7f]/i.test(e.getAttribute(k)))o.push([k,e.getAttribute(k).trim()])}return o});
const n=u.split('/').pop()||'home';for(const x of r){const k=x[1];if(!seen[k]){seen[k]=1;out.push([n,...x])}}
console.log(n,r.length);await p.close()}
fs.writeFileSync('strings.json',JSON.stringify(out));console.log(out.length,out.reduce((a,x)=>a+x[2].length,0));await b.close()})()
