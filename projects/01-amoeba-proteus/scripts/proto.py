import bpy, math, time
from mathutils import Vector

def clean():
    bpy.ops.wm.read_factory_settings(use_empty=True)

def mat_translucent(name, tint=(0.85,0.95,1.0), ior=1.36, rough=0.05, alpha_tint=1.0):
    m = bpy.data.materials.new(name); m.use_nodes = True
    nt = m.node_tree; nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    p = nt.nodes.new("ShaderNodeBsdfPrincipled")
    p.inputs["Base Color"].default_value = (*tint,1)
    p.inputs["Transmission Weight"].default_value = 1.0
    p.inputs["IOR"].default_value = ior
    p.inputs["Roughness"].default_value = rough
    p.inputs["Coat Weight"].default_value = 0.25 if "Coat Weight" in p.inputs else 0
    nt.links.new(p.outputs[0], out.inputs[0])
    return m

def sphere(name, r, loc, mat, scale=(1,1,1)):
    bpy.ops.mesh.primitive_uv_sphere_add(segments=96, ring_count=48, radius=r, location=loc)
    o = bpy.context.object; o.name=name; o.scale=scale
    bpy.ops.object.shade_smooth()
    o.data.materials.append(mat)
    return o

clean()
sc = bpy.context.scene
mem = mat_translucent("Membrane", (0.9,0.97,1.0), 1.33, 0.03)
cyto = mat_translucent("Cytoplasm", (0.55,0.85,0.75), 1.34, 0.35)
nucm = mat_translucent("NucMembrane", (0.95,0.9,1.0), 1.35, 0.02)

# outer irregular cell (membrane)
cell = sphere("Cell", 2.0, (0,0,0), mem)
# ectoplasm shell (slightly smaller, solidish gel)
ecto = sphere("Ectoplasm", 1.96, (0,0,0), cyto)
# nucleus
nuc = sphere("Nucleus", 0.75, (0.6,0.2,0.15), nucm, scale=(1.15,1,0.85))
# chromatin coils inside
import bmesh
for i in range(6):
    bpy.ops.mesh.primitive_torus_add(major_radius=0.45, minor_radius=0.045, location=(0.6,0.2,0.15),
        major_segments=64, minor_segments=12, rotation=(i*0.9, i*1.3, i*0.7))
    bpy.context.object.data.materials.append(mat_translucent("Chromatin",(0.55,0.3,0.85),1.45,0.25))
# nucleolus
nucleolus = sphere("Nucleolus", 0.22, (0.45,0.05,0.2), mat_translucent("Nucleolus",(0.35,0.15,0.5),1.4,0.3))
# mitochondria
mit = mat_translucent("Mito",(0.95,0.45,0.25),1.4,0.2)
for i,(x,y,z) in enumerate([(-1.0,0.6,0.3),(0.2,-1.1,-0.2),(-0.6,-0.7,0.6),(1.1,-0.4,0.5)]):
    sphere(f"Mito{i}", 0.22, (x,y,z), mit, scale=(1.9,1,1))
# contractile vacuole
sphere("CV", 0.3, (-0.9,-0.5,-0.7), mat_translucent("CV",(0.6,0.85,1.0),1.33,0.01))

# camera
cam = bpy.data.cameras.new("Cam"); co = bpy.data.objects.new("Cam", cam)
sc.collection.objects.link(co); co.location=(0,-7.5,1.2); co.rotation_euler=(1.42,0,0)
sc.camera = co
cam.lens = 85
# lights
def light(name, loc, energy, size=6):
    l = bpy.data.lights.new(name,"AREA"); l.energy=energy; l.size=size
    o = bpy.data.objects.new(name,l); sc.collection.objects.link(o); o.location=loc
    d = Vector((0,0,0)) - Vector(loc); o.rotation_euler = d.to_track_quat('-Z','Y').to_euler()
    return o
light("Key",(5,-6,6),3000)
light("Fill",(-6,-4,2),1200)
light("Rim",(0,7,4),2500)
sc.world = bpy.data.worlds.new("W"); sc.world.use_nodes=True
sc.world.node_tree.nodes["Background"].inputs[0].default_value=(0.02,0.03,0.05,1)
sc.world.node_tree.nodes["Background"].inputs[1].default_value=1.0

sc.render.engine='CYCLES'; sc.cycles.device='CPU'; sc.cycles.samples=96
sc.cycles.max_bounces=24; sc.cycles.transmission_bounces=16; sc.cycles.transparent_max_bounces=24
sc.cycles.use_denoising=True
sc.render.resolution_x=720; sc.render.resolution_y=540
sc.render.filepath='/home/user/blender1231/projects/01-amoeba-proteus/renders/proto.png'
t=time.time(); bpy.ops.render.render(write_still=True); print("render %.1fs"%(time.time()-t))
