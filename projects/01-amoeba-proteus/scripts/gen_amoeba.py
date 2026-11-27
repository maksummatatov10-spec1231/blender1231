"""
Amoeba proteus — procedural 3D cell model for Blender 5.3.

Everything (geometry, materials, lighting, camera) is generated from code, so
the scene can be rebuilt from scratch at any resolution.

Run:
    bl53 projects/01-amoeba-proteus/scripts/gen_amoeba.py -- --preview
    bl53 projects/01-amoeba-proteus/scripts/gen_amoeba.py -- --final
"""
import bpy
import bmesh
import math
import os
import sys
import random
from mathutils import Vector, noise

# --------------------------------------------------------------------------
# paths / cli
# --------------------------------------------------------------------------
HERE = os.path.dirname(os.path.realpath(__file__))
PROJ = os.path.dirname(HERE)
ADDON = os.path.join(PROJ, "addon")

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
PREVIEW = "--preview" in argv
RES = tuple(int(x) for x in argv[argv.index("--res") + 1].split("x")) if "--res" in argv else None
SAMPLES = int(argv[argv.index("--samples") + 1]) if "--samples" in argv else None
THREADS = int(argv[argv.index("--threads") + 1]) if "--threads" in argv else 4
SUFFIX = argv[argv.index("--suffix") + 1] if "--suffix" in argv else ("_preview" if PREVIEW else "")
OUT_RENDER = os.path.join(PROJ, "renders", f"amoeba{SUFFIX}.png")
OUT_BLEND = os.path.join(PROJ, f"amoeba_proteus{SUFFIX}.blend")

random.seed(20261)

# --------------------------------------------------------------------------
# import the Cell Shaders add-on
# --------------------------------------------------------------------------
sys.path.insert(0, ADDON)
import cell_shaders as cs  # noqa: E402

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.name = "AmoebaProteus"

# collection tree
CELL = bpy.data.collections.new("CELL")
ORG = bpy.data.collections.new("ORGANELLES")
NUC = bpy.data.collections.new("NUCLEUS")
ENV = bpy.data.collections.new("ENVIRONMENT")
for c in (CELL, ORG, NUC, ENV):
    scene.collection.children.link(c)


def link(obj, coll):
    for c in obj.users_collection:
        c.objects.unlink(obj)
    coll.objects.link(obj)
    return obj


# --------------------------------------------------------------------------
# materials (from the add-on)
# --------------------------------------------------------------------------
mat_membrane = cs.material_cell_wall("Membrane", tint=(0.74, 0.90, 1.0, 1),
                                     ior=1.36, roughness=0.04, rim=45.0)
mat_ecto = cs.material_cell_gel("Ectoplasm", tint=(0.28, 0.74, 0.82),
                                density=0.26, noise_scale=4.0, emission=0.10)
mat_endo = cs.material_cell_gel("Endoplasm", tint=(0.20, 0.62, 0.50),
                                density=0.30, noise_scale=2.2, emission=0.12)
mat_nucenv = cs.material_nuclear_envelope("NuclearEnvelope")
mat_nucleoplasm = cs.material_cell_gel("Nucleoplasm", tint=(0.46, 0.34, 0.72),
                                       density=0.12, noise_scale=5.0, emission=0.02)
mat_chromatin = cs.material_chromatin("Chromatin", tint=(0.62, 0.34, 0.95), strength=0.55)
mat_chromatin2 = cs.material_chromatin("ChromatinDark", tint=(0.45, 0.22, 0.75), strength=0.25)
mat_nucleolus = cs.material_nucleolus("Nucleolus")
mat_mito = cs.material_mitochondrion("Mitochondrion")
mat_mito_mem = cs.material_cell_wall("MitochondrionMembrane", tint=(1.0, 0.72, 0.5, 1),
                                     ior=1.4, roughness=0.12, rim=1.2)
mat_cv = cs.material_water_vacuole("ContractileVacuole", tint=(0.62, 0.88, 1.0), rim=3.0)
mat_fv = cs.material_cell_gel("FoodVacuole", tint=(1.0, 0.66, 0.25), density=0.14,
                              noise_scale=6.0, emission=0.45)
