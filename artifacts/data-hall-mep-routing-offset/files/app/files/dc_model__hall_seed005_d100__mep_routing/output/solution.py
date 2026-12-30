"""IFC4 coordination issue, hall_seed005_d100. Run: python solution.py [target.ifc]

All dimensions in the set-out are mm. World X east, Y north, Z above FFL.
The only inputs are the dimension and symbol transcriptions below. The analytical
axes meet at tee centres; the physical lengths are trimmed to port faces.
"""
import sys
import math
import json
import uuid
from pathlib import Path
from collections import Counter
from itertools import combinations
import numpy as np
import ifcopenshell as ifc
import ifcopenshell.validate

OUT = Path(sys.argv[1]) if len(sys.argv)>1 else Path('output/model.ifc')
OUT.parent.mkdir(exist_ok=True, parents=True)
F = ifc.file(schema='IFC4')
E = F.create_entity
F.header.file_name.name='Hall-005.ifc'
F.header.file_name.time_stamp='2026-12-28T00:00:00'
F.header.file_name.author=('MEP Coordination',)
F.header.file_name.organization=('Data Hall',)
F.header.file_description.description=('ViewDefinition [CoordinationView_V2.0]',)
serial=0

def root(kind,name,**kw):
    global serial
    serial+=1
    key='dc-model:005:100:%d:%s:%s'%(serial,kind,name)
    return E('Ifc'+kind,GlobalId=ifc.guid.compress(uuid.uuid5(uuid.NAMESPACE_URL,key).hex),Name=name,**kw)

def pt(*v):return E('IfcCartesianPoint',Coordinates=tuple(map(float,v)))
def direction(*v):return E('IfcDirection',DirectionRatios=tuple(map(float,v)))
up=direction(0,0,1)
east=direction(1,0,0)
west=direction(-1,0,0)
north=direction(0,1,0)
def ax(p=(0,0,0),axis=up,ref=east):
    return E('IfcAxis2Placement3D',Location=pt(*p),Axis=axis,RefDirection=ref)
origin=ax()

def placement(parent=None,xyz=(0,0,0),south=False):
    # Form rigid transforms in SI. Direct IFC LocalPlacement coordinates, unlike
    # the API matrix argument, must be converted back into project units.
    m=np.eye(4); m[:3,3]=np.asarray(xyz,dtype=float)*.001
    if south:m[0,0]=m[1,1]=-1.
    return E('IfcLocalPlacement',PlacementRelTo=parent,
             RelativePlacement=ax(np.round(m[:3,3]*1000.,6),up,west if south else east))

model=E('IfcGeometricRepresentationContext',ContextType='Model',CoordinateSpaceDimension=3,
        Precision=1.e-5,WorldCoordinateSystem=origin,TrueNorth=direction(0,1))
def sub(n):return E('IfcGeometricRepresentationSubContext',ContextIdentifier=n,
        ContextType='Model',ParentContext=model,TargetView='MODEL_VIEW')
body,axisctx=sub('Body'),sub('Axis')
def unit(what,name,pfx=None):return E('IfcSIUnit',UnitType=what+'UNIT',Name=name,Prefix=pfx)
units=E('IfcUnitAssignment',Units=[unit('LENGTH','METRE','MILLI'),unit('AREA','SQUARE_METRE'),
        unit('VOLUME','CUBIC_METRE'),unit('PLANEANGLE','RADIAN'),unit('POWER','WATT')])
project=root('Project','dc_model hall_seed005_d100',RepresentationContexts=[model],UnitsInContext=units)

def space_child(parent,kind,name,**kw):
    obj=root(kind,name,ObjectPlacement=placement(getattr(parent,'ObjectPlacement',None)),
             CompositionType='ELEMENT',**kw)
    root('RelAggregates',name,RelatingObject=parent,RelatedObjects=[obj]);return obj
