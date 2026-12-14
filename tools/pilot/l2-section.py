"""New direct pair for the P1 works. Geometry in world metres. Does not touch the existing coal line."""
import sys,json,math
from pathlib import Path
import numpy as np
from scipy.interpolate import CubicSpline,PchipInterpolator
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'planner'))
from ground import Ground

g=Ground(sys.argv[1])
out=Path(sys.argv[2])
xy=np.array([[1052,-808],[1052,-750],[1078,-684],[1142,-634],[1175,-568],[1176,-430],
 [1176,-280],[1188,-162],[1228,-100],[1240,-42],[1268,26],[1312,78],[1352,154],[1350,235],
 [1311,290],[1249,335],[1202,406],[1200,504],[1220,561],[1272,584]],dtype=float)
s=np.r_[0,np.cumsum(np.linalg.norm(np.diff(xy,axis=0),axis=1))]
f=CubicSpline(s,xy,bc_type=((1,[0,1]),(1,[1,0])))
t=np.linspace(0,s[-1],int(s[-1]*2)+1)
def line(t,offset):
    d=f(t,1)
    return f(t)+offset*np.column_stack((d[:,1],-d[:,0]))/np.linalg.norm(d,axis=1)[:,None]
ground=np.maximum.reduce([g.z(*line(t,i).T) for i in np.arange(-4,17,1)])
# Minimum grade-constrained envelope plus a smoothed vertical profile.
from scipy.ndimage import gaussian_filter1d
floor=ground+5.5
floor[t<32]=np.maximum(floor[t<32],146)
floor[t>s[-1]-30]=np.maximum(floor[t>s[-1]-30],170)
for j in range(2):
 for i in range(1,len(t)):floor[i]=max(floor[i],floor[i-1]-.029)
 floor=floor[::-1]
floor=gaussian_filter1d(floor,26)
for i in range(0,len(t),220):
 k=i+np.argmax(ground[i:i+220])
 print(round(t[k]),f(t[k]).round().astype(int),round(ground[k]),round(floor[k]))
marks=[0]
while marks[-1]<t[-1]-1e-6:
 u=marks[-1]
 for length in [80,68,56,44,36,28,22,16]:
    v=min(u+length,t[-1]);v=t[-1] if t[-1]-v<15 else v
    q=f(np.linspace(u,v,15),1)
    if np.ptp(np.unwrap(np.arctan2(q[:,1],q[:,0])))<.54:break
 marks.append(v)
z=np.ceil(np.interp(marks,t,floor)*10)/10
h=PchipInterpolator(marks,z)
left=[]
for offset in (0,10):
 pts=line(np.array(marks),offset)
 track=[]
 for i,(a,b) in enumerate(zip(marks,marks[1:])):
    def tangent(u):
        d=(line(np.array([u+.01]),offset)[0]-line(np.array([u-.01]),offset)[0])/.02
        return np.r_[d,0 if u in [0,t[-1]] else h(u,1)]*(b-a)
    track.append([np.r_[pts[i],z[i]],np.r_[pts[i+1],z[i+1]],tangent(a),tangent(b)])
 left.append(track)
length=grade=0
radius=gap=1e6
piers=[]
for j,track in enumerate(left):
 for idx,(a,b,da,db) in enumerate(track):
    u=np.linspace(0,1,240)
    curve=CubicSpline([0,1],np.array([a,b]),bc_type=((1,da),(1,db)))
    pos=curve(u);vel=curve(u,1);acc=curve(u,2)
    l=np.linalg.norm(np.diff(pos,axis=0),axis=1).sum()
    if not 9<l<=95:print("length",j,idx,l)
    length+=l
    speed=np.linalg.norm(vel[:,:2],axis=1)
    r=(speed**3/np.maximum(1e-10,np.abs(vel[:,0]*acc[:,1]-vel[:,1]*acc[:,0]))).min()
    slope=np.abs(vel[:,2]/speed).max()
    if r<35 or slope>.105: print('adjust',idx,a.round(),round(r,1),round(slope,3))
    grade=max(grade,slope);radius=min(radius,r)
    gap=min(gap,(pos[:,2]-g.z(*pos[:,:2].T)).min())
    if j==0:
        delta=(left[1][idx][0]-a)/2
        mid=a+delta
        bottom=float(g.z(*mid[:2]))
        piers.append([*mid,bottom,math.degrees(math.atan2(delta[1],delta[0]))])
print('track',round(length,1),'min R',round(radius,1),'max grade',round(grade,3),'clearance',round(gap,2),'piers',len(piers),round(sum(p[2]-p[3] for p in piers)))
if radius>=34 and grade<=.108 and gap>=2.5:
 (out/'alignment.json').write_text(json.dumps(dict(tracks=left,piers=piers,length=length,grade=grade,radius=radius,gap=gap),default=lambda v:v.tolist()))
