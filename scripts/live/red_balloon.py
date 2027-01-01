import cv2,numpy as np,subprocess
W,H,FPS,N=1080,2400,30,180
im=cv2.resize(cv2.imread('/home/claude/wallspotter/static/assets/originals/red-balloon-over-the-lake.jpg'),(W,H),interpolation=cv2.INTER_AREA)
q=4; w,h=W//q,H//q
Y,X=np.mgrid[0:h,0:w].astype(np.float32); Y=Y*q+q/2; X=X*q+q/2
up=lambda a:cv2.resize(a,(W,H),interpolation=cv2.INTER_LINEAR)
ss=lambda a,b,v:(lambda t:t*t*(3-2*t))(np.clip((v-a)/(b-a),0,1))
gy,gx=np.mgrid[0:H,0:W].astype(np.float32)
tau=2*np.pi
bx,by=540,905                                   # balloon centre
r=np.sqrt(((X-bx)/1.0)**2+((Y-by-60)/1.25)**2)
ball=1-ss(255,430,r)                            # moves rigidly inside, fades out in the sky
water=ss(1500,1600,Y)
sky=(1-ss(1120,1290,Y))*(ss(270,480,r))         # clouds only
depth=np.clip((Y-1490)/(H-1490),0.001,1)
persp=1/(depth+0.10)                            # ripples get finer toward the horizon
glow=np.exp(-(((X-540)/170)**2+((Y-1090)/150)**2))
refl=np.exp(-((X-540)/190)**2)*water
sky3,drift=up(sky),70.0

rng=np.random.default_rng(11); K=24; J=3
def smooth(sg):
    a=cv2.GaussianBlur(rng.standard_normal((h+120,w+120)).astype(np.float32),(0,0),sg)[60:60+h,60:60+w]; return a/a.std()
psi=smooth(34)*34+smooth(17)*9; cy_,cx_=np.gradient(psi)
vx=np.float32(sky*(21*(1+.22*smooth(45))+cy_*6)); vy=np.float32(sky*(-2.5-cx_*6))      # clouds drift right, gently curling
gy4,gx4=np.mgrid[0:h,0:w].astype(np.float32); yy4,xx4=np.mgrid[0:h,0:w]
def trace(sign):
    px,py=gx4.copy(),gy4.copy(); O=[np.zeros((2,h,w),np.float32)]
    for _ in range(K//2):
        u_=cv2.remap(vx,px,py,cv2.INTER_LINEAR,borderMode=cv2.BORDER_REPLICATE); v_=cv2.remap(vy,px,py,cv2.INTER_LINEAR,borderMode=cv2.BORDER_REPLICATE)
        px=px+sign*u_/K; py=py+sign*v_/K; O.append(np.stack([px-gx4,py-gy4]))
    return O
bwd,fwd=trace(-1),trace(1); D=np.stack(fwd[:0:-1]+bwd); off=.45*(smooth(50)*.5+.5)
def disp(ph):
    k=ph*K; i=np.clip(k.astype(int),0,K-1); fr=(k-i)[None]
    return (D[i,:,yy4,xx4].transpose(2,0,1)*(1-fr)+D[i+1,:,yy4,xx4].transpose(2,0,1)*fr)*q
base=im.astype(np.float32); low=cv2.GaussianBlur(base,(0,0),22); b3=lambda g:cv2.merge([g,g,g]); Sm=b3(up(np.float32(ss(0,.25,sky))))
L=cv2.INTER_LINEAR; R_=cv2.BORDER_REFLECT
p=subprocess.Popen(['ffmpeg','-y','-loglevel','error','-f','rawvideo','-pix_fmt','bgr24','-s',f'{W}x{H}','-r',str(FPS),'-i','-','-c:v','libx264','-preset','medium','-crf','17','-x264-params','ipratio=1.0:pbratio=1.0:mbtree=0','-pix_fmt','yuv420p','-movflags','+faststart','/mnt/user-data/outputs/red-balloon-live.mp4'],stdin=subprocess.PIPE)
for f in range(N):
    t=f/N; a=tau*t
    dy=ball*(9*np.sin(a)+2*np.sin(2*a+1)); dx=ball*4*np.sin(a+1.3)
    amp=water*(1.5+11*depth)
    s1=np.sin(persp*9+X*.006-3*a); s2=np.sin(persp*15-X*.011-4*a+1.7); s3=np.sin(X*.02+depth*22+2*a)
    dx=dx+amp*(.75*s1+.45*s2); dy=dy+amp*(.35*s2+.25*s3)
    DX,DY=up(dx.astype(np.float32)),up(dy.astype(np.float32))
    still=cv2.remap(im,gx-DX,gy-DY,cv2.INTER_CUBIC,borderMode=R_).astype(np.float32)
    hi=lo=0; ws=w2=0
    for j in range(J):
        ph=(t+off+j/J)%1; wu=up(np.float32(np.sin(np.pi*ph)**2)); d=disp(ph); mx,my=np.float32(gx-DX+up(np.float32(d[0]))),np.float32(gy-DY+up(np.float32(d[1])))
        l=cv2.remap(low,mx,my,L,borderMode=R_); x=cv2.remap(base,mx,my,cv2.INTER_CUBIC,borderMode=R_)-l
        hi=hi+b3(wu)*x; lo=lo+b3(wu)*l; ws=ws+wu; w2=w2+wu*wu
    o=lo/b3(ws)+hi*b3(.72/np.sqrt(w2)+.28/ws); o=o*Sm+still*(1-Sm)
    fl=.55*np.sin(3*a)+.3*np.sin(7*a+.8)+.15*np.sin(11*a+2)
    g=up((1+.13*fl*glow+.10*fl*refl+.05*refl*s1).astype(np.float32))
    p.stdin.write(np.clip(o*b3(g),0,255).astype(np.uint8).tobytes())
p.stdin.close(); p.wait()