site=space_child(project,'Site','Site')
bld=space_child(site,'Building','Data centre')
level=space_child(bld,'BuildingStorey','Data Hall 1',Elevation=0.)
hall=space_child(level,'Space','Hall-005',PredefinedType='INTERNAL',ElevationWithFlooring=0.)

def props(obj,group,**values):
    items=[]
    for k,v in values.items():
        typ={bool:'Boolean',int:'Integer',float:'Real',str:'Label'}[type(v)]
        items.append(E('IfcPropertySingleValue',Name=k,NominalValue=E('Ifc'+typ,v)))
    ps=root('PropertySet','Pset_DCM_'+group,HasProperties=items)
    root('RelDefinesByProperties',group,RelatedObjects=[obj],RelatingPropertyDefinition=ps)

props(hall,'Hall',Width=27000.,Depth=24000.,ClearHeight=3050.,MinHeadroom=2600.,
      FloorTileSize=600.,FloorPanelThickness=35.,PlenumDepth=600.,SprinklerStandoff=460.,
      EntryX=0.,EntryY=12470.,Origin='SW internal corner at FFL',Drawing='A-101 / A-301 / A-602')

# Simple, consistently styled clearance solids. Mark the local +Y face of each
# cabinet in the type data and use a centred 180 degree turn for south-facing bays.
colours={'Column':'657381','AccessFloor':'bdc9cd','Rack':'344456','Distributor':'475971',
         'CRAH':'3f9481','PDU':'e89547','ContainmentRoof':'66b5de','ContainmentDoor':'85cbe7',
         'Sprinkler':'dc3d32','CableTray':'398bbd','Busway':'df9028','CHW':'249c8b',
         'BuswaySupport':'858b97','BuswayTap':'b76310','TrayTap':'235d8c','CHWTermination':'157669'}
styles={}
for name,rgb in colours.items():
    c=E('IfcColourRgb',name,*(int(rgb[i:i+2],16)/255. for i in (0,2,4)))
    shade=E('IfcSurfaceStyleRendering',SurfaceColour=c,Transparency=.60 if name.startswith('Containment') else 0.,ReflectanceMethod='NOTDEFINED')
    styles[name]=E('IfcSurfaceStyle',Name=name,Side='BOTH',Styles=[shade])

def poly(points):return E('IfcPolyline',Points=[pt(*q) for q in points])
prof_origin=E('IfcAxis2Placement2D',Location=pt(0,0))
def rect(w,d):return E('IfcRectangleProfileDef',ProfileType='AREA',Position=prof_origin,XDim=float(w),YDim=float(d))
def circle(r):return E('IfcCircleProfileDef',ProfileType='AREA',Position=prof_origin,Radius=float(r))
def extrusion(profile,h,pos=origin):
    return E('IfcExtrudedAreaSolid',SweptArea=profile,Position=pos,ExtrudedDirection=up,Depth=float(h))
physical=[]; boxes={}; categories=Counter(); heads=[]; pdus=[]; crahs=[];rows={}

def product(kind,pre,role,name,xyz,dims,*,facing='',shape=None,colour=None,axis=None):
    x,y,z=xyz;w,d,h=dims
    assert min(dims)>0
    solid=shape if shape is not None else extrusion(rect(w,d),h)
    E('IfcStyledItem',Item=solid,Styles=[styles[colour or role]])
    reps=[E('IfcShapeRepresentation',ContextOfItems=body,RepresentationIdentifier='Body',
            RepresentationType='SweptSolid',Items=[solid])]
    if axis:
        local=[tuple(q[i]-xyz[i] for i in range(3)) for q in axis]
        reps.append(E('IfcShapeRepresentation',ContextOfItems=axisctx,RepresentationIdentifier='Axis',
                      RepresentationType='Curve3D',Items=[poly(local)]))
    obj=root(kind,name,Tag=name,PredefinedType=pre,ObjectType=role,
        ObjectPlacement=placement(level.ObjectPlacement,xyz,facing=='SOUTH'),
        Representation=E('IfcProductDefinitionShape',Representations=reps))
    boxes[obj]=((x-w/2,y-d/2,z),(x+w/2,y+d/2,z+h))
    physical.append(obj);categories[role]+=1
    return obj