mat_bacteria = cs.material_bacteria("Bacteria")
mat_crystal = cs.material_crystal("Crystal")
mat_lipid = cs.material_lipid("LipidDroplet")
mat_granule = cs.material_chromatin("Granule", tint=(0.16, 0.45, 0.40), strength=0.0)
mat_np_rim = cs.material_cell_wall("NuclearPoreRing", tint=(0.9, 0.85, 1.0, 1),
                                   ior=1.4, roughness=0.2, rim=1.5)

# --------------------------------------------------------------------------
# geometry helpers
# --------------------------------------------------------------------------


def blob(name, radius=1.0, lobes=(), squash=(1.0, 1.0, 0.85), subdiv=5,
         noise_amp=0.06, noise_freq=2.2, seed=0, mat=None, loc=(0, 0, 0),
         rot=(0, 0, 0), coll=None):
    """Deform a subdivided icosphere into an organic blob.

    lobes: list of (direction Vector, amplitude, angular_width) — each lobe
    pushes surface points near that direction outwards (pseudopodia).
    """
    bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=subdiv, radius=1.0)
    obj = bpy.context.object
    obj.name = name
    me = obj.data
    for v in me.vertices:
        d = v.co.normalized()
        r = radius
        for c, amp, w in lobes:
            r += amp * math.exp(-(d.angle(c) / w) ** 2)
        n = noise.noise(d * noise_freq + Vector((seed * 3.1, seed * 1.7, seed * 2.3)))
        r += noise_amp * n * radius
        v.co = Vector((d.x * r * squash[0], d.y * r * squash[1], d.z * r * squash[2]))
    if mat:
        obj.data.materials.append(mat)
    obj.location = loc
    obj.rotation_euler = rot
    bpy.ops.object.shade_smooth()
    if coll:
        link(obj, coll)
    return obj


def uvsphere(name, radius=1.0, loc=(0, 0, 0), scale=(1, 1, 1), rot=(0, 0, 0),
             mat=None, coll=None, seg=64, ring=32):
    bpy.ops.mesh.primitive_uv_sphere_add(segments=seg, ring_count=ring,
                                         radius=radius, location=loc)
    obj = bpy.context.object
    obj.name = name
    obj.scale = scale
    obj.rotation_euler = rot
    if mat:
        obj.data.materials.append(mat)
    bpy.ops.object.shade_smooth()
    if coll:
        link(obj, coll)
    return obj


def tube(name, points, radius=0.01, mat=None, res=6, coll=None):
    """Poly-curve tube through points."""
    cu = bpy.data.curves.new(name, "CURVE")
    cu.dimensions = "3D"
    cu.bevel_depth = radius
    cu.bevel_resolution = 2
    cu.resolution_u = res
    sp = cu.splines.new("POLY")
    sp.points.add(len(points) - 1)
    for p, co in zip(sp.points, points):
        p.co = (*co, 1.0)
    obj = bpy.data.objects.new(name, cu)
    if mat:
        obj.data.materials.append(mat)
    (coll or scene.collection).objects.link(obj)
    return obj


# --------------------------------------------------------------------------
# the cell body — pseudopodia directions decide the silhouette
# --------------------------------------------------------------------------
R = 1.0
LOBES = [
    (Vector((-0.85, -0.45, 0.15)).normalized(), 0.62, 0.34),   # big front pseudopod
    (Vector((-0.35, -0.95, -0.10)).normalized(), 0.40, 0.26),  # second lobe
    (Vector((0.90, -0.30, -0.15)).normalized(), 0.34, 0.30),   # trailing
    (Vector((0.15, 0.95, 0.20)).normalized(), 0.22, 0.36),     # small back lobe
    (Vector((-0.20, 0.10, 1.00)).normalized(), 0.14, 0.45),    # dorsal bulge
]

cell = blob("CellMembrane", R, LOBES, squash=(1.05, 0.95, 0.80), subdiv=5,
            noise_amp=0.055, seed=1, mat=mat_membrane, coll=CELL)

# ectoplasm (hyaline outer layer) and endoplasm (granular interior)
ecto = blob("Ectoplasm", R * 0.975, [(c, a * 0.99, w) for c, a, w in LOBES],
            squash=(1.05, 0.95, 0.80), subdiv=4, noise_amp=0.05, seed=1,
            mat=mat_ecto, coll=CELL)
