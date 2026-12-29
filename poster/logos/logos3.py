import json,numpy as np
from PIL import Image,ImageFilter,ImageDraw
def clean(k,box,W,holes=True,lo=10,hi=60,sharp=0,q=80):
    im=Image.open(f'cap/{k}.jpg').convert('RGB').crop(box)
    if sharp:im=im.filter(ImageFilter.UnsharpMask(sharp,160,2))
    im=im.resize((W,round(W*im.height/im.width)),Image.LANCZOS)
    a=np.asarray(im).astype(float);d=255-a.min(2)
    if holes: al=np.clip((d-lo)/(hi-lo),0,1)
    else:
        # only the white joined to the outside goes
        m=Image.fromarray(np.where(d<lo+14,255,0).astype('uint8'));m=np.array(m);p=Image.new('L',(m.shape[1]+2,m.shape[0]+2),255);p.paste(Image.fromarray(m),(1,1));ImageDraw.floodfill(p,(0,0),128);out=np.asarray(p)[1:-1,1:-1]==128
        near=np.asarray(Image.fromarray((out*255).astype('uint8')).filter(ImageFilter.MaxFilter(5)))>0
        al=np.where(near,np.clip((d-lo)/(hi-lo),0,1),1)
    al3=np.maximum(al,1e-3)[...,None];c=np.clip((a-255*(1-al3))/al3,0,255)
    o=Image.fromarray(np.dstack([c,al*255]).astype('uint8'),'RGBA');o=o.crop(o.getchannel('A').point(lambda v:255 if v>25 else 0).getbbox());o.save(f'min/{k}.webp',quality=q,method=6);print(k,o.size)
clean('csc',(20,18,1170,645),620,False)
im=Image.open('cap/safar.jpg').convert('RGB');ImageDraw.Draw(im).rectangle((400,632,424,655),fill='white');im.save('cap/safar.jpg',quality=96)
clean('safar',(0,0,1500,700),620,False)
clean('telelaw',(70,50,592,605),460,False,14,70)
clean('apspdcl',(20,5,1340,252),640,False)
clean('apcpdcl',(55,32,750,610),520,False)
clean('estore',(0,56,1549,660),620,False,10,60,3)
clean('tyger',(6,138,652,515),600,False)
clean('sbigen',(50,20,1400,455),620,False)
# DigiPay, sharper copy if there is one
# APCPDCL: letters below are open, not filled with white
i=Image.open('min/apcpdcl.webp').convert('RGBA');a=np.asarray(i).astype(float).copy();y0=int(a.shape[0]*.80);b=a[y0:];d=255-b[...,:3].min(2);b[...,3]=np.minimum(b[...,3],np.clip((d-40)/120,0,1)*255);b[...,:3]*=0.5;a[y0:]=b;Image.fromarray(a.astype('uint8')).save('min/apcpdcl.webp',quality=85)
# APEPDCL: the sharp mark with the small copy's words, words redrawn with clean edges
im=Image.open('cap/apepdcl.jpg').convert('RGB');A=np.asarray(im).astype(int);dk=255-A.min(2)
def bb(m,x0,x1,y1):
    s=m[:y1,x0:x1];ys,xs=np.where(s);return xs.min()+x0,ys.min(),xs.max()+x0+1,ys.max()+1
bl=(A[...,2]-A[...,0]>50)
s=bb(bl,0,450,700);t=bb(bl,500,830,700);print('E',s,t);k=(s[3]-s[1])/(t[3]-t[1])
gr=((abs(A[...,2]-A[...,0])<40)&(dk>40));w=bb(gr,760,1200,600);print('text',w)
E=im.crop(s).resize((2*(s[2]-s[0]),2*(s[3]-s[1])),Image.LANCZOS);Ea=np.clip((255-np.asarray(E).astype(float)[...,0]-40)/150,0,1)
W=int((w[2]-t[0])*k*2)+10;H=2*(s[3]-s[1]);o=np.zeros((H,W,4));o[...,:3]=[128,130,133]
x0=t[2]-40;tx=im.crop((w[0]-6,t[1],w[2]+6,t[3])).resize((int((w[2]-w[0]+12)*k*2),H),Image.BICUBIC).filter(ImageFilter.GaussianBlur(7));T=np.asarray(tx).astype(float);isb=np.asarray(tx).astype(int);isb=(isb[...,2]-isb[...,0]>45)
ta=np.clip((255-T.min(2)-52)/26,0,1);ta[isb]=0;X=int((w[0]-6-t[0])*k*2);n=min(W-X,ta.shape[1]);o[:,X:X+n,3]=ta[:,:n]
ew=min(Ea.shape[1],W);m=Ea[:,:ew,None];o[:,:ew,:3]=o[:,:ew,:3]*(1-m)+np.array([42,70,150])*m;o[:,:ew,3]=np.maximum(o[:,:ew,3],Ea[:,:ew])
o[...,3]*=255;O=Image.fromarray(o.astype('uint8'),'RGBA');O=O.crop(O.getbbox());O.thumbnail((620,420),Image.LANCZOS);O.save('min/apepdcl.webp',quality=85);print(O.size)
L='praveenpuglia_indian-banks/assets/logos/';FM='Finmarks_finmarks/entities/'
B=[('sbin','SBI'),('barb','Bank of Baroda'),('punb','PNB'),('idib','Indian Bank'),('ibkl','IDBI Bank'),('utib','Axis Bank'),('hdfc','HDFC Bank')]
J=[('csc','CSC','c','min/csc.webp'),('digipay','DigiPay','c','min/digipay.webp'),('safar','CSC Safar','c','min/safar.webp'),('telelaw','Tele-Law','c','min/telelaw.webp'),('estore','Grameen eStore','c','min/estore.webp'),('digitalindia','Digital India','c','cs/3-digital-india.svg'),('aadhaar','Aadhaar','c','cs/7-aadhaar.svg')]
J+=[(k,n,'b',L+k+'/logo.svg') for k,n in B]+[(k+'s',n+' symbol','b',L+k+'/symbol.svg') for k,n in B]
J+=[('apepdcl','APEPDCL','e','min/apepdcl.webp'),('apspdcl','APSPDCL','e','min/apspdcl.webp'),('apcpdcl','APCPDCL','e','min/apcpdcl.webp')]
J+=[('muthoot','Muthoot Finance','l',FM+'muthoot-finance/full.svg'),('piramal','Piramal Finance','l',FM+'piramal-finance/full.svg'),('tyger','Tyger Capital','l','min/tyger.webp'),('idfb','IDFC First Bank','l',FM+'idfc-first-bank/full.svg'),('sbigen','SBI General','l','min/sbigen.webp')]
json.dump(J,open('min/list.json','w'))
