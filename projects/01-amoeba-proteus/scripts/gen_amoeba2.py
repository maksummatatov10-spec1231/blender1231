"""
Amoeba proteus — procedural scene for Blender 5.3

Rebuilt to match a light-microscope reference photo of a living *Amoeba
proteus* lying flat on a slide:

  * flat, spread-out body with many broad pseudopodia (lobopodia)
  * clear hyaline ectoplasm band around the granular endoplasm
  * grainy grey-blue cytoplasm, slightly green-tinted from the food it digests
  * one dark, lens-shaped nucleus with granular chromatin
  * several green-olive food vacuoles stuffed with partly digested algae
  * one big, clear contractile vacuole near the trailing edge
  * thin, refractive plasma membrane that reads as a bright outline
  * light-grey slide background with a soft contact shadow

Run:
    blender -b -P gen_amoeba.py -- --preview --res 800x600 --samples 32
"""
import bpy
import bmesh
import math
import os
import random
import sys
from mathutils import Vector, noise as mnoise

# --------------------------------------------------------------------------
# CLI
# --------------------------------------------------------------------------
argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
PREVIEW = "--preview" in argv
NO_RENDER = "--no-render" in argv


def arg(name, default):
    if name in argv:
        return argv[argv.index(name) + 1]
    return default


RES = arg("--res", "640x480")
SAMPLES = int(arg("--samples", "24"))
THREADS = int(arg("--threads", "4"))
SUFFIX = arg("--suffix", "")
CAM = arg("--cam", "hero")

HERE = os.path.dirname(os.path.abspath(__file__))
PROJ = os.path.dirname(HERE)
ADDON = os.path.join(PROJ, "addon", "cell_shaders")
sys.path.insert(0, os.path.dirname(ADDON))
import cell_shaders as cs          # noqa: E402

SEED = 20261127
rng = random.Random(SEED)

# --------------------------------------------------------------------------
# scene reset
# --------------------------------------------------------------------------
bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.name = "AmoebaProteus"
scene.unit_settings.system = "NONE"

COLL_CELL = bpy.data.collections.new("Amoeba")
COLL_INT = bpy.data.collections.new("Organelles")
COLL_ENV = bpy.data.collections.new("Environment")
for c in (COLL_CELL, COLL_INT, COLL_ENV):
    scene.collection.children.link(c)

# --------------------------------------------------------------------------
# helpers
# --------------------------------------------------------------------------


def link(obj, coll):
    coll.objects.link(obj)
    return obj


def mesh_obj(name, bm, coll, mat=None, smooth=True):
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    if smooth:
        for poly in me.polygons:
            poly.use_smooth = True
    ob = bpy.data.objects.new(name, me)
    link(ob, coll)
    if mat:
        ob.data.materials.append(mat)
    return ob


def uvsphere(name, radius, loc=(0, 0, 0), scale=(1, 1, 1), seg=20, ring=12,
             coll=None, mat=None):
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=seg, v_segments=ring, radius=radius)
    ob = mesh_obj(name, bm, coll or COLL_INT, mat)
    ob.location = loc
    ob.scale = scale
    return ob


def tube(name, pts, radius, mat, coll=None, res=2, close=False):
    cu = bpy.data.curves.new(name, "CURVE")
    cu.dimensions = "3D"
    cu.bevel_depth = radius
    cu.bevel_resolution = res
    cu.resolution_u = 6
    sp = cu.splines.new("BEZIER")
    sp.bezier_points.add(len(pts) - 1)
    for bp, p in zip(sp.bezier_points, pts):
        bp.co = p
        bp.handle_left_type = bp.handle_right_type = "AUTO"
    sp.use_cyclic_u = close
    ob = bpy.data.objects.new(name, cu)
    link(ob, coll or COLL_INT)
    ob.data.materials.append(mat)
    return ob


# --------------------------------------------------------------------------
# the cell outline: a polar radius function with broad pseudopodia
# --------------------------------------------------------------------------
BODY_R = 1.18           # mean radius of the flattened body
BODY_H = 0.093          # half thickness at the centre
RIM_T = 0.012           # thickness at the very edge (thin hyaline rim)

