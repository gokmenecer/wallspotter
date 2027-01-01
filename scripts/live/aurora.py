import cv2,numpy as np,subprocess
W,H,FPS,N=1080,2400,30,240; tau=2*np.pi; q=4; w,h=W//q,H//q
Y,X=np.mgrid[0:h,0:w].astype(np.float32); Y=Y*q+q/2; X=X*q+q/2
gy,gx=np.mgrid[0:H,0:W].astype(np.float32)
up=lambda a:cv2.resize(np.float32(a),(W,H),interpolation=cv2.INTER_LINEAR)
ss=lambda a,b,v:(lambda t:t*t*(3-2*t))(np.clip((v-a)/(b-a),0,1))
load=lambda n:cv2.resize(cv2.imread(f'/home/claude/wallspotter/static/assets/originals/{n}.jpg'),(W,H),interpolation=cv2.INTER_AREA)
def out(n): return subprocess.Popen(['ffmpeg','-y','-loglevel','error','-f','rawvideo','-pix_fmt','bgr24','-s',f'{W}x{H}','-r',str(FPS),'-i','-','-c:v','libx264','-preset','medium','-crf','18','-x264-params','ipratio=1.0:pbratio=1.0:mbtree=0','-pix_fmt','yuv420p','-movflags','+faststart',f'/mnt/user-data/outputs/{n}.mp4'],stdin=subprocess.PIPE)
b3=lambda g:cv2.merge([g,g,g])

# ---------- aurora ----------
im=load('aurora-over-the-frozen-lake')
ridge=np.array([(0,487),(30,515),(62,545),(75,522),(100,558),(165,577),(190,520),(222,455),(238,425),(262,418),(300,440),(325,480),(340,560),(348,598),(380,592),(430,615),(470,628),(490,648),(530,640),(600,615),(660,580),(720,545)])*1.5
poly=np.vstack([ridge,[(W,0),(0,0)]]).astype(np.int32)
M0=np.zeros((H,W),np.uint8); cv2.fillPoly(M0,[poly],1)
k=cv2.getStructuringElement(cv2.MORPH_ELLIPSE,(37,37)); gc=np.where(M0==1,cv2.GC_PR_FGD,cv2.GC_PR_BGD).astype(np.uint8)
gc[cv2.erode(M0,k)==1]=cv2.GC_FGD; gc[cv2.dilate(M0,k)==0]=cv2.GC_BGD
c=slice(480,1080); g2=gc[c].copy(); cv2.grabCut(im[c],g2,None,np.zeros((1,65)),np.zeros((1,65)),4,cv2.GC_INIT_WITH_MASK); gc[c]=g2
M=np.uint8((gc==1)|(gc==3)); M=cv2.morphologyEx(M,cv2.MORPH_OPEN,np.ones((5,5),np.uint8))
n_,lab=cv2.connectedComponents(M); M=np.uint8(lab==lab[5,5]); cv2.imwrite('/tmp/mask.png',M*255)
a=cv2.GaussianBlur(M.astype(np.float32),(0,0),1.6); A=b3(a)
src=cv2.erode(M,cv2.getStructuringElement(cv2.MORPH_ELLIPSE,(21,21)))
med=cv2.medianBlur(im,13)
_,lb=cv2.distanceTransformWithLabels(1-src,cv2.DIST_L2,5,labelType=cv2.DIST_LABEL_PIXEL)   # nearest sky pixel
ys,xs=np.nonzero(src); lut=np.zeros((lb.max()+1,3),np.float32); lut[lb[ys,xs]]=cv2.GaussianBlur(med,(0,0),2)[ys,xs]
F=lut[lb]; m=src[...,None].astype(np.float32); S=F.copy()
for sg in(4,12): 
    far=b3(ss(0,60 if sg==12 else 14,cv2.distanceTransform(1-src,cv2.DIST_L2,5)).astype(np.float32)); S=S*(1-far)+cv2.GaussianBlur(F,(0,0),sg)*far
S=cv2.GaussianBlur(S,(0,0),2.5); med=med.astype(np.float32)
stars=(im.astype(np.float32)-med)*b3(cv2.GaussianBlur(cv2.erode(M,np.ones((19,19),np.uint8)).astype(np.float32),(0,0),4))
ice=ss(1270,1420,Y)*(1-ss(2100,2400,Y)); base=im.astype(np.float32); p=out('aurora-live')
rng=np.random.default_rng(3); tw=up(cv2.resize(rng.random((60,27)).astype(np.float32),(w,h)))*tau
for f in range(N):
    t=tau*f/N; yy=1-ss(700,1000,Y)*.6
    dx=yy*(34*np.sin(Y*.0042+X*.0025-t)+15*np.sin(Y*.009-X*.006+2*t+1)); dy=yy*(16*np.sin(X*.006+t+.5)+7*np.sin(X*.013-2*t))
    s=cv2.remap(S,gx-up(dx),gy-up(dy),cv2.INTER_LINEAR,borderMode=cv2.BORDER_REFLECT)
    gl=1+.20*np.sin(X*.008+Y*.0012-t)+.12*np.sin(X*.017-Y*.002+2*t+2)
    sky=s*b3(up(gl))+stars*b3(1+.35*np.sin(2*t+tw))
    gi=up(1+ice*(.16*np.sin(X*.006+Y*.002-t)+.08*np.sin(X*.012+2*t)))
    o=sky*A+base*b3(gi)*(1-A); p.stdin.write(np.clip(o,0,255).astype(np.uint8).tobytes())
p.stdin.close(); p.wait()

# ---------- storm ----------
im=load('storm-glow-i'); p=out('storm-glow-live')
sky=up(1-ss(1380,1590,Y)); grass=ss(1790,2150,Y); near=ss(1760,2400,Y)
ember=np.exp(-(((X-760)/330)**2+((Y-1400)/200)**2)); crest=np.exp(-(((X-640)/300)**2+((Y-470)/230)**2)); sun=np.exp(-(((X-775)/420)**2+((Y-1675)/70)**2))
fl1=up(.8+.35*np.sin(X*.004)+.2*np.sin(Y*.005+1)); 
for f in range(N):
    u=f/N; t=tau*u
    gust=np.sin(X*.0055+Y*.002-2*t)+.5*np.sin(X*.012-Y*.004-3*t+1)
    dx=up(grass*(4+15*near)*(.75*gust)+grass*2.2*np.sin(X*.045+Y*.03-5*t)); dy=up(grass*(1+5*near)*np.sin(X*.0055+Y*.002-2*t+.9))
    wt=1-abs(2*u-1)
    mk=lambda ph:cv2.remap(im,gx-dx-sky*fl1*46*(ph-.5),gy-dy+sky*12*(ph-.5),cv2.INTER_CUBIC,borderMode=cv2.BORDER_REFLECT)
    o=cv2.addWeighted(mk(u),wt,mk((u+.5)%1),1-wt,0)
    bolt=.9*np.exp(-((u-.34)/.035)**2)+.5*np.exp(-((u-.45)/.05)**2)   # slow, soft sheet lightning
    g=up(1+.16*ember*np.sin(2*t)+.07*ember*np.sin(5*t+1)+.06*sun*np.sin(3*t)+.75*bolt*crest)
    o=cv2.multiply(o,b3(g),dtype=cv2.CV_8U); p.stdin.write(o.tobytes())
p.stdin.close(); p.wait()
