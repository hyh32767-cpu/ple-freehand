"""Data Hall 1. Build from the transcribed A/M/E/F schedules, no external assets.

The drawing coordinate system is right handed, origin at SW inside corner on
finished floor, x east, y north. Dimensions and stationing below are in mm.
Usage: python solution.py [model.ifc]
"""
from pathlib import Path
from uuid import uuid5, NAMESPACE_URL
from collections import defaultdict
import sys
import json
import math
import numpy as np
import ifcopenshell as ifc
import ifcopenshell.validate

OUT = Path(sys.argv[1]) if len(sys.argv)>1 else Path(__file__).resolve().with_name('model.ifc')
W, D, H = 27000, 21000, 3600
TILE = 600
FF_PANEL = 35
ROOF = 2000
THK = 55.5
DEFLECTOR = H-25.4
LOW_HEAD = 1890
# A-601. CU = cooling, SP = empty spare. X = omitted 600 bay;
# | denotes the re-datum at the common east edge of the cross aisle.
# Row, ordinate, facing, east limit, sequence (west to east)
ROWS = [
    ('A',3000,'S',19200,'4C CU 3C N 3C CU | 6C SP CU 5C'),
    ('B',6000,'N',19800,'4C CU 5C 2N CU | 7C SP CU 5C'),
    ('C',8400,'S',19400,'3C CU 6C 2X CU | N 4C CU SP C 2X 3C'),
    ('D',11400,'N',19800,'4C CU 3C 2N 2C CU | 7C SP CU 5C'),
    ('E',13800,'S',19200,'4C CU 5C N C CU | 6C SP CU 5C'),
    ('F',16800,'N',20200,'4C CU 5C 2X CU | 2N 5C SP X CU 4C'),
]
XB = 1800
ENTRY = 9900
RUNS = ((1800,10200),(11400,19800))
AISLES = (('BC',7200),('DE',12600))
OD, INS = 114.3,25.4
OUTSIDE = OD+2*INS
# IFC class, predefined type, object type, section width x height, axis RL,
# service code on A-602, distribution system function
SECTIONS = {
    'tray': ('CableCarrierSegment','CABLETRAYSEGMENT','CableTray',683,127,-300,'CT','COMMUNICATION'),
    'busway': ('CableSegment','BUSBARSEGMENT','Busway',128,147,3000,'BW','ELECTRICAL'),
    'chw': ('PipeSegment','RIGIDSEGMENT','CHW',OUTSIDE,OUTSIDE,2710,'CHW','CHILLEDWATER')
}

f = ifc.file(schema='IFC4')
file_name = f.header.file_name
file_name.name = 'Data Hall 1 - Coordination.ifc'
file_name.time_stamp = '2026-12-28T00:00:00'
file_name.author = ('MEP Coordination',)
file_name.organization = ('Data Hall 1',)
file_name.originating_system = 'DCM / IfcOpenShell'
file_name.preprocessor_version = 'IfcOpenShell 0.8.4'
file_name.authorization = ''
f.header.file_description.description = ('ViewDefinition [ReferenceView_V1.2]',)
make = f.create_entity

def root(t,name,**kw):
    guid=ifc.guid.compress(uuid5(NAMESPACE_URL,'dc_model/hall_seed000_d000/'+t+'/'+name).hex)
    return make('Ifc'+t,GlobalId=guid,Name=name,**kw)

def point(*v): return make('IfcCartesianPoint',tuple(map(float,v)))
def direction(*v): return make('IfcDirection',tuple(map(float,v)))
Z,X,Y = direction(0,0,1),direction(1,0,0),direction(0,1,0)

def frame(x=0,y=0,z=0,axis=Z,ref=X):
    return make('IfcAxis2Placement3D',point(x,y,z),axis,ref)

def place(parent,xyz=(0,0,0),turn=0):
    # Placement matrix is SI; raw IfcCartesianPoint in the STEP file uses project units.
    a=math.radians(turn)
    c,s=round(math.cos(a)),round(math.sin(a))
    M=np.eye(4); M[:2,:2]=((c,-s),(s,c)); M[:3,3]=np.asarray(xyz)/1000.
    local=frame(*np.round(M[:3,3]*1000,7),ref=direction(*M[:3,0]))
    return make('IfcLocalPlacement',parent.ObjectPlacement if parent else None,local)

