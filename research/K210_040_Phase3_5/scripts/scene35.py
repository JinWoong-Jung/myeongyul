import bpy,sys
sys.dont_write_bytecode=True
from mathutils import Matrix,Vector
from pathlib import Path
sys.path.insert(0,str(Path(__file__).parent))
from motion35 import *
clips=clips+comparison
bpy.ops.wm.read_factory_settings(use_empty=True)
sc=bpy.context.scene
sc.render.fps=50;sc.frame_start=1;sc.frame_end=6000
sc.render.resolution_x=1050;sc.render.resolution_y=1260;sc.render.resolution_percentage=100
sc.render.engine='BLENDER_WORKBENCH'
sc.display.shading.light='STUDIO';sc.display.shading.color_type='MATERIAL'
sc.display.shading.show_cavity=True;sc.display.shading.cavity_type='BOTH'
sc.display.shading.show_shadows=True
sc.world=bpy.data.worlds.new('Pale sky');sc.world.color=(.54,.66,.74)
sc.view_settings.view_transform='Standard'
mom=dict(np.load(T/'motion.npz'))
parents={};colors={}
def mat(c):
    if c not in colors:
        m=bpy.data.materials.new(c);m.diffuse_color=tuple((q/255)**2.2 for q in bytes.fromhex(c))+(1,);m.roughness=.38
        colors[c]=m
    return colors[c]
def obj(n,data=None,collection=None):
    o=bpy.data.objects.new(n,data);(collection or sc.collection).objects.link(o)
    return o
groups={}
for n,b,c,v,f in mesh():
    if b not in parents:
        coll=bpy.data.collections.new(b);sc.collection.children.link(coll);groups[b]=coll
        p=obj('FK '+b,None,coll);p.empty_display_size=.014;p.rotation_mode='QUATERNION';parents[b]=p
    data=bpy.data.meshes.new(n);data.from_pydata(v.tolist(),[],f.tolist());data.update();data.materials.append(mat(c))
    o=obj(n,data,groups[b]);o.parent=parents[b]
    if 'reservation' in n:o.hide_render=True;o.hide_set(True)
def path(o,values,prop):
    if not o.animation_data:o.animation_data_create()
    if not o.animation_data.action:o.animation_data.action=bpy.data.actions.new(o.name)
    ac=o.animation_data.action
    for i in range(values.shape[1]):
        fc=ac.fcurves.new(data_path=prop,index=i)
        fc.keyframe_points.add(len(values));fc.keyframe_points.foreach_set('co',np.column_stack((np.arange(1,len(values)+1),values[:,i])).astype('f').ravel())
        for v in fc.keyframe_points:v.interpolation='CONSTANT'
        fc.update()
    o.animation_data.action_slot=ac.slots[0]
for b,p in parents.items():
    mm=np.concatenate([mom[k+b] for k in clips])
    path(p,mm[:,:3,3],'location');path(p,np.array([tuple(Matrix(a).to_quaternion()) for a in mm]),'rotation_quaternion')
for i,k in enumerate(clips):sc.timeline_markers.new('0'+str(i+1)+'  '+k,frame=1+i*1000)
track=np.concatenate([mom[k] for k in clips])
for n,x,y,z,h,size in [('FRONT',0,-1.3,.072,.288,.702),('SIDE',1.3,0,.072,.288,.702),('KNEES',0,-1.3,.072,.145,.38),('45 DEG',.95,-.95,.18,.288,.702)]:
    cam=obj(n,bpy.data.cameras.new(n));cam.data.type='ORTHO';cam.data.ortho_scale=size;cam.data.clip_start=.01
    cam.rotation_euler=Vector((-x,-y,-z)).to_track_quat('-Z','Y').to_euler()
    path(cam,np.array([[x,a[1]+y,z+h] for a in track]),'location')
    sc.camera=cam
def box(n,x,y,z,l,w,t,c):
    bpy.ops.mesh.primitive_cube_add(size=1,location=(x,y,z));a=bpy.context.object;a.name=n;a.dimensions=(l,w,t);a.data.materials.append(mat(c))
box('Floor',0,-3,-.006,12,24,.012,'C6DAE7')
for i in range(-4,19):box('500 mm',0,-.5*i,.00005,2,.002,.0001,'88ABBA')
box('center',0,-4,.00015,.001,16,.0001,'299695')
sc.frame_set(191)
for area in bpy.context.screen.areas:
    if area.type=='VIEW_3D':
        s=area.spaces.active;s.region_3d.view_perspective='CAMERA';s.overlay.show_overlays=False;s.shading.color_type='MATERIAL';s.shading.show_cavity=True
bpy.ops.object.select_all(action='DESELECT')
bpy.context.preferences.filepaths.save_version=0
bpy.ops.wm.save_as_mainfile(filepath=str(R/'K210_V1_CAD.blend'),compress=True)
bpy.ops.wm.open_mainfile(filepath=str(R/'K210_V1_CAD.blend'))
for i in range(0,6000,13):
    bpy.context.scene.frame_set(i+1)
    for b in parents:
        a=np.asarray(bpy.data.objects['FK '+b].matrix_world)
        err=np.abs(a-mom[clips[i//1000]+b][i%1000]).max()
        assert err<3e-6,(i,b,err,a)
print('Verified',len(parents),'links every 13th frame of 6000 samples')