endo = blob("Endoplasm", R * 0.90, [(c, a * 0.98, w) for c, a, w in LOBES],
            squash=(1.05, 0.95, 0.80), subdiv=4, noise_amp=0.045, seed=1,
            mat=mat_endo, coll=CELL)

# --------------------------------------------------------------------------
# granules — geometry-nodes point distribution inside the endoplasm volume
# --------------------------------------------------------------------------


def make_granules(target, count_hint=1.0):
    ng = bpy.data.node_groups.new("GranulesGN", "GeometryNodeTree")
    ng.interface.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
    ng.interface.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    gi = ng.nodes.new("NodeGroupInput")
    go = ng.nodes.new("NodeGroupOutput")

    m2v = ng.nodes.new("GeometryNodeMeshToVolume")
    m2v.inputs["Voxel Size"].default_value = 0.03
    m2v.inputs["Density"].default_value = 1.0
    ng.links.new(gi.outputs[0], m2v.inputs["Mesh"])

    dist = ng.nodes.new("GeometryNodeDistributePointsInVolume")
    dist.inputs["Density"].default_value = 420.0 * count_hint
    dist.inputs["Seed"].default_value = 7
    ng.links.new(m2v.outputs["Volume"], dist.inputs["Volume"])

    ico = ng.nodes.new("GeometryNodeMeshIcoSphere")
    ico.inputs["Radius"].default_value = 0.005
    ico.inputs["Subdivisions"].default_value = 1
    smooth = ng.nodes.new("GeometryNodeSetShadeSmooth")
    ng.links.new(ico.outputs["Mesh"], smooth.inputs["Geometry"])

    setm = ng.nodes.new("GeometryNodeSetMaterial")
    setm.inputs["Material"].default_value = mat_granule
    ng.links.new(smooth.outputs["Geometry"], setm.inputs["Geometry"])

    rnd = ng.nodes.new("FunctionNodeRandomValue")
    rnd.data_type = "FLOAT"
    rnd.inputs["Min"].default_value = 0.5
    rnd.inputs["Max"].default_value = 1.5
    rnd.inputs["Seed"].default_value = 3

    inst = ng.nodes.new("GeometryNodeInstanceOnPoints")
    ng.links.new(dist.outputs["Points"], inst.inputs["Points"])
    ng.links.new(setm.outputs["Geometry"], inst.inputs["Instance"])
    ng.links.new(rnd.outputs["Value"], inst.inputs["Scale"])
    ng.links.new(inst.outputs["Instances"], go.inputs[0])

    mod = target.modifiers.new("Granules", "NODES")
    mod.node_group = ng
    return mod


make_granules(endo, 1.0)


# --------------------------------------------------------------------------
# cytoskeleton — actin filaments under the membrane (drives pseudopodia)
# --------------------------------------------------------------------------
mat_actin = cs.material_chromatin("ActinFilament", tint=(0.045, 0.20, 0.24), strength=0.0)
_rng = random.Random(555)
for i in range(38):
    # start on the cortex, run inwards
    while True:
        d = Vector((_rng.uniform(-1, 1), _rng.uniform(-1, 1), _rng.uniform(-1, 1)))
        if 0.3 < d.length <= 1.0:
            break
    d.normalize()
    start = Vector((d.x * 0.97, d.y * 0.88, d.z * 0.74))
    end = start * _rng.uniform(0.45, 0.80)
    pts = []
    for t in (0.0, 0.33, 0.66, 1.0):
        base = start.lerp(end, t)
        wob = Vector((_rng.uniform(-.05, .05), _rng.uniform(-.05, .05),
                      _rng.uniform(-.05, .05)))
        pts.append(base + wob)
    tube(f"Actin_{i:02d}", pts, radius=0.0006, mat=mat_actin, res=2, coll=CELL)

# --------------------------------------------------------------------------
# nucleus
# --------------------------------------------------------------------------
NUC_LOC = Vector((0.10, -0.05, 0.10))
NUC_SCALE = (0.46, 0.38, 0.30)