# each lobe: (angle, half-width in rad, amplitude)
LOBES = [
    (0.02, 0.20, 1.35), (0.52, 0.11, 0.55), (1.15, 0.24, 1.50),
    (1.68, 0.10, 0.45), (2.22, 0.22, 1.15), (2.85, 0.12, 0.55),
    (3.38, 0.26, 1.55), (3.95, 0.11, 0.42), (4.48, 0.20, 1.00),
    (5.02, 0.13, 0.55), (5.58, 0.23, 1.25),
]
# secondary bumps make the outline organic rather than a clean star
MICRO = [(rng.uniform(0, math.tau), rng.uniform(0.10, 0.20),
          rng.uniform(0.04, 0.10)) for _ in range(16)]


def wrap(a):
    while a > math.pi:
        a -= math.tau
    while a < -math.pi:
        a += math.tau
    return a


def radius_at(theta):
    """Outline radius for a given polar angle (theta measured from +X)."""
    r = 1.0
    for ang, w, amp in LOBES:
        d = wrap(theta - ang)
        r += amp * math.exp(-0.5 * (d / w) ** 2)
    for ang, w, amp in MICRO:
        d = wrap(theta - ang)
        r += amp * math.exp(-0.5 * (d / w) ** 2)
    # low frequency wobble so the pseudopodia are never symmetric
    r += 0.030 * mnoise.noise(Vector((math.cos(theta) * 1.7,
                                      math.sin(theta) * 1.7, 11.3)))
    return BODY_R * max(0.38, r)


def stretch_at(theta):
    """0..1 — how far this angle is pushed out (used to thin the tips)."""
    r = radius_at(theta)
    return min(1.0, max(0.0, (r / BODY_R - 1.0) / 0.75))


def thickness_at(theta):
    """Half thickness: thick body, thin hyaline pseudopod tips."""
    s = stretch_at(theta)
    return BODY_H * (1.0 - 0.55 * s) + RIM_T * 0.3


def build_body():
    """Lens-shaped mesh whose outline follows radius_at()."""
    n_theta = 288
    n_u = 22
    bm = bmesh.new()
    radial = []          # keeps the 'radial' attribute values in vertex order

    thetas = [i / n_theta * math.tau for i in range(n_theta)]
    radii = [radius_at(t) for t in thetas]

    top_rings, bot_rings = [], []
    for j in range(1, n_u + 1):
        u = j / n_u
        ring_top, ring_bot = [], []
        for i, t in enumerate(thetas):
            r = radii[i] * u
            h = thickness_at(t) * (1.0 - u ** 2.6) ** 0.55
            x, y = math.cos(t) * r, math.sin(t) * r
            ring_top.append(bm.verts.new((x, y, h)))
            ring_bot.append(bm.verts.new((x, y, -h)))
            radial.extend((u, u))     # one per vertex (top + bottom)
        top_rings.append(ring_top)
        bot_rings.append(ring_bot)

    pole_t = bm.verts.new((0, 0, thickness_at(0.0)))
    pole_b = bm.verts.new((0, 0, -thickness_at(0.0)))
    radial.extend((0.0, 0.0))     # the two poles

    # faces: poles -> first ring
    for i in range(n_theta):
        n = (i + 1) % n_theta
        bm.faces.new((pole_t, top_rings[0][i], top_rings[0][n]))
        bm.faces.new((pole_b, bot_rings[0][n], bot_rings[0][i]))

    for j in range(n_u - 1):
        for i in range(n_theta):
            n = (i + 1) % n_theta
            bm.faces.new((top_rings[j][i], top_rings[j + 1][i],
                          top_rings[j + 1][n], top_rings[j][n]))
            bm.faces.new((bot_rings[j][i], bot_rings[j][n],
                          bot_rings[j + 1][n], bot_rings[j + 1][i]))

    bm.verts.ensure_lookup_table()
    bm.faces.ensure_lookup_table()
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)

    me = bpy.data.meshes.new("AmoebaBody")
    bm.to_mesh(me)
    bm.free()
    for p in me.polygons:
        p.use_smooth = True
    ob = bpy.data.objects.new("AmoebaBody", me)
    link(ob, COLL_CELL)

    # store the radial coordinate so the shader can make a clear ectoplasm band
    attr = me.attributes.new("radial", "FLOAT", "POINT")
    attr.data.foreach_set("value", radial)
    return ob


body = build_body()