def box(kind,pre,role,name,x,y,z,w,d,h,**kw):
    return product(kind,pre,role,name,(x+w/2,y+d/2,z),(w,d,h),**kw)

# A-101 recess (keyed "no slab"); A-301 detail 2: panel only, no plenum solid.
outline=[(0,0),(27000,0),(27000,15600),(18600,15600),(18600,24000),(0,24000),(0,0)]
section=E('IfcArbitraryClosedProfileDef',ProfileType='AREA',OuterCurve=poly(outline))
floor=product('Slab','FLOOR','AccessFloor','Access Floor',(0,0,-35),(27000,24000,35),shape=extrusion(section,35))
boxes[floor]=((0,0,-35),(27000,24000,0))
props(floor,'AccessFloor',TileSize=600.,PanelThickness=35.,Thickness=35.,PlenumDepth=600.,FinishedFloorLevel=0.)
for i,x in enumerate((7050,14250,21450)):
    for j,y in enumerate((7050,14250,21450)):
        if i==j==2:continue
        grid='ABC'[i]+str(j+1)
        c=product('Column','COLUMN','Column','COL-'+grid,(x,y,0),(600,600,3050))
        props(c,'Column',Grid=grid,Width=600.,Depth=600.,Height=3050.)

def address(x,y):
    s='';n=int(x//600)+1
    while n:
        n,k=divmod(n-1,26);s=chr(65+k)+s
    return s+('%02d'%(y//600+1))

def equip(kind,pre,role,tag,row,face,x,y,w,d,h,**data):
    obj=box(kind,pre,role,tag,x,y,0,w,d,h,facing=face,
            colour='Distributor' if role=='Rack' and w==800 else role)
    props(obj,role,ID=tag,Row=row,RowID=row,Facing=face,Tile=address(x,y),Width=float(w),
          Depth=float(d),Height=float(h),**data)
    return obj

def cooler(tag,row,face,x,y,w,d):
    rim=w==1200
    obj=equip('UnitaryEquipment','AIRHANDLER','CRAH',tag,row,face,x,y,w,d,2000,
              Location='Perimeter' if rim else 'In-row',Capacity_kW=100. if rim else 50.,
              Airflow_m3h=20000. if rim else 9000.,ConnectionDN=100 if rim else 50)
    crahs.append((obj,x+w/2,y+d/2))

# A-601 sequence transcription: c/n = installed standard/distributor, u = CU,
# - = omitted 600 bay, s = spare, | = re-register at east edge of circulation.
setout=[('A',2400,1200,'SOUTH',23400,'cccc u cccc n cccc u | ccccccc s u cccccc'),
        ('B',5400,1070,'NORTH',22800,'cccc u ccc -- cc nn u | cc -- ccc u s ccccc --'),
        ('C',7800,1200,'SOUTH',22200,'cccc u ccc -- cc u cc | n -- cccc s u cccc --'),
        ('D',10800,1070,'NORTH',24000,'ccccc u ccc nn ccc u | cccccccc s u cccccc')]
for r,(row,y,d,face,px,seq) in enumerate(setout):
    x=1800;nr=nu=0
    for bay in seq.replace(' ',''):
        if bay=='|':
            x=12600;continue
        w=800 if bay=='n' else 600
        if bay=='u':
            nu+=1;cooler('CRAH-%s%02d'%(row,nu),row,face,x,y,w,d)
        elif bay in 'cn':
            nr+=1;tag='RACK-%s%02d'%(row,nr);code=bay.upper()+('1' if d==1200 else '2')
            eq=equip('Furniture','USERDEFINED','Rack',tag,row,face,x,y,w,d,2000,
                     RackID=tag,Index=nr,TypeCode=code,RU=42,Power_kW=8.,Load_kg=1363.)
            end=x+w
        x+=w
    assert nr==(26,21,20,27)[r] and nu==3
    rows[row]=(1800,end,y+d/2)
    py=y if face=='SOUTH' else y+d-813
    pdus.append(equip('ElectricDistributionBoard','DISTRIBUTIONBOARD','PDU','PDU-%02d'%(r+1),
                      row,face,px,py,762,813,1959,Rating_kVA=225.,WorkingClearance=900.,DedicatedHeight=1800.))
for i,x in enumerate((600,9000,16800,25200),1):
    cooler('CRAH-%02d'%i,'Perimeter','NORTH',x,0,1200,900)

# A-602 CAC-BC. Clip at the structural faces, not at tile lines. On each
# side of the aisle the 100 return sits on the equipment top at 2000 AFF.
roofs=[]
for i,(l,r) in enumerate(((1800,6750),(7350,11400),(12600,13950),(14550,21000)),1):
    panel=box('Plate','SHEET','ContainmentRoof','CAC-BC-R%02d'%i,l,6370,2000,r-l,1530,55.5)
    roofs.append(panel)
    props(panel,'Containment',Aisle='BC',Type='Cold',Component='Roof',Rows='B/C',
          Width=1530.,Thickness=55.5,Underside=2000.,Overhang=100.)
for i,x in enumerate((1740,11400,12540,21000),1):
    door=box('Door','DOOR','ContainmentDoor','CAC-BC-D%02d'%i,x,6470,0,60,1330,2055.5)
    door.OverallHeight=2055.5;door.OverallWidth=1330.
    props(door,'Containment',Aisle='BC',Type='Cold',Component='Door',Rows='B/C',Thickness=60.,Height=2055.5)

# F-101: use the actual symbols. The last four northern symbols shift east;
# three at the re-entrant corner shift north. Solid circles are a second line.
def sprinkler(x,y,low=False):
    z=1890 if low else 3050-254
    h=(2000 if low else 3050)-z
    obj=product('FireSuppressionTerminal','SPRINKLER','Sprinkler','SP-%03d'%(1+len(heads)),
                (x,y,z),(40,40,h),shape=extrusion(circle(20),h))
    props(obj,'Sprinkler',DeflectorHeight=float(z),DeflectorZ=float(z),
          Location='In-aisle' if low else 'Ceiling',UnderContainment=low,Standoff=460.)
    heads.append((obj,x,y,z))
for j in range(10):
    for i in range(11 if j<6 else 7):
        x=1250+2500*i;y=1250+2500*j
        if j>=6 and i==6:x+=1100
        if j==5 and i in (7,9,10):y+=600
        sprinkler(x,y)
for x in (2300,4275,6250,7850,10900,13275,15050,16866.667,18683.333,20500):
    sprinkler(x,7135,True)
assert len(heads)==104 and len(crahs)==16 and categories['Rack']==94

# Services. All chases use the west entry. The wide tray and jacketed CHW
# pass *below* the floor at different levels. Keep the busbar above the
# equipment in the clear lanes halfway between the F-101 lines.
ENTRY=12470
services={
    'Tray':('CableCarrierSegment','CABLETRAYSEGMENT','CableTray','CT',683.,127.,-170.),
    'Busway':('CableSegment','BUSBARSEGMENT','Busway','BW',128.,147.,2713.5),
    'CHW':('PipeSegment','RIGIDSEGMENT','CHW','CHW',168.3,168.3,-440.)}
parts={s:[] for s in services};runs={s:[] for s in services}

def segment(s,p,q,start=0,end=0):
    # p->q is the untrimmed plan centreline. +1 trims by half width,
    # -1 carries a run through a mitred corner to the far face.
    kind,pre,role,tag,w,h,z=services[s]
    x,y=p;X,Y=q;horizontal=y==Y
    assert (x==X)^horizontal
    length=abs(X-x)+abs(Y-y); dx,dy=(X-x)/length,(Y-y)/length
    a,b=x+dx*start*w/2,y+dy*start*w/2
    c,d=X-dx*end*w/2,Y-dy*end*w/2
    real=abs(c-a)+abs(d-b)
    sx,sy=(real,w) if horizontal else (w,real)
    shape=None
    if s=='CHW':
        # Outside of the ASTM-size jacket is the coordination body. Never
        # count a second, coincident, hard object for the lagging.
        at=(-real/2,0,h/2) if horizontal else (0,-real/2,h/2)
        shape=extrusion(circle(w/2),real,ax(at,east if horizontal else north,up))
    obj=product(kind,pre,role,'%s-%02d'%(tag,len(parts[s])+1),((a+c)/2,(b+d)/2,z-h/2),
                (sx,sy,h),shape=shape,axis=((x,y,z),(X,Y,z)))
    parts[s].append(obj);runs[s].append((x,y,X,Y,length))
    props(obj,'Route',Service=s,System=role,Length=float(length),Width=w,Height=h,
          StartX=float(x),StartY=float(y),StartZ=z,EndX=float(X),EndY=float(Y),EndZ=z,
          Elevation=z,BottomZ=z-h/2,TopZ=z+h/2,Tier='Underfloor' if z<0 else 'Overhead',
          UnderfloorLength=float(length if z<0 else 0),OverheadLength=float(length if z>0 else 0))
    if s=='CHW':
        props(obj,'Pipe',Service='CHW',DN=100,OutsideDiameter=114.3,InsulationThickness=25.4,
              InsulatedDiameter=165.1,JacketDiameter=168.3)
    elif s=='Busway':
        props(obj,'Busway',Width=w,Height=h,MaxSupportSpacing=1500.)
    else:props(obj,'CableTray',Width=w,Height=h,NominalWidth=610.)
    return obj

# A/B and C/D each have a common distribution lane. The vertical leg
# carries through both junctions, branch ends butt to the trunk faces.
for s,sx in [('Tray',1800),('Busway',2500)]:
    segment(s,(0,ENTRY),(sx,ENTRY),0,1)
    segment(s,(sx,ENTRY),(sx,5000),-1,-1)
    for y in [10000,5000]:segment(s,(sx,y),(19200,y),1)

# B is 2435 from the southern water main; D is 1535 from the northern
# one. Four perpendicular terminal legs land at the gallery faces. Use
# the same west leg as the connection to the first perimeter unit.
segment('CHW',(0,ENTRY),(1200,ENTRY),0,1)
segment('CHW',(1200,ENTRY),(1200,900),-1)
segment('CHW',(1200,9800),(19200,9800),1)
segment('CHW',(1200,3500),(25800,3500),1,-1)
for x in [9600,17400,25800]:segment('CHW',(x,3500),(x,900),1)

# Coordination points are interface hardware, not additional runs. Busway
# cleats hang to soffit; use a conservative pitch including both end spans.
maxspan=0.
for i,bw in enumerate(parts['Busway']):
    (x,y,z),(X,Y,Z)=boxes[bw];L=max(X-x,Y-y);n=math.ceil(L/1400.)
    pitch=(L-120)/n;maxspan=max(pitch,maxspan)
    for k in range(n+1):
        a,b=(x+60+k*pitch,(y+Y)/2) if X-x>Y-y else ((x+X)/2,y+60+k*pitch)
        o=product('BuildingElementProxy','USERDEFINED','BuswaySupport','BW-S%02d-%02d'%(i+1,k+1),
                  (a,b,Z),(32,32,3050-Z))
        props(o,'Support',ForSegment=bw.Name,Spacing=pitch,Limit=1500.)
for i,(row,(_,_,yc)) in enumerate(rows.items()):
    y=5000 if i<2 else 10000
    for j,x in enumerate((5400,15600)):
        for s,role in [('Busway','BuswayTap'),('Tray','TrayTap')]:
            _,_,_,tag,w,h,z=services[s]
            at=z-h/2-32 if s=='Busway' else z+h/2
            obj=product('BuildingElementProxy','USERDEFINED',role,'%s-TAP-%s%d'%(tag,row,j+1),
                        (x,y+(w/2-34)*(1 if yc>y else -1),at),(110,60,32))
            props(obj,'Tap',Service=s,Row=row,Side='North' if yc>y else 'South')
for i,x in enumerate([1200,9600,17400,25800],1):
    obj=product('BuildingElementProxy','USERDEFINED','CHWTermination','CHW-TERM-%02d'%i,
                (x,875,-440-84.15),(168.3,50,168.3))
    props(obj,'Termination',Service='CHW',Equipment='CRAH-%02d'%i)

# Geometry checks are independent of the plan row codes. Check every pair,
# including pairs in one network and the accessory hardware. Boxes enclose
# the actual profiles (including the pipe insulation and jacket).
def gap(o,p):
    a,b=boxes[o];c,d=boxes[p]
    return tuple(max(a[i]-d[i],c[i]-b[i]) for i in range(3))
for a,b in combinations(physical,2):
    assert max(gap(a,b))>=-1.e-5,(a.Name,b.Name,gap(a,b))
for b in physical:
    (x,y,z),(X,Y,Z)=boxes[b]
    assert x>=-1.e-5 and y>=-1.e-5 and X<=27000 and Y<=24000 and z>=-600 and Z<=3050
    if b!=floor:assert X<=18600 or Y<=15600
for obj in roofs:
    (x,y,_),(X,Y,_)=boxes[obj]
    assert any(x<xx<X and y<yy<Y and zz==1890 for _,xx,yy,zz in heads)
sep=min(max(gap(a,b)) for a in parts['Tray'] for b in parts['Busway'])
assert sep>=300
for p in pdus:
    for a in parts['CHW']:
        assert min(boxes[a][1][2],3759)<=1959 or max(gap(p,a)[:2])>=0
for obj,x,y,z in heads:
    # No overhead routing inside even a 1 m plan buffer of a deflector.
    for a in parts['Busway']:
        if z < boxes[a][0][2]:continue  # head below the solid CAC roof
        assert max(gap(obj,a)[:2])>=1000
for _,x,y in crahs:
    assert min(math.hypot(max(min(a,c)-x,x-max(a,c),0),max(min(b,d)-y,y-max(b,d),0))
               for a,b,c,d,L in runs['CHW'])<=2500

def covered(s,left,right,y):
    intervals=sorted((max(left,min(a,c)),min(right,max(a,c))) for a,b,c,d,L in runs[s]
                     if b==d and abs(b-y)<=2500)
    filled=0;last=left
    for a,b in intervals:
        filled+=max(0,b-max(last,a));last=max(last,b)
    return filled/(right-left)

report={}
for s,items in parts.items():
    assert runs[s][0][:2]==(0,ENTRY)
    # Connected even with face trims, without relying on axis extensions.
    reached={items[0]}
    for _ in items:
        reached.update([b for b in items if any(max(gap(a,b))<.001 for a in reached)])
    assert reached==set(items)
    cov={r:round(covered(s,*limits),5) for r,limits in rows.items()}
    assert min(cov.values())>=.8
    low=high=0.
    for obj,(*_,L) in zip(items,runs[s]):
        lo,hi=boxes[obj];assert hi[2]<=-55 or lo[2]>=2600
        if hi[2]<=-55:low+=L
        else:high+=L
    system=root('DistributionSystem',s,PredefinedType={'Tray':'COMMUNICATION','Busway':'ELECTRICAL','CHW':'CHILLEDWATER'}[s])
    root('RelAssignsToGroup',s,RelatedObjects=items,RelatingGroup=system)
    props(system,'Service',Service=s,UnderfloorLength=low,OverheadLength=high,Length=low+high,
          MinimumRowCoverage=min(cov.values()),EntryX=0.,EntryY=float(ENTRY))
    report[s]=dict(underfloor_mm=low,overhead_mm=high,coverage=cov)
root('RelContainedInSpatialStructure','Hall equipment and services',RelatedElements=physical,RelatingStructure=level)
print(categories,report,'maximum busway span',round(maxspan,2),'tray-bus clearance',sep,flush=True)

# Measured clearances. Signed Z is positive upwards; for objects under the
# floor report the amount BELOW the top of the PDU, not a fictitious air gap
# above it. A missing sprinkler pair means there is no service under that XY.
def xy_gap(x,y,item):
    a,b=boxes[item]
    return math.hypot(*[max(a[i]-p,p-b[i],0.) for i,p in enumerate([x,y])])
head_report={}
for head,x,y,z in heads:
    clearances={}
    for s,items in parts.items():
        under={a.Name:round(z-boxes[a][1][2],3) for a in items
               if xy_gap(x,y,a)==0 and boxes[a][1][2]<=z}
        if under:assert min(under.values())>=460
        clearances[s]=under
    head_report[head.Name]={'deflector_mm':[x,y,z],'vertical_clearance_mm':clearances}
pdu_report={}
for p in pdus:
    def nearest(a):
        return sum(max(d,0)**2 for d in gap(p,a))
    a=min(parts['CHW'],key=nearest)
    t=boxes[p][1][2]
    pdu_report[p.Name]={'nearest':a.Name,'PDU_top_mm':t,'pipe_crown_minus_PDU_top_mm':round(boxes[a][1][2]-t,3),
                        'pipe_invert_minus_PDU_top_mm':round(boxes[a][0][2]-t,3),'pipe_above_footprint':False}
    # Working envelope is 900 out from the cabinet front.
    (x,y,z),(X,Y,Z)=boxes[p]; yy=y-900 if p in pdus[::2] else Y
    for other,((l,b,u),(r,f,v)) in boxes.items():
        assert min(r,X)<=max(x,l) or min(f,yy+900)<=max(yy,b) or v<=0 or u>=Z
pairs={}
for t in parts['Tray']:
    for b in parts['Busway']:
        sep_xyz=[round(max(0.,d),3) for d in gap(t,b)]
        pairs[t.Name+' / '+b.Name]={'clear_XYZ_mm':sep_xyz,'separating_axis_clearance_mm':max(sep_xyz),
                                   'shortest_distance_mm':round(math.hypot(*sep_xyz),3)}
notes=[
 'A-101 | 27000 x 24000 inside, NE no-slab recess 8400 x 8400 -> L-shaped panel; future expansion zone empty.',
 'A-101 | 600 tile grid from SW; structural centres at 7050 then 7200 both ways -> eight 600 square columns. Kept the 150 offset; scheduled -600 bays consume width without equipment.',
 'A-101 | 1200 cold / 1800 hot minimum -> tile starts at Y=2400,5400,7800,10800; clear gaps 1800 / 1330 / 1800. South fronts A,C and north fronts B,D.',
 'A-101 | 16 m maximum adjacent run -> reset at common X=12600 after stepped cross-aisle. West ends X=1800. No equipment inserted in spare bays.',
 'A-301 | FFL 0, slab top -600, floor panel -35 to 0, 20 minimum below panel to tray -> actual tray gap 71.5. No plenum infill.',
 'A-301 | Ceiling soffit +3050, head drop 254 -> +2796 deflector, in-aisle +1890. Columns span 0 through 3050.',
 'A-301 | Minimum overhead clear height 2600 -> busway underside 2640, plug underside 2608. Underfloor pathways entirely below the panel.',
 'A-601 | A 26, B 21, C 20, D 27; 600 standard C1/C2 (44 each), 800 distributor N1/N2 (2/4); 1200 deep A/C and 1070 B/D; 2000 high, 42U. 8 kW, 1363 kg design basis recorded, not used for clearances.',
 'A-601 | 1U=44.45; used overall scheduled 2000 and not the 42U mounting height. Distributor and CU widths accumulated before subsequent bays.',
 'A-601 | CRAH-01..04 at B01, P01, AC01, AQ01: 1200 x 900 x 2000, 100 kW, 20000 m3/h, DN100. In-row 3 per row, 600 x row depth x 2000; 50 kW, 9000 m3/h, DN50; facing per row.',
 'A-601 | 4 PDUs at AN05, AM10, AL14, AO19: 762 x 813 x 1959, 225 kVA. Aligned on row fronts; 900 clear checked.',
 'A-602 | CAC-BC: four 1530 wide x 55.5 roof sheets at underside 2000; 100 overhang each side, split at columns and circulation. Four 60 x 2055.5 end doors close the 1330 clear aisle.',
 'A-602 | CT-1 683 x 127; BW-1 128 x 147; CHW-1 DN100 OD114.3. Overhead or plenum permitted; coordinated outer sizes govern.',
 'M-101 | West entry, 2 x DN100 supply/return callout: single CHW distribution network per routing brief, not separate hydraulic circuits. NPS 4 OD114.3, minimum 25 insulation -> 25.4 radial; coordinated at 168.3 jacket OD per sheet.',
 'M-101 | Main along each row: paired A/B and C/D lanes. Three in-row consumers per row within 2500 and four gallery connections. 150 kW per row, 400 kW perimeter are design loads, not hydraulic sizing.',
 'M-101 | 914 service clearance in unit detail -> not an enlarged unit footprint. Perimeter unit fronts have 1500 to the first equipment row.',
 'E-101 | Common entry for telecommunications and power. Nominal 610 ladder coordinated at outside 683 x 127; 128 x 147 busway. Separation 300 min along one axis -> at least %.1f vertically.'%sep,
 'E-101 | Busway hangers 1500 maximum -> %.2f maximum pitch and 60 end setbacks.'%maxspan,
 'E-101 | 1800 above PDU dedicated zone from 1959 to 3759 -> CHW in plenum only; 900 working space reserved at front.',
 'F-101 | 94 ceiling pendents and 10 beneath CAC, none under floor. Nominal pitch read from repeated symbols 2500, first offsets 1250. Coverage table 1100 X / 600 Y and 0.7 m2 correspond to local coordinate differences, not the field pitch; applied the 1100 and 600 relocations shown.',
 'F-101 | 4600 spacing, 20.9 m2/head, 2300 from wall maximum -> retained issued head locations, including re-entrant corner and north edge relocations. No grid regularisation.',
 'F-101 | 460 clear below deflector and NFPA 13 obstruction check within 450 -> no overhead run within 1000 in plan of a ceiling deflector. No run wider than 1200; all four CAC panels have heads below.'
]
reconciliation={'units':'mm unless stated','drawing_notes':notes,
    'model_conventions':{'front':'local +Y; rotation about footprint centre',
      'axis_length':'tee centre to tee centre, physical bodies stop at connection faces',
      'entry_xy':[0,ENTRY],'sprinkler_clearances':'Empty service map: no segment under deflector XY.',
      'PDU_clearances':'Negative elevation differences indicate CHW below the PDU top.',
      'IFC_mapping':{role:[obj.is_a(),obj.PredefinedType] for obj in physical for role in [obj.ObjectType]}},
    'service_lengths_and_row_coverage':report,'busway_maximum_support_pitch_mm':round(maxspan,3),
    'head_clearances':head_report,'PDU_clearances':pdu_report,'tray_busway_clearances':pairs}

# Verify the serialised IFC, including the IFC4 EXPRESS where rules.
logger=ifcopenshell.validate.json_logger()
ifcopenshell.validate.validate(ifc.file.from_string(F.to_string()),logger,express_rules=True)
if logger.statements:
    for msg in logger.statements[:6]:print(str(msg)[:1300])
    raise ValueError('%s IFC validation issues'%len(logger.statements))
print('IFC4 validation including EXPRESS: no issues')
OUT.with_name('reconciliation.json').write_text(json.dumps(reconciliation,indent=2)+'\n',encoding='utf-8')
F.write(str(OUT))