envelope = uvsphere("NuclearEnvelope", 1.0, loc=NUC_LOC, scale=NUC_SCALE,
                    mat=mat_nucenv, coll=NUC, seg=96, ring=48)
nucleoplasm = uvsphere("Nucleoplasm", 0.965, loc=NUC_LOC, scale=NUC_SCALE,
                       mat=mat_nucleoplasm, coll=NUC, seg=96, ring=48)


def make_chromatin():
    """Tangled chromatin fibres inside the nuclear envelope.

    Built directly as bevelled curves (instead of GN point instances) so the
    strands are guaranteed to render, and so each fibre can be shaped as a
    supercoiled loop the way chromatin actually packs inside the nucleus.
    """
    rng = random.Random(77)
    rx, ry, rz = (NUC_SCALE[0] * 0.80, NUC_SCALE[1] * 0.80, NUC_SCALE[2] * 0.78)
    fibres = 9
    territories = [Vector((-0.35, 0.15, -0.10)), Vector((0.30, -0.25, 0.15)),
                   Vector((0.10, 0.30, -0.25))]
    for f in range(fibres):
        terr = territories[f % len(territories)] * rng.uniform(0.5, 0.9)
        a, b, c = (rng.uniform(0.7, 1.9) for _ in range(3))
        p1, p2, p3 = (rng.uniform(0, math.tau) for _ in range(3))
        coil = rng.uniform(5.0, 9.0)
        coil_amp = rng.uniform(0.08, 0.16)
        turns = rng.uniform(1.4, 2.6)
        pts = []
        steps = 130
        for i in range(steps):
            t = i / steps * math.tau * turns
            x = math.sin(a * t + p1) * 0.95 + math.sin(coil * t) * coil_amp
            y = math.sin(b * t + p2) * 0.95 + math.cos(coil * t * 1.13) * coil_amp
            z = math.sin(c * t + p3) * 0.95 + math.sin(coil * t * 0.87) * coil_amp
            # keep the fibre inside the ellipsoid
            v = Vector((x, y, z)) * 0.55 + terr
            if v.length > 0.82:
                v = v.normalized() * 0.82
            pts.append((v.x * rx + NUC_LOC.x, v.y * ry + NUC_LOC.y, v.z * rz + NUC_LOC.z))
        rad = rng.uniform(0.0018, 0.0026)
        tube(f"ChromatinFibre_{f:02d}", pts, radius=rad, mat=mat_chromatin, res=1)


make_chromatin()

# nucleolus + a second smaller body (nucleolar satellites)
nucleolus = blob("Nucleolus", 0.105, [], squash=(1.0, 1.0, 0.9), subdiv=4,
                 noise_amp=0.16, noise_freq=7.0, seed=4, mat=mat_nucleolus,
                 loc=NUC_LOC + Vector((-0.04, 0.02, 0.03)), coll=NUC)
blob("NucleolusSatellite", 0.045, [], squash=(1.0, 1.0, 1.0), subdiv=3,
     noise_amp=0.2, noise_freq=9.0, seed=9, mat=mat_nucleolus,
     loc=NUC_LOC + Vector((0.07, -0.05, -0.04)), coll=NUC)

# nuclear pore rings — small torus rings scattered on the envelope
pores = []
for i in range(40):
    # random direction, biased away from poles
    while True:
        d = Vector((random.uniform(-1, 1), random.uniform(-1, 1),
                    random.uniform(-1, 1)))
        if 0.2 < d.length <= 1.0:
            break
    d.normalize()
    pos = NUC_LOC + Vector((d.x * NUC_SCALE[0], d.y * NUC_SCALE[1],
                            d.z * NUC_SCALE[2])) * 0.995
    bpy.ops.mesh.primitive_torus_add(major_radius=0.0085, minor_radius=0.0012,
                                     major_segments=12, minor_segments=5,
                                     location=pos)
    o = bpy.context.object
    o.name = f"Pore_{i:02d}"
    o.rotation_euler = d.to_track_quat("Z", "Y").to_euler()
    o.data.materials.append(mat_np_rim)
    link(o, NUC)