# --------------------------------------------------------------------------
# materials
# --------------------------------------------------------------------------
mat_cyto = cs.material_amoeba_body(
    "Cytoplasm", tint=(0.36, 0.46, 0.47), absorb_tint=(0.40, 0.55, 0.57),
    absorption=0.0, grain_scale=16.0, granulation=0.0, hyaline=0.50,
    rim=0.50, emission=0.0)

mat_membrane = cs.material_cell_wall(
    "Membrane", tint=(0.80, 0.90, 0.96, 1), ior=1.34, roughness=0.06, rim=6.0)

mat_granule = cs.material_granule_scatter(
    "Granule", dark=(0.10, 0.14, 0.15), light=(0.52, 0.59, 0.61),
    scale=55.0, roughness=0.85, bump=0.05, emission=0.0)

mat_nucleus = cs.material_nucleus_dark("Nucleus", tint=(0.058, 0.060, 0.080),
                                       rim=(0.54, 0.58, 0.68), chromatin=0.30)
mat_chromatin = cs.material_chromatin("Chromatin", tint=(0.16, 0.20, 0.30),
                                      strength=0.0)
mat_food = cs.material_food_vacuole("FoodVacuole", tint=(0.042, 0.085, 0.010))
mat_food2 = cs.material_food_vacuole("FoodVacuoleB", tint=(0.026, 0.055, 0.008))
mat_crystal = cs.material_crystal("Crystal")
mat_lipid = cs.material_lipid("Lipid")
mat_vac = cs.material_bubble("ContractileVacuole", tint=(0.40, 0.50, 0.58),
                             ring=(0.05, 0.09, 0.12), glow=0.0)

body.data.materials.append(mat_cyto)

# granular endoplasm: an inset copy of the body, so the cell has a grainy
# interior core and a clear hyaline rim — exactly how A. proteus looks
# (the granular endoplasm is now a shading effect on the body itself; a thin
# clear ectoplasm shell is kept to give the pseudopod tips a hyaline cap)
ecto = body.copy()
ecto.data = body.data.copy()
ecto.name = "Ectoplasm"
ecto.data.name = "EctoplasmMesh"
link(ecto, COLL_CELL)
ecto.data.materials.clear()
ecto.data.materials.append(cs.material_cell_gel(
    "EctoplasmGel", tint=(0.82, 0.90, 0.92), density=0.06,
    noise_scale=6.0, emission=0.02))
ecto.scale = (1.004, 1.004, 1.02)

# thin hyaline ectoplasm shell: a slightly expanded copy of the body, rendered
# as clear refractive protoplasm (the pale band around the granulated interior)
# --------------------------------------------------------------------------
# organelle placement helpers
# --------------------------------------------------------------------------


def roughen(ob, amp=0.12, scale=3.0, seed=0):
    """Push the vertices of a sphere in/out with Perlin noise so organelles look
    organic instead of like perfect ellipsoids."""
    me = ob.data
    off = Vector((seed * 3.1, seed * 7.7, seed * 1.3))
    for v in me.vertices:
        d = v.co.normalized() if v.co.length > 1e-6 else Vector((0, 0, 1))
        n = mnoise.noise(v.co * scale + off)
        v.co += d * n * amp
    me.update()


def inside_point(min_r=0.0, max_r=0.80, z_frac=0.55):
    """Random point inside the flat cell body."""
    for _ in range(200):
        t = rng.uniform(0, math.tau)
        rr = radius_at(t) * rng.uniform(min_r, max_r)
        x, y = math.cos(t) * rr, math.sin(t) * rr
        lim = thickness_at(t) * (1.0 - (rr / radius_at(t)) ** 2.6) ** 0.55
        z = rng.uniform(-lim, lim) * z_frac
        if abs(z) < lim * z_frac + 1e-6:
            return Vector((x, y, z))
    return Vector((0, 0, 0))


def surface_z(x, y):
    t = math.atan2(y, x) % math.tau
    rr = math.hypot(x, y)
    lim = thickness_at(t) * (1.0 - min(1.0, (rr / radius_at(t)) ** 2.6)) ** 0.55
    return lim