model=make('IfcGeometricRepresentationContext','Model','Model',3,1.e-5,frame(),direction(0,1))
body=make('IfcGeometricRepresentationSubContext',ContextIdentifier='Body',ContextType='Model',
          ParentContext=model,TargetView='MODEL_VIEW')
axis_ctx=make('IfcGeometricRepresentationSubContext',ContextIdentifier='Axis',ContextType='Model',
          ParentContext=model,TargetView='MODEL_VIEW')
units=make('IfcUnitAssignment',[make('IfcSIUnit',UnitType=k,Name=v,Prefix=p) for k,v,p in (
    ('LENGTHUNIT','METRE','MILLI'),('AREAUNIT','SQUARE_METRE',None),('VOLUMEUNIT','CUBIC_METRE',None),
    ('PLANEANGLEUNIT','RADIAN',None),('MASSUNIT','GRAM','KILO'),('POWERUNIT','WATT','KILO'))])
project=root('Project','Data Hall 1 | Coordination',UnitsInContext=units,RepresentationContexts=[model])
site=root('Site','Site',ObjectPlacement=place(None),CompositionType='ELEMENT')
building=root('Building','Data Centre',ObjectPlacement=place(site),CompositionType='ELEMENT')
storey=root('BuildingStorey','Finished Floor',ObjectPlacement=place(building),CompositionType='ELEMENT',Elevation=0.)
space=root('Space','Data Hall 1',ObjectPlacement=place(storey),PredefinedType='INTERNAL',CompositionType='ELEMENT',ElevationWithFlooring=0.)
for a,b in ((project,site),(site,building),(building,storey),(storey,space)):
    root('RelAggregates',a.Name+' / '+b.Name,RelatingObject=a,RelatedObjects=[b])

properties={}
def pset(obj,label,**fields):
    # Reuse identical nominal values; no duplicated field names within a set.
    items=[]
    for name,value in fields.items():
        t={str:'Label',int:'Integer',float:'Real',bool:'Boolean'}[type(value)]
        key=(name,t,value)
        if key not in properties:
            properties[key]=make('IfcPropertySingleValue',Name=name,NominalValue=make('Ifc'+t,value))
        items.append(properties[key])
    key=obj.GlobalId+label
    p=make('IfcPropertySet',GlobalId=ifc.guid.compress(uuid5(NAMESPACE_URL,key).hex),Name='Pset_DCM_'+label,HasProperties=items)
    root('RelDefinesByProperties',obj.Name+' / '+label,RelatingPropertyDefinition=p,RelatedObjects=[obj])

pset(space,'Hall',Width_mm=W,Depth_mm=D,ClearHeight_mm=H,TileSize_mm=TILE,AccessFloorDepth_mm=900,
     MinHeadroom_mm=2600,EntryX_mm=0,EntryY_mm=ENTRY,FinishedFloor_mm=0)
# Deliberately do not make the occupied volume another physical solid.
outline=make('IfcPolyline',[point(x,y) for x,y in ((0,0),(W,0),(W,D),(0,D),(0,0))])
foot=make('IfcShapeRepresentation',model,'FootPrint','Curve2D',[outline])
space.Representation=make('IfcProductDefinitionShape',Representations=[foot])

palette={
    'Rack':'53677F','Distributor':'33445E','Column':'797D86','AccessFloor':'BFC7D0',
    'CRAH':'30937F','PDU':'E8973F','ContainmentRoof':'70BFDE','ContainmentDoor':'4C9BB5',
    'Sprinkler':'D23041','CableTray':'A779C8','Busway':'EAB536','CHW':'007DB3','BuswayHanger':'959DA4'}
styles={}
for key,h in palette.items():
    rgb=make('IfcColourRgb',key,*[v/255. for v in bytes.fromhex(h)])
    shading=make('IfcSurfaceStyleShading',SurfaceColour=rgb,Transparency=0.48 if key.startswith('Containment') else 0.)
    styles[key]=make('IfcSurfaceStyle',key,'BOTH',[shading])