# --------------------------------------------------------------------------
# contractile vacuole — sphere with radial collecting canals
# --------------------------------------------------------------------------
CV_LOC = Vector((-0.52, -0.30, 0.26))
cv = uvsphere("ContractileVacuole", 0.15, loc=CV_LOC, scale=(1.0, 1.0, 0.92),
              mat=mat_cv, coll=ORG, seg=64, ring=32)
cv_inner = uvsphere("ContractileVacuoleFluid", 0.142, loc=CV_LOC,
                    mat=cs.material_water_vacuole("CVFluid", tint=(0.45, 0.75, 1.0), rim=0.0),
                    coll=ORG, seg=48, ring=24)
for i in range(9):
    a = i / 9 * math.tau + 0.3
    t = random.uniform(-0.5, 0.5)
    d = Vector((math.cos(a), math.sin(a), t)).normalized()
    start = CV_LOC + d * 0.155
    end = CV_LOC + d * random.uniform(0.20, 0.26)
    tube(f"CV_canal_{i}", [start, end], radius=0.0075, mat=mat_cv, coll=ORG)

# --------------------------------------------------------------------------
# food vacuoles with engulfed bacteria
# --------------------------------------------------------------------------
FOODS = [((-0.34, -0.62, 0.10), 0.15), ((0.52, -0.24, -0.10), 0.115),
         ((-0.70, -0.18, -0.10), 0.09)]
for i, (loc, rad) in enumerate(FOODS):
    fv = blob(f"FoodVacuole_{i}", rad, [], subdiv=4, noise_amp=0.09,
              noise_freq=5.0, seed=20 + i, mat=mat_fv, loc=loc, coll=ORG)
    for j in range(3):
        d = Vector((random.uniform(-1, 1), random.uniform(-1, 1),
                    random.uniform(-1, 1))).normalized()
        uvsphere(f"FoodVacuole_{i}_bacterium_{j}", 0.030,
                 loc=Vector(loc) + d * rad * 0.55,
                 scale=(1.0, 0.42, 0.42), rot=(0, 0, random.uniform(0, 6.28)),
                 mat=mat_bacteria, coll=ORG, seg=24, ring=12)

# free-floating bacteria outside (prey, adds context and depth)
for i in range(9):
    d = Vector((random.uniform(-1, 1.2), random.uniform(-1.2, 1.2),
                random.uniform(-1, 1))).normalized()
    dist = random.uniform(2.0, 3.4)
    uvsphere(f"BacteriumFree_{i}", 0.028, loc=d * dist,
             scale=(1.0, 0.45, 0.45), rot=(0, 0, random.uniform(0, 6.28)),
             mat=mat_bacteria, coll=ENV, seg=24, ring=12)

# --------------------------------------------------------------------------
# mitochondria — outer membrane + inner cristae body
# --------------------------------------------------------------------------


def mitochondrion(name, loc, length=0.30, rad=0.085, rot=(0, 0, 0)):
    outer = blob(name + "_membrane", 1.0, [], squash=(1.0, 1.0, 1.0), subdiv=4,
                 noise_amp=0.08, noise_freq=6.0, seed=30,
                 mat=mat_mito_mem, loc=loc, rot=rot, coll=ORG)
    outer.scale = (length, rad, rad)
    inner = blob(name + "_cristae", 1.0, [], squash=(1.0, 1.0, 1.0), subdiv=4,
                 noise_amp=0.30, noise_freq=13.0, seed=31,
                 mat=mat_mito, loc=loc, rot=rot, coll=ORG)
    inner.scale = (length * 0.72, rad * 0.55, rad * 0.55)
    return outer, inner


MITOS = []
_rng = random.Random(4242)
for i in range(11):
    while True:
        p = Vector((_rng.uniform(-1, 1), _rng.uniform(-1, 1), _rng.uniform(-1, 1)))
        if 0.25 < p.length < 0.78:
            break
    p = Vector((p.x * 1.02, p.y * 0.92, p.z * 0.78))
    if (p - NUC_LOC).length < 0.55:      # keep them out of the nucleus
        continue
    MITOS.append((tuple(p), _rng.uniform(0.10, 0.16), _rng.uniform(0.042, 0.060),
                  (_rng.uniform(0, 3), _rng.uniform(0, 3), _rng.uniform(0, 3))))
for i, (loc, ln, rd, rot) in enumerate(MITOS):
    mitochondrion(f"Mitochondrion_{i}", loc, ln, rd, rot)