# --------------------------------------------------------------------------
# real granules — thousands of tiny spheres, built directly as one mesh
# --------------------------------------------------------------------------
# (Geometry Nodes' "Distribute Points in Volume" silently produced nothing for
#  this body and the surface-based variant crashed the depsgraph in headless
#  Blender 5.3, so the granules are generated in Python: one mesh, several
#  material slots for per-granule colour variation. It is both faster and
#  deterministic.)
gran_mats = [mat_granule]
for gi in range(4):
    f = 0.55 + gi * 0.16
    gran_mats.append(cs.material_granule_scatter(
        f"GranuleTone{gi}",
        dark=(0.10 * f, 0.14 * f, 0.15 * f),
        light=(0.52 * f, 0.59 * f, 0.61 * f),
        scale=55.0, roughness=0.85, bump=0.05, emission=0.0))

N_GRAN = 5200
_g = random.Random(4242)


def build_granules():
    bm = bmesh.new()
    tmp = bmesh.new()
    bmesh.ops.create_icosphere(tmp, subdivisions=1, radius=1.0)
    proto_verts = [v.co.copy() for v in tmp.verts]
    proto_faces = [[v.index for v in f.verts] for f in tmp.faces]
    tmp.free()
    slots = []
    for gi in range(N_GRAN):
        p = inside_point(0.0, 0.985, 0.86)
        t = math.atan2(p.y, p.x) % math.tau
        rr = math.hypot(p.x, p.y)
        lim = thickness_at(t) * (1.0 - min(1.0, (rr / radius_at(t)) ** 2.6)) ** 0.55
        p.z = max(-0.97 * lim, min(0.97 * lim, p.z))
        r = _g.uniform(0.007, 0.020)
        base = len(bm.verts)
        for co in proto_verts:
            bm.verts.new(p + co * r)
        bm.verts.ensure_lookup_table()
        for f in proto_faces:
            bm.faces.new([bm.verts[base + i] for i in f])
        slots.extend([_g.randint(0, len(gran_mats) - 1)] * len(proto_faces))
    bm.normal_update()
    me = bpy.data.meshes.new("GranulesMesh")
    bm.to_mesh(me)
    bm.free()
    for m in gran_mats:
        me.materials.append(m)
    for i, poly in enumerate(me.polygons):
        poly.material_index = slots[i] if i < len(slots) else 0
        poly.use_smooth = True
    ob = bpy.data.objects.new("Granules", me)
    link(ob, COLL_CELL)
    return ob


granules = build_granules()

# --------------------------------------------------------------------------
# nucleus — dark lens-shaped body, slightly off centre
# --------------------------------------------------------------------------
NUC_C = Vector((0.16, -0.10, 0.0))
NUC_R = 0.365
nuc = uvsphere("Nucleus", NUC_R, loc=NUC_C, scale=(1.22, 0.92, 0.46),
               seg=48, ring=32, coll=COLL_INT, mat=mat_nucleus)
# envelope: very thin clear shell just outside the nucleus
# (no separate clear envelope shell: it only fogged the nucleus; the bright
#  refracting rim is part of the nucleus shader itself)
# chromatin granules inside the nucleus
for i in range(90):
    d = Vector((rng.uniform(-1, 1), rng.uniform(-1, 1), rng.uniform(-1, 1)))
    if d.length > 1.0:
        d.normalize()
    d.z *= 0.5
    p = NUC_C + Vector((d.x * 0.24, d.y * 0.19, d.z * 0.10))
    uvsphere(f"Chromatin_{i:02d}", rng.uniform(0.010, 0.026), loc=p,
             scale=(1, 1, 0.6), seg=10, ring=6, coll=COLL_INT,
             mat=mat_chromatin)

# nucleolus: a denser, darker body inside the nucleus
uvsphere("Nucleolus", 0.075, loc=NUC_C + Vector((-0.08, 0.05, 0.05)),
         scale=(1.0, 0.85, 0.55), seg=20, ring=14, coll=COLL_INT,
         mat=cs.material_nucleolus("Nucleolus", tint=(0.10, 0.12, 0.20)))