parts=[]; boxes={}; systems=defaultdict(list); paths=defaultdict(list)
heads=[]; pdus=[]; coolers=[]; roofs=[]; hangers=[]

def product(ifctype,pre,kind,name,at,profile_size,depth,lo,hi,*,rotation=0,
            color=None,extrusion=None,round_section=False,axis=None,**kw):
    w,h=profile_size
    # Profile coordinate systems are genuinely 2D, even on horizontal pipes.
    pos=make('IfcAxis2Placement2D',point(0,0),direction(1,0))
    if round_section:
        profile=make('IfcCircleProfileDef','AREA',None,pos,float(w)/2)
    else:
        profile=make('IfcRectangleProfileDef','AREA',None,pos,float(w),float(h))
    solid=make('IfcExtrudedAreaSolid',profile,extrusion or frame(),Z,float(depth))
    make('IfcStyledItem',solid,[styles[color or kind]],None)
    reps=[make('IfcShapeRepresentation',body,'Body','SweptSolid',[solid])]
    if axis is not None:
        curve=make('IfcPolyline',[point(*v) for v in axis])
        reps.append(make('IfcShapeRepresentation',axis_ctx,'Axis','Curve3D',[curve]))
    shape=make('IfcProductDefinitionShape',Representations=reps)
    obj=root(ifctype,name,ObjectType=kind,PredefinedType=pre,Tag=name,
             ObjectPlacement=place(storey,at,rotation),Representation=shape,**kw)
    assert name not in boxes
    parts.append(obj); boxes[name]=np.array([lo,hi],dtype=float)
    return obj

def block(cls,pre,kind,name,x,y,z,w,d,h,rotation=0,**kw):
    # x,y is the footprint centre, z the bottom. Local front is -Y.
    a,b=(d,w) if rotation%180 else (w,d)
    return product(cls,pre,kind,name,(x,y,z),(w,d),h,
                   (x-a/2,y-b/2,z),(x+a/2,y+b/2,z+h),rotation=rotation,**kw)

floor=block('Slab','FLOOR','AccessFloor','Access Floor',W/2,D/2,-FF_PANEL,W,D,FF_PANEL)
pset(floor,'AccessFloor',TileSize_mm=TILE,PanelThickness_mm=FF_PANEL,PlenumDepth_mm=900,TopElevation_mm=0)
for i,x in enumerate([8400,16800,25200],1):
    for j,y in enumerate([8400,16800],1):
        col=block('Column','COLUMN','Column',f'COL-{i}{chr(64+j)}',x,y,0,600,600,H)
        pset(col,'Column',Width_mm=600,Depth_mm=600,Height_mm=H)

def crah(tag,row,x,y,facing):
    inline=bool(row)
    w,d=(600,1200) if inline else (1200,900)
    obj=block('UnitaryEquipment','AIRHANDLER','CRAH',tag,x,y,0,w,d,2000,180 if facing=='N' else 0)
    pset(obj,'CRAH',Row=row or 'Perimeter',Facing=facing,InRow=inline,Width_mm=w,Depth_mm=d,Height_mm=2000,
         CoolingCapacity_kW=50 if inline else 100,Airflow_m3h=9000 if inline else 20000,
         ConnectionDN=50 if inline else 100)
    coolers.append(obj)

for i,x in enumerate((1200,9600,17400,25800),1):
    crah(f'CRAH-{i:02}',None,x,450,'N')

