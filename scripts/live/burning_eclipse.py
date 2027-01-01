import cv2,numpy as np
src=open('live2.py').read().split('# ---------- aurora')[0]; exec(src)
im=load('burning-eclipse'); cx,cy,R=529,1105,207
rng=np.random.default_rng(7)
# ---- where things may move: open sky, never rock, disc or figure
P=np.array([(0,0),(W,0),(W,1270),(985,1270),(900,1470),(860,1600),(760,1660),(600,1745),(440,1730),(290,1600),(190,1560),(130,1300),(0,1290)],np.int32)
m=np.zeros((H,W),np.uint8); cv2.fillPoly(m,[P],255); skyM=cv2.resize(cv2.GaussianBlur(m,(0,0),28),(w,h),interpolation=cv2.INTER_AREA)/255.
skyM=np.clip(skyM*1.6-.6,0,1)
r=np.hypot(X-cx,Y-cy); th=np.arctan2(Y-cy,X-cx); ux,uy=(X-cx)/(r+1e-3),(Y-cy)/(r+1e-3)
outside=ss(R+4,R+26,r); ring=outside*(1-ss(262,340,r)); wide=ss(250,420,r)*skyM
f32=im.astype(np.float32); hot=cv2.GaussianBlur(np.clip((f32[...,2]-f32[...,0]-40)/150,0,1),(0,0),9)   # fire-coloured areas
# ---- seamless noise that scrolls a whole tile per loop
def tile(hh,ww,sc):
    a=rng.standard_normal((hh,ww)); F=np.fft.fft2(a); fy=np.fft.fftfreq(hh)[:,None]; fx=np.fft.fftfreq(ww)[None]
    o=np.real(np.fft.ifft2(F*np.exp(-((fy*sc[0])**2+(fx*sc[1])**2)*20))); return (o/o.std()).astype(np.float32)
T1,T2=tile(300,w,(26,13)),tile(200,w,(12,7)); iy=np.arange(h)
A=tile(64,720,(7,26)); ang=((th+np.pi)/tau*720).astype(int)%720; rad=np.clip(((r-R)/2).astype(int),0,63)

# only the fire below the eclipse moves; ring, disc, clouds, rock and figure stay still
below=ss(1330,1470,Y)*ss(275,350,r)
fire=below*skyM; lit=np.clip(below*(1-ss(1930,2040,Y)),0,1); L0=up(lit)*hot

# --- turbulent rising flow: upward drift + curl noise, followed along its streamlines
def smooth(sg): 
    a=cv2.GaussianBlur(rng.standard_normal((h+80,w+80)).astype(np.float32),(0,0),sg)[40:40+h,40:40+w]; return a/a.std()
psi=smooth(26)*26+smooth(13)*9+smooth(7)*2.6                       # stream function (quarter-size pixels)
cy_,cx_=np.gradient(psi); spd=fire*(1+.25*smooth(40))
vx=(cy_*.95)*fire*16; vy=(-15*spd-cx_*.95*fire*16*.8)              # quarter-size px per life
K=24; gy4,gx4=np.mgrid[0:h,0:w].astype(np.float32); vx,vy=vx.astype(np.float32),vy.astype(np.float32)
def trace(sign):
    px,py=gx4.copy(),gy4.copy(); O=[np.zeros((2,h,w),np.float32)]
    for _ in range(K//2):
        a=cv2.remap(vx,px,py,cv2.INTER_LINEAR,borderMode=cv2.BORDER_REPLICATE); b=cv2.remap(vy,px,py,cv2.INTER_LINEAR,borderMode=cv2.BORDER_REPLICATE)
        px=px+sign*a*1.9/K; py=py+sign*b*1.9/K; O.append(np.stack([px-gx4,py-gy4]))
    return O
bwd,fwd=trace(-1),trace(1); D=np.stack(fwd[:0:-1]+bwd)             # index 0: sampled ahead ... K: sampled behind
off=.5*(smooth(38)*.5+.5)
yy4,xx4=np.mgrid[0:h,0:w]
def disp(ph):
    k=ph*K; i=np.clip(k.astype(int),0,K-1); fr=(k-i)[None]
    return (D[i,:,yy4,xx4].transpose(2,0,1)*(1-fr)+D[i+1,:,yy4,xx4].transpose(2,0,1)*fr)*q
base=im.astype(np.float32); low=cv2.GaussianBlur(base,(0,0),22); J=3; cyc=3
Fm=b3(up(ss(0,.25,fire)))
p=out('burning-eclipse-live')
for f in range(N):
    u=f/N; t=tau*u; acc=0; ws=0; w2=0
    for j in range(J):
        ph=(cyc*u+off+j/J)%1; wt=np.sin(np.pi*ph)**2; d=disp(ph)
        mx,my=gx+up(d[0]),gy+up(d[1]); wu=up(wt)
        x=cv2.remap(base,mx,my,cv2.INTER_CUBIC,borderMode=cv2.BORDER_REFLECT)-cv2.remap(low,mx,my,cv2.INTER_LINEAR,borderMode=cv2.BORDER_REFLECT)
        l=cv2.remap(low,mx,my,cv2.INTER_LINEAR,borderMode=cv2.BORDER_REFLECT); acc=acc+b3(wu)*x; ws=ws+wu; w2=w2+wu*wu
        lo=b3(wu)*l if j==0 else lo+b3(wu)*l
    gain=1/np.sqrt(w2); o=lo/b3(ws)+acc*b3(.72*gain+.28/ws)        # keep the crispness that blending would wash out
    o=o*Fm+base*(1-Fm)
    n=.6*T1[(iy+int(round(u*300)))%300]+.4*T2[(iy+int(round(u*400)))%200]
    G=1+(up(np.clip(1.01+.065*np.clip(n,-1.6,1.6),.86,1.16))-1)*L0
    o=cv2.multiply(o,cv2.merge([np.where(G<1,G**2.6,G),np.where(G<1,G**1.25,G),np.where(G<1,G**.3,G)]),dtype=cv2.CV_32F)
    p.stdin.write(np.clip(o,0,255).astype(np.uint8).tobytes())
p.stdin.close(); p.wait(); print('max shift px',np.abs(D).max()*q)