# --------------------------------------------------------------------------
# food vacuoles — large olive-green sacs with partly digested algae
# --------------------------------------------------------------------------
FOOD = [
    (Vector((-1.05, 0.62, 0.02)), 0.21),
    (Vector((-0.55, 1.05, 0.00)), 0.15),
    (Vector((0.55, 1.15, 0.03)), 0.175),
    (Vector((1.15, 0.28, -0.02)), 0.135),
    (Vector((0.95, -0.72, 0.02)), 0.16),
    (Vector((-0.30, -1.10, -0.02)), 0.145),
    (Vector((-0.85, -0.55, 0.01)), 0.18),
    (Vector((0.05, 0.48, 0.05)), 0.095),
    (Vector((-0.85, 0.10, 0.04)), 0.085),
]
for i, (c, r) in enumerate(FOOD):
    zc = min(0.055, max(0.02, surface_z(c.x, c.y) * 0.55))
    c = Vector((c.x, c.y, zc))
    fv = uvsphere(f"FoodVacuole_{i}", r, loc=c,
                  scale=(1.0 + rng.uniform(-0.18, 0.18),
                         1.0 + rng.uniform(-0.18, 0.18),
                         0.74 + rng.uniform(-0.08, 0.10)),
                  seg=32, ring=22, coll=COLL_INT,
                  mat=mat_food if i % 2 == 0 else mat_food2)
    fv.rotation_euler = (0, 0, rng.uniform(0, math.tau))
    roughen(fv, amp=0.16 * r, scale=2.2, seed=i)
    # partly digested algae inside
    for k in range(rng.randint(7, 12)):
        d = Vector((rng.uniform(-1, 1), rng.uniform(-1, 1),
                    rng.uniform(-1, 1))).normalized()
        uvsphere(f"Alga_{i}_{k}", r * rng.uniform(0.20, 0.34),
                 loc=c + d * r * rng.uniform(0.15, 0.55),
                 scale=(1.0, 1.0, 0.8), seg=14, ring=10, coll=COLL_INT,
                 mat=cs.material_bacteria(f"AlgaMat_{i}_{k}",
                                          tint=(0.22, 0.40, 0.09)))

# --------------------------------------------------------------------------
# contractile vacuole — big, clear, with radial canals
# --------------------------------------------------------------------------
VAC_C = Vector((-0.88, 0.04, 0.035))
cv = uvsphere("ContractileVacuole", 0.235, loc=VAC_C, scale=(1.0, 1.0, 0.68),
              seg=40, ring=26, coll=COLL_INT, mat=mat_vac)
roughen(cv, amp=0.022, scale=2.0, seed=7)
for i in range(10):
    a = i / 10 * math.tau + 0.2
    r0 = 0.20
    pts = []
    for t in (0.0, 0.5, 1.0):
        rr = r0 + t * 0.30
        pts.append(VAC_C + Vector((math.cos(a + t * 0.5) * rr,
                                   math.sin(a + t * 0.5) * rr,
                                   rng.uniform(-0.01, 0.01))))
    tube(f"Canal_{i:02d}", pts, 0.006, mat_vac, res=2)

# --------------------------------------------------------------------------
# lipid droplets, crystals, small vesicles
# --------------------------------------------------------------------------
rng_l = random.Random(11)
for i in range(26):
    p = inside_point(0.1, 0.82, 0.5)
    uvsphere(f"Lipid_{i:02d}", rng_l.uniform(0.012, 0.032), loc=p,
             seg=14, ring=10, coll=COLL_INT, mat=mat_lipid)

for i in range(16):
    p = inside_point(0.15, 0.75, 0.45)
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, segments=6,
                          radius1=0.0, radius2=0.016, depth=0.075)
    ob = mesh_obj(f"Crystal_{i:02d}", bm, COLL_INT, mat_crystal)
    ob.location = p
    ob.rotation_euler = (rng.uniform(-1, 1), rng.uniform(-1, 1),
                         rng.uniform(0, math.tau))


# --------------------------------------------------------------------------
# granular endoplasmic reticulum: layered membranes spreading from the nucleus
# --------------------------------------------------------------------------
mat_er = cs.material_cell_gel("EndoplasmicReticulum", tint=(0.72, 0.80, 0.82),
                              density=0.16, noise_scale=3.0, emission=0.05)
for i in range(10):
    a0 = NUC_C.to_2d().angle_signed(Vector((1, 0))) + i * 0.44 + rng.uniform(-0.1, 0.1)
    pts = []
    rr = 0.34
    for k in range(6):
        a = a0 + k * 0.16
        rr += rng.uniform(0.05, 0.11)
        pts.append(Vector((NUC_C.x + math.cos(a) * rr,
                           NUC_C.y + math.sin(a) * rr,
                           rng.uniform(-0.012, 0.012))))
    tube(f"ER_{i:02d}", pts, 0.0075, mat_er, res=2)