for i,(row,y,facing,end,bays) in enumerate(ROWS):
    x=XB; nr=nc=0
    turn=180 if facing=='N' else 0
    for term in bays.split():
        if term=='|':
            assert x in (9600,9800,10000)
            x=11400
            continue
        typ=term.lstrip('0123456789'); count=int(term[:-len(typ)] or 1)
        for _ in range(count):
            width=800 if typ=='N' else 600
            if typ in ('C','N'):
                nr+=1
                obj=block('Furniture','USERDEFINED','Rack',f'RACK-{row}{nr:02}',x+width/2,y,0,width,1200,2000,turn,
                          color='Distributor' if typ=='N' else 'Rack')
                pset(obj,'Rack',Row=row,Position=nr,Facing=facing,RackType=typ+'1',RU=42,Width_mm=width,
                     Depth_mm=1200,Height_mm=2000,Power_kW=8.,Weight_kg=1363)
            elif typ=='CU':
                nc+=1; crah(f'CRAH-{row}{nc:02}',row,x+width/2,y,facing)
            else:
                assert typ in ('SP','X')
            x+=width
    assert (x,nr,nc)==(end,[22,23,18,23,22,20][i],3)
    # E-101: 1,800 clear beyond the row, fronts aligned rather than centres.
    py=y+(600-813/2)*(1 if facing=='N' else -1)
    pdu=block('ElectricDistributionBoard','DISTRIBUTIONBOARD','PDU',f'PDU-{i+1:02}',end+1800+381,py,0,762,813,1959,turn)
    pset(pdu,'PDU',Row=row,Facing=facing,Width_mm=762,Depth_mm=813,Height_mm=1959,Rating_kVA=225,
         FrontClearance_mm=900,DedicatedSpace_mm=1800)
    pdus.append(pdu)

for aisle,y in AISLES:
    for k,(x0,x1) in enumerate(RUNS,1):
        tag=f'CAC-{aisle}-{k}'
        panel=block('Covering','CEILING','ContainmentRoof',tag,(x0+x1)/2,y,ROOF,x1-x0,1400,THK)
        pset(panel,'Containment',Aisle=aisle,Component='Roof',Panel=k,Width_mm=1400,Length_mm=x1-x0,
             Thickness_mm=THK,Underside_mm=ROOF)
        roofs.append(panel)
        # Doors close the clear opening, not the 100 mm overlaps on the cabinets.
        for side,x in [('W',x0-30),('E',x1+30)]:
            door=block('Door','DOOR','ContainmentDoor',tag+'-'+side,x,y,0,1200,60,ROOF+THK,90,
                       OverallWidth=1200.,OverallHeight=ROOF+THK,OperationType='DOUBLE_DOOR_SLIDING')
            pset(door,'Containment',Aisle=aisle,Component='Door',Panel=k,Thickness_mm=60,Width_mm=1200,Height_mm=ROOF+THK)

def head(x,y,z,aisle=''):
    # Lower face is the deflector datum. Short pendant up to its host soffit.
    typ='InAisle' if aisle else 'Ceiling'
    obj=block('FireSuppressionTerminal','SPRINKLER','Sprinkler',f'SPR-{len(heads)+1:03}',x,y,z,50,50,
              (ROOF if aisle else H)-z,round_section=True)
    pset(obj,'Sprinkler',Level=typ,Aisle=aisle,DeflectorZ_mm=z,Standoff_mm=460,InAisle=bool(aisle))
    heads.append(obj)

shifts={(16500,16500):(16440,16500),(25500,16500):(25500,16440)}
for y in range(1500,D,3000):
    for x in range(1500,W,3000):
        head(*shifts.get((x,y),(x,y)),DEFLECTOR)
for aisle,y in AISLES:
    for left,right in RUNS:
        for i in range(4):
            head(left+500+i*(right-left-1000)/3,y,LOW_HEAD,aisle)
assert len(heads)==79 and len(coolers)==22