# --------------------------------------------------------------------------
# crystals (bipyramids), lipid droplets, small vesicles
# --------------------------------------------------------------------------
for i in range(10):
    d = Vector((random.uniform(-1, 1), random.uniform(-1, 1),
                random.uniform(-1, 1))).normalized()
    loc = d * random.uniform(0.35, 0.80)
    bpy.ops.mesh.primitive_cone_add(vertices=6, radius1=0.016, radius2=0.016,
                                    depth=0.004, location=loc)
    o = bpy.context.object
    o.name = f"Crystal_{i}"
    o.rotation_euler = (random.uniform(0, 3), random.uniform(0, 3),
                        random.uniform(0, 3))
    o.data.materials.append(mat_crystal)
    link(o, ORG)

for i in range(7):
    d = Vector((random.uniform(-1, 1), random.uniform(-1, 1),
                random.uniform(-1, 1))).normalized()
    uvsphere(f"LipidDroplet_{i}", random.uniform(0.03, 0.06),
             loc=d * random.uniform(0.4, 0.85), mat=mat_lipid, coll=ORG,
             seg=32, ring=16)

for i in range(14):
    d = Vector((random.uniform(-1, 1), random.uniform(-1, 1),
                random.uniform(-1, 1))).normalized()
    uvsphere(f"Vesicle_{i}", random.uniform(0.02, 0.04),
             loc=d * random.uniform(0.45, 0.92), mat=mat_cv, coll=ORG,
             seg=24, ring=12)


# floating debris / plankton particles (bokeh depth cues)
_rng = random.Random(909)
for i in range(60):
    d = Vector((_rng.uniform(-1, 1), _rng.uniform(-1, 1), _rng.uniform(-1, 1))).normalized()
    dist = _rng.uniform(2.2, 5.0)
    uvsphere(f"Plankton_{i:02d}", _rng.uniform(0.008, 0.03), loc=d * dist,
             mat=cs.material_bacteria("Plankton_" + str(i)), coll=ENV, seg=12, ring=8)
# --------------------------------------------------------------------------
# camera + lights
# --------------------------------------------------------------------------
TARGET = Vector((-0.05, 0.0, 0.02))


def look_at(obj, target):
    d = target - obj.location
    obj.rotation_euler = d.to_track_quat("-Z", "Y").to_euler()


cam_data = bpy.data.cameras.new("Camera")
cam_data.lens = 60
cam = bpy.data.objects.new("Camera", cam_data)
scene.collection.objects.link(cam)
CAM = argv[argv.index("--cam") + 1] if "--cam" in argv else "wide"
if CAM == "wide":
    cam.location = Vector((-0.9, -5.2, 1.7))
elif CAM == "nucleus":
    cam.location = NUC_LOC + Vector((-0.35, -1.25, 0.30))
    cam_data.lens = 85
elif CAM == "vac":
    cam.location = Vector((-1.30, -1.45, 0.75))
    cam_data.lens = 85
elif CAM == "top":
    cam.location = Vector((0.0, -0.4, 5.0))
    cam_data.lens = 45
look_at(cam, TARGET)
scene.camera = cam


def area_light(name, loc, energy, size=3.0, color=(1, 1, 1), target=TARGET):
    ld = bpy.data.lights.new(name, "AREA")
    ld.energy = energy
    ld.size = size
    ld.color = color
    o = bpy.data.objects.new(name, ld)
    scene.collection.objects.link(o)
    o.location = loc
    look_at(o, target)
    return o


area_light("Key", (3.4, -4.2, 4.4), 700, 3.0, (1.0, 0.96, 0.90))
area_light("Fill", (-4.4, -3.4, 0.4), 220, 4.0, (0.68, 0.84, 1.0))
area_light("Rim", (-1.8, 4.6, 3.2), 800, 2.6, (0.70, 0.88, 1.0))
area_light("Top", (0.4, 0.6, 4.6), 250, 3.0, (0.80, 0.93, 1.0))