# --------------------------------------------------------------------------
# mitochondria: small dark rods, scattered through the endoplasm
# --------------------------------------------------------------------------
mat_mito = cs.material_mitochondrion("Mitochondrion", tint=(0.58, 0.55, 0.48))
for i in range(34):
    p = inside_point(0.15, 0.76, 0.42)
    ob = uvsphere(f"Mito_{i:02d}", rng.uniform(0.018, 0.030),
                  loc=p, scale=(2.6, 0.85, 0.55),
                  seg=16, ring=10, coll=COLL_INT, mat=mat_mito)
    ob.rotation_euler = (rng.uniform(-0.3, 0.3), rng.uniform(-0.3, 0.3),
                         rng.uniform(0, math.tau))

# --------------------------------------------------------------------------
# small vesicles: bright clear bubbles
# --------------------------------------------------------------------------
mat_ves = cs.material_bubble("Vesicle", tint=(0.70, 0.78, 0.84),
                             ring=(0.10, 0.16, 0.22), glow=0.06)
for i in range(46):
    p = inside_point(0.10, 0.88, 0.5)
    uvsphere(f"Vesicle_{i:02d}", rng.uniform(0.008, 0.020), loc=p,
             seg=12, ring=8, coll=COLL_INT, mat=mat_ves)

# --------------------------------------------------------------------------
# membrane: thin refractive pellicle covering the body
# --------------------------------------------------------------------------
# (no extra membrane shell: the pellicle is drawn inside the body shader, and
#  every extra transparent surface multiplied render time)

# --------------------------------------------------------------------------
# slide, background, lights
# --------------------------------------------------------------------------
bpy.ops.mesh.primitive_plane_add(size=40, location=(0, 0, -0.34))
slide = bpy.context.object
slide.name = "Slide"
for c in list(slide.users_collection):
    c.objects.unlink(slide)
link(slide, COLL_ENV)
mat_slide = bpy.data.materials.new("SlideGlass")
mat_slide.use_nodes = True
nt = mat_slide.node_tree
nt.nodes.clear()
co = nt.nodes.new("ShaderNodeTexCoord")
grad = nt.nodes.new("ShaderNodeTexGradient")
grad.gradient_type = "SPHERICAL"
nt.links.new(co.outputs["Object"], grad.inputs["Vector"])
ramp = nt.nodes.new("ShaderNodeValToRGB")
ramp.color_ramp.elements[0].position = 0.10
ramp.color_ramp.elements[0].color = (0.47, 0.53, 0.57, 1)
ramp.color_ramp.elements[1].position = 0.85
ramp.color_ramp.elements[1].color = (0.16, 0.19, 0.22, 1)
nt.links.new(grad.outputs["Fac"], ramp.inputs["Fac"])
p = nt.nodes.new("ShaderNodeBsdfPrincipled")
p.inputs["Roughness"].default_value = 0.72
p.inputs["Specular IOR Level"].default_value = 0.1
nt.links.new(ramp.outputs["Color"], p.inputs["Base Color"])
o = nt.nodes.new("ShaderNodeOutputMaterial")
nt.links.new(p.outputs[0], o.inputs["Surface"])
slide.data.materials.append(mat_slide)

world = bpy.data.worlds.new("MicroscopeWorld")
scene.world = world
world.use_nodes = True
wn = world.node_tree
wn.nodes.clear()
bg = wn.nodes.new("ShaderNodeBackground")
bg.inputs["Color"].default_value = (0.42, 0.47, 0.52, 1)
bg.inputs["Strength"].default_value = 0.12
wo = wn.nodes.new("ShaderNodeOutputWorld")
wn.links.new(bg.outputs[0], wo.inputs["Surface"])


def area(name, loc, energy, size, color=(1, 1, 1), rot=(0, 0, 0)):
    ld = bpy.data.lights.new(name, "AREA")
    ld.energy = energy
    ld.size = size
    ld.shape = "SQUARE"
    ld.color = color
    ob = bpy.data.objects.new(name, ld)
    link(ob, COLL_ENV)
    ob.location = loc
    ob.rotation_euler = rot
    ob.visible_camera = False
    return ob