# Each straight length has one exact section, one body, and one centreline.
# The axis goes to the tee station, the solid stops at the mating face.
# This keeps the union connected without double-counting the material at tees.
def segment(service,role,x0,y0,x1,y1,trim0=0.,trim1=0.):
    cls,pre,kind,w,h,z,code,_=SECTIONS[service]
    is_x=(x1>x0 and y0==y1)
    assert is_x or (y1>y0 and x0==x1)
    length=float(x1-x0+y1-y0)
    cut=length-trim0-trim1
    assert cut>0
    if is_x:
        lo=(x0+trim0,y0-w/2,z-h/2); hi=(x1-trim1,y0+w/2,z+h/2)
        sweep=frame(trim0,0,0,axis=X,ref=Y)
    else:
        lo=(x0-w/2,y0+trim0,z-h/2); hi=(x0+w/2,y1-trim1,z+h/2)
        sweep=frame(0,trim0,0,axis=Y,ref=direction(-1,0,0))
    tag=f'{code}-1-{len(paths[service])+1:02}'
    obj=product(cls,pre,kind,tag,(x0,y0,z),(w,h),cut,lo,hi,extrusion=sweep,
                axis=[(0,0,0),(x1-x0,y1-y0,0)],round_section=service=='chw')
    obj.Description=role
    props=dict(Service=service,Section=code+'-1',Role=role,Axis='X' if is_x else 'Y',
               Width_mm=w,Height_mm=h,Length_mm=length,CutLength_mm=cut,Elevation_mm=z,
               StartX_mm=x0,StartY_mm=y0,StartZ_mm=z,EndX_mm=x1,EndY_mm=y1,EndZ_mm=z,
               Tier='Underfloor' if z<0 else 'Overhead')
    if service=='chw':
        props.update(NominalDiameter_mm=100,OuterDiameter_mm=OD,Insulation_mm=INS,
                     InsulatedDiameter_mm=OUTSIDE)
        pset(obj,'Pipe',System='CHW',DN=100,OD_mm=OD,InsulationThickness_mm=INS,OutsideDiameter_mm=OUTSIDE)
    elif service=='busway':
        props.update(MaxSupportSpacing_mm=1500)
    else:
        props.update(NominalWidth_mm=610,MinPowerSeparation_mm=300)
    pset(obj,'Route',**props)
    paths[service].append((obj,length))
    systems[service].append(obj)
    return obj

# Three paired headers serve A/B, C/D, E/F for each electrical service.
# CHW has a separate south run shared by A and all four perimeter units.
# BC and DE are fed above their respective cold aisles. Its final run stays
# south of the three northern column footprints. Entries coincide in plan.
layout={
    'tray':   [(5100,17100,'AB'),(9900,17100,'CD'),(14700,17600,'EF')],
    'busway': [(5100,17100,'AB'),(9900,17100,'CD'),(14700,17600,'EF')],
    'chw':    [(1600,24500,'A + perimeter CRAHs'),(7200,17100,'BC'),
               (12600,17100,'DE'),(15200,17700,'F')]
}
for service,runs in layout.items():
    xc=2100
    half=SECTIONS[service][3]/2
    # The manifold includes the full width at both terminal takeoffs.
    trunk=segment(service,'West manifold',xc,runs[0][0]-half,xc,runs[-1][0]+half)
    feed=segment(service,'West entry',0,ENTRY,xc,ENTRY,trim1=half)
    root('RelConnectsElements',feed.Name+' to '+trunk.Name,RelatingElement=feed,RelatedElement=trunk)
    for station,end,served in runs:
        branch=segment(service,'Header '+served,xc,station,end,station,trim0=half)
        root('RelConnectsElements',trunk.Name+' to '+branch.Name,RelatingElement=trunk,RelatedElement=branch)

# Rigid pendant supports at no more than 1.5 m spacing (including tees).
# Half-pitch end setbacks keep the span across a joint below the same limit.
pitches=[]
for item,_ in paths['busway']:
    lo,hi=boxes[item.Name]; dim=int(np.argmax(hi-lo))
    length=hi[dim]-lo[dim]; qty=math.ceil(length/(1400 if dim==1 else 1450))
    pitches.append(float(length/qty))
    for k in range(qty):
        c=(lo+hi)/2; c[dim]=lo[dim]+(k+.5)*length/qty
        obj=block('BuildingElementProxy','USERDEFINED','BuswayHanger',f'HGR-BW-{len(hangers)+1:02}',
                  float(c[0]),float(c[1]),float(hi[2]),24,24,float(H-hi[2]))
        pset(obj,'Support',Service='busway',Segment=item.Name,Spacing_mm=float(length/qty),MaxSpacing_mm=1500)
        hangers.append(obj)

systems['sprinkler']=heads
for name,items in systems.items():
    if name=='sprinkler':
        function='FIREPROTECTION';label='F-101 Wet pipe'
    else:
        function=SECTIONS[name][-1];label=SECTIONS[name][-2]+'-1'
    system=root('DistributionSystem',label,PredefinedType=function,LongName=name)
    root('RelAssignsToGroup',label+' components',RelatedObjects=items,RelatingGroup=system)
    root('RelServicesBuildings',label+' serves hall',RelatingSystem=system,RelatedBuildings=[building])
