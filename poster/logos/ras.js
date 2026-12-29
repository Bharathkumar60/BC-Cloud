const {chromium}=require('playwright'),fs=require('fs'),{optimize}=require('/root/w/npm/node_modules/svgo');
(async()=>{const b=await chromium.launch(),p=await b.newPage();const J=JSON.parse(fs.readFileSync('min/list.json'));const out=[];
for(const [k,n,g,f] of J){let uri;
 if(f.endsWith('webp'))uri='data:image/webp;base64,'+fs.readFileSync(f).toString('base64');
 else{let s=fs.readFileSync(f,'utf8');try{s=optimize(s,{multipass:true,floatPrecision:2,plugins:[{name:'preset-default',params:{overrides:{removeViewBox:false}}}]}).data}catch(e){console.log('svgo',k,e.message)}
  uri='data:image/svg+xml;base64,'+Buffer.from(s).toString('base64')}
 // trim empty margin and size through the browser
 const r=await p.evaluate(async([u,svg])=>{const i=new Image();i.src=u;await i.decode();const S=900/Math.max(i.width,i.height),c=document.createElement('canvas');c.width=Math.round(i.width*S);c.height=Math.round(i.height*S);const x=c.getContext('2d');x.drawImage(i,0,0,c.width,c.height);const d=x.getImageData(0,0,c.width,c.height).data;let a=c.width,b=c.height,e=0,f=0;for(let y=0;y<c.height;y++)for(let X=0;X<c.width;X++)if(d[(y*c.width+X)*4+3]>12){a=Math.min(a,X);e=Math.max(e,X);b=Math.min(b,y);f=Math.max(f,y)}
  const w=e-a+1,h=f-b+1,q=document.createElement('canvas');const k=Math.min(1,640/w,420/h);q.width=Math.round(w*k);q.height=Math.round(h*k);q.getContext('2d').drawImage(c,a,b,w,h,0,0,q.width,q.height);return{iw:i.width,ih:i.height,a:a/S,b:b/S,w:w/S,h:h/S,webp:q.toDataURL('image/webp',.86)}},[uri]);
 if(f.endsWith('svg')){let s=Buffer.from(uri.split(',')[1],'base64').toString();const m=s.match(/<svg[^>]*>/)[0];const vb=(m.match(/viewBox="([^"]+)"/)||[,`0 0 ${r.iw} ${r.ih}`])[1].split(/[ ,]+/).map(Number);const sc=Math.max(vb[2]/r.iw,vb[3]/r.ih);
  const nv=[vb[0]+r.a*sc,vb[1]+r.b*sc,r.w*sc,r.h*sc].map(v=>+v.toFixed(2)),W=700,H=Math.round(W*nv[3]/nv[2]);
  const nm=m.replace(/ (width|height|viewBox)="[^"]*"/g,'').replace('<svg',`<svg width="${W}" height="${H}" viewBox="${nv.join(' ')}"`);s=s.replace(m,nm);const su='data:image/svg+xml;base64,'+Buffer.from(s).toString('base64');uri=su.length<r.webp.length*1.25?su:r.webp}
 console.log(k,uri.slice(5,16),(uri.length/1024).toFixed(1));out.push([k,n,g,uri])}
fs.writeFileSync('/root/w/src/logos.js','/* built-in logos: key, name, group, picture. Each logo belongs to its owner. */\nvar LOGOS='+JSON.stringify(out).replace(/\],\[/g,'],\n[')+';\n');
await p.setViewportSize({width:1500,height:600});await p.setContent('<body style="margin:0;display:flex;flex-wrap:wrap;font:11px sans-serif">'+out.map(o=>`<div style="width:164px;height:110px;border:1px solid #ddd"><img style="width:156px;height:86px;object-fit:contain" src="${o[3]}"><br>${o[1]}</div>`).join(''));await p.waitForTimeout(400);await p.screenshot({path:'s5.png',fullPage:true});await b.close();console.log(fs.statSync('/root/w/src/logos.js').size)})()