def inner_light(name, loc, energy, radius=0.12, color=(1, 1, 1)):
    """Point light placed *inside* the cell. Camera visibility is off so it
    never shows up as a glowing ball, it only lights the organelles."""
    ld = bpy.data.lights.new(name, "POINT")
    ld.energy = energy
    ld.shadow_soft_size = radius
    ld.color = color
    o = bpy.data.objects.new(name, ld)
    scene.collection.objects.link(o)
    o.location = loc
    o.visible_camera = False      # ray visibility (Blender 3.0+)
    return o


inner_light("InnerFillFront", (0.0, -0.55, 0.35), 26, 0.20, (0.85, 0.95, 1.0))
inner_light("InnerFillLeft", (-0.55, -0.35, 0.20), 10, 0.16, (0.75, 0.95, 1.0))


# world — dark aquarium gradient
world = bpy.data.worlds.new("World")
scene.world = world
world.use_nodes = True
wnt = world.node_tree
wnt.nodes.clear()
wout = wnt.nodes.new("ShaderNodeOutputWorld")
bg = wnt.nodes.new("ShaderNodeBackground")
grad = wnt.nodes.new("ShaderNodeTexGradient")
mapping = wnt.nodes.new("ShaderNodeMapping")
texco = wnt.nodes.new("ShaderNodeTexCoord")
ramp = wnt.nodes.new("ShaderNodeValToRGB")
ramp.color_ramp.elements[0].position = 0.25
ramp.color_ramp.elements[0].color = (0.004, 0.012, 0.020, 1)
ramp.color_ramp.elements[1].position = 0.95
ramp.color_ramp.elements[1].color = (0.055, 0.16, 0.20, 1)
wnt.links.new(texco.outputs["Generated"], mapping.inputs["Vector"])
wnt.links.new(mapping.outputs["Vector"], grad.inputs["Vector"])
wnt.links.new(grad.outputs["Fac"], ramp.inputs["Fac"])
wnt.links.new(ramp.outputs["Color"], bg.inputs["Color"])
bg.inputs["Strength"].default_value = 0.45
wnt.links.new(bg.outputs[0], wout.inputs["Surface"])

# --------------------------------------------------------------------------
# render settings
# --------------------------------------------------------------------------
scene.render.engine = "CYCLES"
scene.cycles.device = "CPU"
scene.cycles.samples = SAMPLES or (24 if PREVIEW else 160)
scene.cycles.use_adaptive_sampling = True
scene.cycles.adaptive_threshold = 0.03 if PREVIEW else 0.008
scene.cycles.adaptive_min_samples = 8
# optimised bounce budget: enough for two nested glass shells (membrane +
# nucleus / vacuoles) without paying for deep diffuse chains nobody sees
scene.cycles.max_bounces = 12
scene.cycles.transmission_bounces = 10
scene.cycles.transparent_max_bounces = 16
scene.cycles.glossy_bounces = 6
scene.cycles.diffuse_bounces = 4
scene.cycles.caustics_reflective = False
scene.cycles.caustics_refractive = False
scene.cycles.use_denoising = True
scene.cycles.denoiser = "OPENIMAGEDENOISE"
scene.cycles.use_light_tree = True
scene.cycles.tile_size = 128
scene.render.use_high_quality_normals = False
scene.render.resolution_x, scene.render.resolution_y = RES or ((640, 480) if PREVIEW else (1600, 1200))
scene.render.threads_mode = "FIXED"
scene.render.threads = THREADS
scene.render.use_persistent_data = True
scene.render.film_transparent = False
scene.view_settings.view_transform = "AgX"
scene.view_settings.look = "AgX - Medium High Contrast"
scene.view_settings.exposure = 0.25
scene.render.image_settings.file_format = "PNG"
scene.render.filepath = OUT_RENDER

# NOTE: the Blender 5.x GPU compositor crashes in this headless sandbox
# (no EGL/Vulkan backend), so bloom is applied afterwards with numpy
# (scripts/postfx.py) instead of the compositor.
scene.render.use_compositing = False

# --------------------------------------------------------------------------
# save + render
# --------------------------------------------------------------------------
bpy.ops.wm.save_as_mainfile(filepath=OUT_BLEND)
print("SAVED", OUT_BLEND)

if "--no-render" not in argv:
    bpy.ops.render.render(write_still=True)
    print("RENDERED", OUT_RENDER)