root('RelContainedInSpatialStructure','Hall fit-out and services',RelatedElements=parts,RelatingStructure=storey)
root('RelReferencedInSpatialStructure','Equipment in hall',RelatedElements=parts,RelatingStructure=space)

# Coordination audit uses closed extents including insulation; positive-volume
# intersections are forbidden even at same-service branch connections.
def aabb(item):return boxes[item.Name]
def gap(a,b):return np.maximum(a[0]-b[1],b[0]-a[1])
def distance_xy(a,b):return float(np.linalg.norm(np.maximum(0,gap(a,b)[:2])))

def verify():
    all_boxes=np.stack(list(boxes.values()))
    for i,item in enumerate(parts):
        b=all_boxes[i]
        assert np.all(b[0]>=(-1.e-6,-1.e-6,-900)) and np.all(b[1]<=(W,D,H))
        others=all_boxes[:i]
        overlap=np.minimum(b[1],others[:,1])-np.maximum(b[0],others[:,0])
        bad=np.flatnonzero(np.all(overlap>.001,axis=1))
        assert not bad.size,(item.Name,parts[bad[0]].Name)
    assert len(f.by_type('IfcFurniture'))==128
    results={}
    for service,segments in paths.items():
        network=[aabb(obj) for obj,_ in segments]
        connected={i for i,b in enumerate(network) if b[0,0]==0 and b[0,1]<=ENTRY<=b[1,1]}
        assert connected
        for _ in network:
            connected|={i for i,b in enumerate(network) if any(max(gap(b,network[j]))<.001 for j in connected)}
        assert len(connected)==len(network)
        for b in network:
            assert (b[0,2]>=2600 and b[1,2]<=DEFLECTOR-460) or (-900<=b[0,2] and b[1,2]<=-FF_PANEL-20)
        coverage={}
        for row,y,_,right,_ in ROWS:
            # Union of X-projections; ignore the manifold width and all short taps.
            intervals=sorted((max(XB,b[0,0]),min(right,b[1,0])) for b in network
                if abs(b[:,1].mean()-y)<=2500 and b[1,0]-b[0,0]>b[1,1]-b[0,1])
            cursor=XB; total=0.
            for a,b in intervals:
                total+=max(0,b-max(a,cursor));cursor=max(cursor,b)
            coverage[row]=round(float(total/(right-XB)),5)
            assert coverage[row]>=.8,(service,row)
        results[service]={'axis_length_mm':round(sum(length for _,length in segments),2),
                          'axis_elevation_mm':SECTIONS[service][5],'row_fraction':coverage}
    sep=min(float(max(gap(aabb(a),aabb(b)))) for a in systems['tray'] for b in systems['busway'])
    assert sep>=300
    results['tray_busway_separation_mm']=sep
    # Also check a stricter 3D reach: unit centre to the CHW axis, not faces.
    reaches=[]
    for unit in coolers:
        center=aabb(unit).mean(0)
        def axis_distance(pipe):
            lo,hi=aabb(pipe)
            line=(hi+lo)/2
            dim=int(np.argmax(hi-lo))
            line[dim]=np.clip(center[dim],lo[dim],hi[dim])
            return float(np.linalg.norm(center-line))
        nearest=min(systems['chw'],key=axis_distance)
        reach=axis_distance(nearest)
        assert reach<2500,(unit.Name,reach)
        reaches.append(reach)
        pset(unit,'Connection',CHWSegment=nearest.Name,AxisToUnitCentre_mm=round(reach,2))
    results['max_CRAH_centre_to_CHW_axis_mm']=round(max(reaches),2)
    results['overhead_min_bottom_mm']=float(min(aabb(p)[0,2] for k in paths for p in systems[k] if aabb(p)[0,2]>=0))
    results['ceiling_deflector_min_tier_gap_mm']=round(DEFLECTOR-float(max(aabb(p)[1,2] for k in paths for p in systems[k])),2)
    results['max_hanger_pitch_mm']=round(max(pitches),2)
    assert max(pitches)<=1500
    for pdu in pdus:
        b=aabb(pdu);top=b[1,2]
        dedicated=b.copy();dedicated[0,2]=top;dedicated[1,2]+=1800
        assert all(max(gap(dedicated,aabb(p)))>=0 for p in systems['chw'])
        near=min(systems['chw'],key=lambda p:distance_xy(aabb(p),b))
        pset(pdu,'Clearance',NearestCHW=near.Name,HorizontalGap_mm=round(distance_xy(aabb(near),b),3),
             PipeBottomAbovePDU_mm=round(float(aabb(near)[0,2]-top),3))
    for panel in roofs:
        assert sum(distance_xy(aabb(panel),aabb(s))==0 and aabb(s)[0,2]==LOW_HEAD for s in heads)==4
    for s in heads:
        z=aabb(s)[0,2];clear={'Deflector_mm':float(z)}
        for key in paths:
            near=min(systems[key],key=lambda p:distance_xy(aabb(s),aabb(p)))
            horiz=distance_xy(aabb(s),aabb(near))
            dz=float(z-aabb(near)[1,2])
            # A signed tier difference is reported even where there is no
            # obstruction under the head. Negative = service above head.
            clear[key+'_nearest']=near.Name
            clear[key+'_plan_gap_mm']=round(horiz,2)
            clear[key+'_deflector_minus_top_mm']=round(dz,2)
            if horiz==0 and dz>=0:
                assert dz>=460
                clear[key+'_vertical_mm']=round(dz,2)
        pset(s,'Clearance',**clear)
    return results