# transmitted-light microscope: big soft source above, fill from below
key = area("KeyLight", (-1.4, -1.6, 3.4), 300, 4.2, (1.0, 0.99, 0.97))
key.rotation_euler = (0, 0, 0)
fill = area("FillLight", (-3.2, -2.6, 1.6), 45, 4.0, (0.80, 0.90, 1.0))
fill.rotation_euler = (math.radians(70), 0, math.radians(-52))
rim = area("RimLight", (2.8, 3.0, 1.4), 60, 3.0, (0.92, 0.98, 1.0))
rim.rotation_euler = (math.radians(72), 0, math.radians(132))
below = area("BelowLight", (0.0, -0.4, -1.2), 25, 4.0, (0.9, 0.95, 1.0))
below.rotation_euler = (math.pi, 0, 0)

# --------------------------------------------------------------------------
# camera
# --------------------------------------------------------------------------
cam_data = bpy.data.cameras.new("Camera")
cam_data.lens = 55
cam = bpy.data.objects.new("Camera", cam_data)
link(cam, COLL_ENV)
scene.camera = cam

TARGET = Vector((0.0, 0.02, 0.0))
if CAM == "hero":
    cam.location = Vector((-0.80, -4.35, 7.05))
elif CAM == "top":
    cam.location = Vector((0.02, -0.35, 9.4))
elif CAM == "nucleus":
    cam.location = NUC_C + Vector((-0.12, -1.85, 1.35))
    cam_data.lens = 78
    TARGET = NUC_C + Vector((0.0, 0.0, 0.02))
elif CAM == "vac":
    cam.location = VAC_C + Vector((-0.30, -1.35, 1.00))
    cam_data.lens = 80
    TARGET = VAC_C
elif CAM == "food":
    cam.location = Vector((-0.62, 0.42, 0.05)) + Vector((-0.20, -1.05, 0.85))
    cam_data.lens = 80
    TARGET = Vector((-0.62, 0.42, 0.02))

direction = TARGET - cam.location
cam.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()
cam_data.dof.use_dof = True
cam_data.dof.focus_distance = direction.length
cam_data.dof.aperture_fstop = 4.0 if CAM in ("hero", "top") else 2.2

# --------------------------------------------------------------------------
# render settings
# --------------------------------------------------------------------------
r = scene.render
r.resolution_x, r.resolution_y = (int(v) for v in RES.split("x"))
r.resolution_percentage = 100
r.film_transparent = False
r.engine = "CYCLES"
r.threads_mode = "FIXED"
r.threads = THREADS

scene.cycles.device = "CPU"
scene.cycles.samples = SAMPLES
scene.cycles.use_adaptive_sampling = True
scene.cycles.adaptive_threshold = 0.06 if PREVIEW else 0.02
scene.cycles.adaptive_min_samples = 8
scene.cycles.max_bounces = 6
scene.cycles.transmission_bounces = 4
scene.cycles.transparent_max_bounces = 8
scene.cycles.diffuse_bounces = 2
scene.cycles.glossy_bounces = 2
scene.cycles.volume_bounces = 0
scene.cycles.caustics_refractive = False
scene.cycles.caustics_reflective = False
scene.render.use_persistent_data = True
scene.cycles.use_denoising = True
scene.cycles.denoiser = "OPENIMAGEDENOISE"
scene.cycles.use_light_tree = True
scene.cycles.tile_size = 128
scene.render.use_compositing = False

scene.view_settings.view_transform = "AgX"
scene.view_settings.look = "AgX - Medium High Contrast"
scene.view_settings.exposure = 0.05

OUT_DIR = os.path.join(PROJ, "renders")
os.makedirs(OUT_DIR, exist_ok=True)
r.filepath = os.path.join(OUT_DIR, f"amoeba2{SUFFIX}.png")
r.image_settings.color_mode = "RGB"
r.image_settings.file_format = "PNG"

BLEND = os.path.join(PROJ, f"amoeba_proteus_v2{SUFFIX}.blend")
if not NO_RENDER:
    print(f"RENDERING {r.resolution_x}x{r.resolution_y} @ {SAMPLES} spp -> {r.filepath}")
    bpy.ops.render.render(write_still=True)
    print("RENDERED", r.filepath)

bpy.ops.wm.save_as_mainfile(filepath=BLEND)
print("SAVED", BLEND)
