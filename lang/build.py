import json,re,sys
s=json.load(open('/tmp/t/strings.json')); TE=re.compile('[\u0c00-\u0c7f]')
D={}
def put(k,v):
    if '||' in v: en,te=v.split('||')
    elif TE.search(v): en,te=None,v
    else: en,te=v,None
    if en=='~': en=te=''
    if en is not None and TE.search(en): sys.exit('te in en '+k)
    if en is None and TE.search(k): sys.exit('mixed key with te only: '+k)
    if te is None and not TE.search(k) : print('note: en given for english key',k,'=>',v)
    d=D.setdefault(k,{})
    if en is not None and en!=k: d['e']=en
    if te is not None and te!=k: d['t']=te
done=set()
for f in '123':
    for l in open(f'/tmp/t/tr/{f}.txt',encoding='utf8'):
        i,v=l.rstrip('\n').split('|',1); done.add(int(i)); put(s[int(i)][2],v)
for l in open('/tmp/t/tr/dyn.txt',encoding='utf8'):
    k,v=l.rstrip('\n').split('|',1); put(k,v)
miss=[(i,x[2]) for i,x in enumerate(s) if i not in done and x[2] not in D and TE.search(x[2])]
print('telugu without english:',miss)
print('english without telugu:',[x[2] for i,x in enumerate(s) if i not in done and x[2] not in D and not TE.search(x[2]) and not re.match(r'(\d+ (Year|Month|KM)|REG \d)',x[2])])
out=[[k,d.get('e',0) if 'e' in d else 0,d.get('t',0) if 't' in d else 0] for k,d in D.items()]
j=json.dumps(out,ensure_ascii=True,separators=(',',':')).replace('<','\\u003c').replace('&','\\u0026')
open('/tmp/t/dict.json','w').write(j); print(len(out),len(j),len(json.dumps(out,ensure_ascii=False).encode()))