checks=verify()
log={
 'basis':'Data Hall 1; millimetres, finished floor 0, SW corner (0,0); N = +Y, E = +X.',
 'sheets':{
 'A-101':'27000 x 21000; tile 600. Rack datum X=1800, cross aisle ends X=11400. Row CL 3000/6000/8400/11400/13800/16800. 600 square columns, 8400 grid. No future cabinets.',
 'A-301':'Soffit +3600; ceiling deflector 25.4 below, aisle deflector +1890. Underfloor routes clear panel underside by >=20.',
 'A-601':'119 C1 (600) + 9 N1 (800), 1200 deep, 42RU, 2000 high. CU in-row 600x1200; gallery 1200x900. PDU 762x813x1959, front flush. SP and omitted bays retain pitch.',
 'A-602':'Floor panel -35 to 0; slab datum -900. Roof +2000, 55.5 thick, 1400 wide over 1200 aisle. Four 60x2055.5 doors per aisle. Headroom 2600.',
 'E-101':'West station 9900. CT 683x127 outside in access plenum; BW 128x147 overhead, hangers <=1500. Separation >=300 on Z. PDU front clear 900 and dedicated height 1800.',
 'M-101':'West station 9900. Single coordinated CHW network represents the route for supply/return, not a hydraulic circuit. DN100, OD 114.3 plus 25.4 radial insulation; 165.1 clash envelope. Southern branch serves the entire gallery.',
 'F-101':'9 x 7 ceiling heads on 3000 grid with two column corner offsets. 16 additional heads below the four roof panels. Overhead service tops below the entire 460 standoff.'},
 'interpretations':['Local equipment front is -Y. 0 degrees faces south, 180 north.',
    '50 mm pendant coordination diameter; shifted ceiling marks set 60 mm clear of column line. Doors butt the ends of the panels.',
    'The rack class was specified. Remaining IFC mappings and property names use IFC4 semantics and the schedule headings; no full type/property table was supplied.'],
 'ifc_mapping':{o.ObjectType:[o.is_a(),o.PredefinedType] for o in parts},
 'checks':checks}

def main():
    OUT.parent.mkdir(exist_ok=True,parents=True)
    logger=ifcopenshell.validate.json_logger()
    ifcopenshell.validate.validate(f,logger,express_rules=True)
    if logger.statements:
        for statement in logger.statements[:5]:print(statement,file=sys.stderr)
        raise RuntimeError('IFC4 validation: %d findings'%len(logger.statements))
    print('IFC4 EXPRESS: clean;',len(parts),'physical products.',checks)
    OUT.with_name('reconciliation.json').write_text(json.dumps(log,indent=2)+'\n',encoding='utf-8')
    f.write(str(OUT))

if __name__=='__main__':
    main()
