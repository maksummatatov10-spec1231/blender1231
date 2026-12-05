import bpy
import math
import os
from mathutils import Vector

# Alfa Romeo 33 Stradale inspired concept model from the six supplied orthographic references.
# Coordinates: X is the car's length (nose at -X), Y is width, Z is up. Units are metres.
OUT_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "output")
RENDER_DIR = os.path.join(OUT_DIR, "renders")
os.makedirs(RENDER_DIR, exist_ok=True)

# ---------- clean scene ----------
bpy.ops.object.select_all(action='SELECT')
bpy.ops.object.delete(use_global=False)
for datablocks in (bpy.data.meshes, bpy.data.curves, bpy.data.materials, bpy.data.cameras, bpy.data.lights):
    for block in list(datablocks):
        if block.users == 0:
            datablocks.remove(block)

# ---------- materials ----------
def principled(name, color, metallic=0.0, roughness=0.35, coat=0.0, emission=None):
    mat = bpy.data.materials.new(name)
    mat.diffuse_color = (*color, 1.0)
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value = (*color, 1.0)
    bsdf.inputs["Metallic"].default_value = metallic
    bsdf.inputs["Roughness"].default_value = roughness
    if "Coat Weight" in bsdf.inputs:
        bsdf.inputs["Coat Weight"].default_value = coat
        bsdf.inputs["Coat Roughness"].default_value = 0.18
    if emission:
        if "Emission Color" in bsdf.inputs:
            bsdf.inputs["Emission Color"].default_value = (*emission[0], 1.0)
            bsdf.inputs["Emission Strength"].default_value = emission[1]
        else:
            bsdf.inputs["Emission"].default_value = (*emission[0], 1.0)
            bsdf.inputs["Emission Strength"].default_value = emission[1]
    return mat

paint = principled("Rosso Alfa | deep metallic red", (0.27, 0.004, 0.014), 0.48, 0.25, 0.5)
paint_dark = principled("Rosso Alfa | shadow red", (0.12, 0.004, 0.012), 0.48, 0.24, 0.45)
carbon = principled("Forged carbon | satin black", (0.012, 0.017, 0.02), 0.32, 0.27)
black = principled("Intake black", (0.004, 0.006, 0.008), 0.1, 0.26)
rubber = principled("Performance tyre rubber", (0.012, 0.014, 0.015), 0.0, 0.73)
rubber_detail = principled("Tyre sidewall lettering", (0.06, 0.065, 0.067), 0.0, 0.62)
bronze = principled("Warm forged bronze", (0.57, 0.34, 0.14), 0.82, 0.22, 0.3)
bronze_light = principled("Machined bronze highlight", (0.76, 0.51, 0.25), 0.78, 0.18)
steel = principled("Brushed stainless steel", (0.48, 0.54, 0.57), 0.85, 0.22)
rotor_mat = principled("Carbon ceramic rotor", (0.12, 0.14, 0.15), 0.65, 0.35)
red_lens = principled("Tail lamp | illuminated ruby", (0.55, 0.008, 0.018), 0.18, 0.2, 0.2, ((1.0, 0.012, 0.025), 2.0))
white_led = principled("LED | cool white", (0.8, 0.91, 1.0), 0.1, 0.15, 0.2, ((0.8, 0.92, 1.0), 3.3))
front_grille = principled("Scudetto grille | black enamel", (0.012, 0.016, 0.019), 0.48, 0.2)
glass = principled("Smoked glass", (0.018, 0.033, 0.044), 0.46, 0.13, 0.55)
interior = principled("Interior | charcoal leather", (0.025, 0.03, 0.032), 0.05, 0.52)
seat_leather = principled("Interior | oxblood leather", (0.16, 0.025, 0.035), 0.05, 0.4)
white = principled("Badge enamel", (0.86, 0.86, 0.78), 0.1, 0.22)
green = principled("Quadrifoglio green", (0.025, 0.34, 0.11), 0.12, 0.25)

# ---------- geometry helpers ----------
def smooth(obj):
    if obj.type == 'MESH':
        for poly in obj.data.polygons:
            poly.use_smooth = True
    return obj

def bevel(obj, width=0.03, segments=3):
    mod = obj.modifiers.new("Soft machined edges", 'BEVEL')
    mod.width = width
    mod.segments = segments
    return obj

def uv_sphere(name, loc, scale, mat, seg=32, rings=20):
    bpy.ops.mesh.primitive_uv_sphere_add(segments=seg, ring_count=rings, location=loc)
    obj = bpy.context.object
    obj.name = name
    obj.scale = scale
    obj.data.materials.append(mat)
    smooth(obj)
    return obj

def cube(name, loc, scale, mat, edge=0.025):
    bpy.ops.mesh.primitive_cube_add(size=1, location=loc)
    obj = bpy.context.object
    obj.name = name
    obj.dimensions = scale
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    obj.data.materials.append(mat)
    if edge:
        bevel(obj, edge, 3)
    return obj

def cylinder(name, loc, radius, depth, mat, axis='Y', vertices=48):
    bpy.ops.mesh.primitive_cylinder_add(vertices=vertices, radius=radius, depth=depth, location=loc)
    obj = bpy.context.object
    obj.name = name
    if axis == 'Y':
        obj.rotation_euler[0] = math.pi / 2
    elif axis == 'X':
        obj.rotation_euler[1] = math.pi / 2
    obj.data.materials.append(mat)
    bevel(obj, min(0.012, depth * 0.18), 2)
    smooth(obj)
    return obj

def torus(name, loc, major, minor, mat, axis='Y', major_segments=64, minor_segments=12):
    bpy.ops.mesh.primitive_torus_add(major_segments=major_segments, minor_segments=minor_segments,
                                    major_radius=major, minor_radius=minor, location=loc)
    obj = bpy.context.object
    obj.name = name
    if axis == 'Y':
        obj.rotation_euler[0] = math.pi / 2
    elif axis == 'X':
        obj.rotation_euler[1] = math.pi / 2
    obj.data.materials.append(mat)
    smooth(obj)
    return obj

def curve(name, points, radius, mat, cyclic=False, resolution=2):
    data = bpy.data.curves.new(name, 'CURVE')
    data.dimensions = '3D'
    data.resolution_u = 16
    data.bevel_depth = radius
    data.bevel_resolution = resolution
    spline = data.splines.new('POLY')
    spline.points.add(len(points) - 1)
    for p, co in zip(spline.points, points):
        p.co = (co[0], co[1], co[2], 1.0)
    spline.use_cyclic_u = cyclic
    obj = bpy.data.objects.new(name, data)
    bpy.context.collection.objects.link(obj)
    obj.data.materials.append(mat)
    return obj

def mesh_object(name, verts, faces, mat, smooth_faces=False):
    mesh = bpy.data.meshes.new(name + "Mesh")
    mesh.from_pydata(verts, [], faces)
    mesh.materials.append(mat)
    mesh.update()
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.collection.objects.link(obj)
    if smooth_faces:
        smooth(obj)
    return obj

def panel(name, verts, mat, thickness=0.006, bevel_width=0.006):
    obj = mesh_object(name, verts, [tuple(range(len(verts)))], mat)
    if thickness:
        solid = obj.modifiers.new("Thin formed panel", 'SOLIDIFY')
        solid.thickness = thickness
    if bevel_width:
        bevel(obj, bevel_width, 2)
    return obj

def aim(obj, target):
    obj.rotation_euler = (Vector(target) - obj.location).to_track_quat('-Z', 'Y').to_euler()

# ---------- sculpted monocoque / body shell ----------
# (x, half-width, top, lower centre). Smoothly interpolated across the car length.
profile = [
    (-2.55, .70, .78, .56), (-2.50, .82, .84, .51), (-2.40, .91, .91, .44),
    (-2.25, .95, .96, .41), (-2.08, .96, .99, .38), (-1.88, .95, 1.00, .36), (-1.65, .96, 1.03, .35),
    (-1.42, .98, 1.14, .34), (-1.18, .94, 1.06, .34), (-.92, .86, .95, .34),
    (-.65, .79, .92, .34), (-.40, .75, .97, .34), (-.10, .74, .96, .33),
    (.28, .75, .94, .33), (.62, .80, .93, .34), (.94, .87, .98, .34),
    (1.18, .92, 1.05, .35), (1.42, .98, 1.14, .35), (1.66, .98, 1.10, .36),
    (1.90, .94, 1.02, .37), (2.17, .87, .94, .40), (2.37, .91, .87, .46),
    (2.49, .90, .80, .53), (2.54, .80, .76, .60)
]

def interp_profile(x, idx):
    if x <= profile[0][0]:
        return profile[0][idx]
    if x >= profile[-1][0]:
        return profile[-1][idx]
    for i, (a, b) in enumerate(zip(profile[:-1], profile[1:])):
        if a[0] <= x <= b[0]:
            t = (x - a[0]) / (b[0] - a[0])
            p0 = profile[max(0, i-1)][idx]
            p1 = a[idx]
            p2 = b[idx]
            p3 = profile[min(len(profile)-1, i+2)][idx]
            # Catmull-Rom interpolation keeps a continuous tangent through each section,
            # avoiding the pinched reflections produced by per-segment smoothstep.
            return 0.5 * ((2*p1) + (-p0+p2)*t + (2*p0-5*p1+4*p2-p3)*t*t + (-p0+3*p1-3*p2+p3)*t*t*t)
    return profile[-1][idx]

wheel_xs = (-1.42, 1.42)
arch_radius = .555
wheel_z = .49
rings = 180
around = 24
body_verts = []
for i in range(rings):
    x = -2.55 + (5.09 * i / (rings - 1))
    width = interp_profile(x, 1)
    top = interp_profile(x, 2)
    bottom = interp_profile(x, 3)
    side_floor = .49
    for wx in wheel_xs:
        dx = abs(x - wx)
        if dx < arch_radius:
            arch_z = wheel_z + math.sqrt(max(0.0, arch_radius*arch_radius - dx*dx)) + .035
            side_floor = max(side_floor, arch_z)
    for j in range(around):
        a = 2 * math.pi * j / around
        ca, sa = math.cos(a), math.sin(a)
        y = width * sa
        if ca >= 0:
            z = side_floor + (top - side_floor) * (ca ** .58)
        else:
            z = bottom + (side_floor - bottom) * ((-ca) ** .72)
        body_verts.append((x, y, z))
body_faces = []
for i in range(rings - 1):
    for j in range(around):
        a = i*around + j
        b = i*around + (j+1) % around
        body_faces.append((a, b, b+around, a+around))
body_faces.append(tuple(range(around-1, -1, -1)))
body_faces.append(tuple((rings-1)*around + j for j in range(around)))
body = mesh_object("CAR BODY | continuous formed aluminium shell", body_verts, body_faces, paint, True)
sub = body.modifiers.new("Hand-shaped surfacing", 'SUBSURF')
sub.levels = 2
sub.render_levels = 2

# Undertray and front/rear aero.
cube("Flat carbon undertray", (0, 0, .36), (3.95, 1.50, .09), carbon, .045)
# Sills, one per side.
for s in (-1, 1):
    curve("Carbon side sill", [(-1.22,s*.83,.40),(-.85,s*.87,.34),(.45,s*.88,.34),(1.25,s*.91,.39)], .055, carbon)
    curve("Sill edge pinstripe", [(-1.15,s*.885,.405),(-.65,s*.91,.37),(.60,s*.92,.37),(1.16,s*.94,.405)], .009, bronze_light)

# ---------- cabin glazing and roof ----------
# Four curved quad glass panels, inset with a dark ceramic surround.
for s in (-1, 1):
    # Side windows: two panes separated by a slim black B-pillar.
    yfront, yroof = s*.695, s*.585
    panel("Side glass | forward", [(-.42,yfront,1.015),(-.055,yroof,1.405),(.285,yroof,1.405),(.315,s*.655,1.055)], glass, .008, .01)
    panel("Side glass | rear", [(.385,s*.655,1.055),(.36,yroof,1.405),(.63,yroof,1.405),(1.075,s*.70,1.005)], glass, .008, .01)
    # Red A- and C-pillars and dark B-pillar.
    curve("A-pillar | painted", [(-.49,s*.71,.99),(-.27,s*.65,1.23),(-.045,s*.59,1.43)], .038, paint)
    curve("B-pillar | gloss black", [(.31,s*.66,1.05),(.32,s*.61,1.24),(.34,s*.585,1.405)], .025, carbon)
    curve("C-pillar | painted", [(.63,s*.61,1.43),(.88,s*.66,1.22),(1.13,s*.73,.99)], .045, paint)
    # Roof shoulder follows the fastback taper.
    curve("Roof edge | red", [(-.045,s*.59,1.43),(.20,s*.595,1.49),(.47,s*.60,1.49),(.66,s*.62,1.43)], .045, paint)
# Roof crown panel, subtly convex across width.
roof_verts = [(-.065,-.57,1.435),(-.065,.57,1.435),(.18,-.59,1.485),(.18,.59,1.485),(.47,-.59,1.485),(.47,.59,1.485),(.68,-.60,1.425),(.68,.60,1.425)]
roof_faces = [(0,2,3,1),(2,4,5,3),(4,6,7,5)]
roof = mesh_object("Double-bubble red roof", roof_verts, roof_faces, paint, True)
sol = roof.modifiers.new("Roof skin", 'SOLIDIFY'); sol.thickness = .035
bev = roof.modifiers.new("Roof edge radius", 'BEVEL'); bev.width = .02; bev.segments = 3
# Windshield and rear screen in the car's longitudinal centre planes.
panel("Panoramic windscreen", [(-.53,-.66,.965),(-.53,.66,.965),(-.075,.56,1.425),(-.075,-.56,1.425)], glass, .01, .012)
panel("Fastback rear screen", [(.62,-.57,1.42),(.62,.57,1.42),(1.26,.70,.975),(1.26,-.70,.975)], glass, .01, .012)
# Thin perimeter seals and two wipers on the windscreen.
for s in (-1,1):
    curve("Windscreen ceramic frit", [(-.51,s*.65,.975),(-.30,s*.61,1.18),(-.08,s*.555,1.417)], .012, carbon)
for s in (-1,1):
    curve("Windscreen wiper", [(-.47,s*.10,1.005),(-.34,s*.28,1.045),(-.19,s*.48,1.08)], .012, carbon)
# Visible cabin: bucket seats, dashboard, steering wheel.
for s in (-1,1):
    seat = uv_sphere("Carbon bucket seat | shell", (.45,s*.29,.93), (.19,.19,.32), interior)
    seat.rotation_euler[1] = -.08
    uv_sphere("Oxblood seat centre", (.40,s*.29,.99), (.135,.145,.24), seat_leather)
    uv_sphere("Seat headrest", (.23,s*.29,1.19), (.115,.13,.095), seat_leather)
cube("Instrument binnacle", (-.18,0,1.015), (.28,1.06,.12), interior, .045)
# Steering wheel facing rearward, in XZ plane, just left of centre.
torus("Steering wheel", (-.20,-.34,1.10), .115, .012, steel, axis='Y', major_segments=48)
curve("Steering wheel spoke", [(-.20,-.35,1.10),(-.20,-.35,1.00)], .009, steel)

# ---------- four bronze multi-spoke wheels ----------
def make_wheel(x, side, label):
    y = side*.925
    z = wheel_z
    # Tyre carcass and concentric tread/sidewall grooves.
    torus(label + " | performance tyre", (x,y,z), .355, .105, rubber, 'Y', 72, 16)
    for yy in (-.064,-.034,0,.034,.064):
        torus(label + " | circumferential tread sipe", (x,y+yy,z), .447, .004, rubber_detail if yy in (-.064,.064) else rubber, 'Y', 64, 8)
    for sidewall in (-1,1):
        torus(label + " | sidewall bead", (x,y+sidewall*.094,z), .355, .009, rubber_detail, 'Y', 64, 8)
    # Brake disc and visible caliper sit behind the rim.
    cylinder(label + " | carbon ceramic brake disc", (x,y+side*.048,z), .292, .045, rotor_mat, 'Y', 64)
    for k in range(12):
        a = 2*math.pi*k/12
        xx, zz = x+.246*math.cos(a), z+.246*math.sin(a)
        cylinder(label + " | rotor drill", (xx,y+side*.076,zz), .009, .005, black, 'Y', 12)
    cal = cube(label + " | brake caliper", (x-.19,y+side*.083,z+.02), (.11,.075,.27), paint_dark, .035)
    # Bronze rim barrel and polished lip.
    torus(label + " | bronze wheel rim", (x,y+side*.099,z), .292, .023, bronze, 'Y', 72, 12)
    torus(label + " | polished outer lip", (x,y+side*.111,z), .326, .012, bronze_light, 'Y', 72, 10)
    # Five gently curved spokes, characteristic cloverleaf / teledial pattern.
    face_y = y+side*.122
    for k in range(5):
        a = 2*math.pi*k/5 + .15
        p0 = (x+.073*math.cos(a-.08), face_y, z+.073*math.sin(a-.08))
        p1 = (x+.18*math.cos(a), face_y, z+.18*math.sin(a))
        p2 = (x+.287*math.cos(a+.12), face_y, z+.287*math.sin(a+.12))
        curve(label + " | forged five-spoke", [p0,p1,p2], .026, bronze_light)
    cylinder(label + " | centre hub", (x,face_y,z), .087, .035, bronze, 'Y', 48)
    cylinder(label + " | Alfa centre medallion", (x,face_y+side*.021,z), .052, .008, steel, 'Y', 40)
    for k in range(5):
        a=2*math.pi*k/5
        uv_sphere(label + " | wheel bolt", (x+.067*math.cos(a),face_y+side*.027,z+.067*math.sin(a)), (.012,.008,.012), steel, 12, 8)
    # Stylized tyre lettering on outer face, represented by tiny raised marks.
    for k in range(8):
        a=2*math.pi*k/8
        uv_sphere(label + " | sidewall emboss", (x+.39*math.cos(a), y+side*.103, z+.39*math.sin(a)), (.019,.006,.006), rubber_detail, 12, 8)

for wx, label in ((-1.42,"Front wheel left"),(-1.42,"Front wheel right"),(1.42,"Rear wheel left"),(1.42,"Rear wheel right")):
    # Name convention from viewer's side: negative Y is left, positive Y right.
    side = -1 if label.endswith("left") else 1
    make_wheel(wx,side,label)

# ---------- front fascia, headlamps and Alfa scudetto ----------
# Broad, dark lower intake.
panel("Front lower intake", [(-2.56,-.78,.78),(-2.56,.78,.78),(-2.56,.67,.57),(-2.56,-.67,.57)], black, .012, .02)
# Triangular central scudetto, outline and horizontal floating vanes.
tri = [(-2.57,-.315,.83),(-2.57,.315,.83),(-2.57,0,.515)]
panel("Scudetto | recessed opening", tri, front_grille, .018, .008)
curve("Scudetto | bright outline", [tri[0],tri[1],tri[2]], .018, steel, True)
for i in range(5):
    z=.78-i*.045
    half=.24*(1-(.78-z)/.29)
    if half > .035:
        curve("Scudetto | horizontal grille bar", [(-2.59,-half,z),(-2.59,0,z-.012),(-2.59,half,z)], .008, steel)
# Side air curtain openings and two signature blade-shaped lamp housings.
for s in (-1,1):
    uv_sphere("Front intake | side void", (-2.56,s*.52,.685), (.025,.225,.12), black)
    # Tapered dark headlamp capsule, with a bright vertical signature and two cross-bars.
    uv_sphere("Front lamp | smoked housing", (-2.57,s*.615,.775), (.035,.145,.235), black)
    curve("Front lamp | vertical LED blade", [(-2.59,s*.68,.59),(-2.59,s*.70,.70),(-2.59,s*.69,.86),(-2.59,s*.64,.96)], .012, white_led)
    for z in (.68,.77,.86):
        curve("Front lamp | horizontal LED", [(-2.592,s*.72,z),(-2.592,s*.60,z)], .009, white_led)
# Splitter lip and canards.
curve("Front carbon splitter", [(-2.57,-.99,.36),(-2.59,-.68,.33),(-2.60,0,.32),(-2.59,.68,.33),(-2.57,.99,.36)], .045, carbon)
for s in (-1,1):
    panel("Front aero canard", [(-2.52,s*.88,.43),(-2.25,s*.99,.40),(-2.36,s*.93,.33)], carbon, .02, .008)

# ---------- rear fascia, lamps, exhaust and diffuser ----------
# Rear dark crossbar and round LED lamps.
panel("Rear black aero lamp bridge", [(2.55,-.83,.84),(2.55,.83,.84),(2.55,.80,.72),(2.55,-.80,.72)], carbon, .018, .016)
for s in (-1,1):
    torus("Rear | circular LED bezel", (2.56,s*.66,.775), .126, .022, paint_dark, 'X', 56, 10)
    torus("Rear | illuminated ring", (2.58,s*.66,.775), .101, .013, red_lens, 'X', 56, 10)
    curve("Rear | slim brake light", [(2.575,s*.16,.85),(2.575,s*.42,.85),(2.575,s*.61,.85)], .012, red_lens)
# Diffuser main plane and fins.
cube("Rear diffuser | carbon tray", (2.26,0,.34), (.46,1.45,.10), carbon, .055)
for yy in (-.62,-.38,-.15,.15,.38,.62):
    panel("Rear diffuser | vertical strake", [(2.05,yy,.39),(2.48,yy,.39),(2.42,yy,.20),(2.14,yy,.23)], carbon, .012, .01)
# Four round exhausts, paired under the central tail.
for yy in (-.30,-.10,.10,.30):
    cylinder("Quad exhaust | titanium tip", (2.49,yy,.49), .064, .17, steel, 'X', 40)
    cylinder("Quad exhaust | dark inner bore", (2.585,yy,.49), .044, .012, black, 'X', 36)
    torus("Quad exhaust | rolled lip", (2.596,yy,.49), .052, .009, bronze_light, 'X', 40, 8)
# Subtle active rear spoiler edge.
curve("Integrated rear ducktail", [(2.17,-.78,.90),(2.33,-.48,.95),(2.36,0,.96),(2.33,.48,.95),(2.17,.78,.90)], .032, carbon)

# ---------- side sculpting, intakes, seams, details ----------
for s in (-1,1):
    # Deep black side intake in front of the rear wheel; sculpted surround and louvres.
    uv_sphere("Side | rear brake-cooling intake", (.77,s*.883,.82), (.37,.035,.19), carbon)
    uv_sphere("Side | intake shadow", (.80,s*.912,.82), (.28,.018,.13), black)
    for i in range(3):
        z=.76+i*.055
        curve("Side intake | titanium louvre", [(.64,s*.933,z),(.80,s*.936,z+.012),(.94,s*.917,z+.025)], .012, steel)
    curve("Side intake | upper knife edge", [(.47,s*.91,.94),(.73,s*.95,1.00),(1.00,s*.92,.96)], .018, paint)
    # Door perimeter and recessed flush handle.
    curve("Door | precision panel gap", [(-.36,s*.91,.92),(-.23,s*.935,.73),(-.10,s*.945,.55),(.23,s*.95,.48),(.72,s*.94,.49),(1.05,s*.90,.62),(1.08,s*.86,.96)], .006, black)
    uv_sphere("Door | flush handle", (.06,s*.956,.86), (.105,.018,.022), carbon, 24, 12)
    # Hood creases flowing into the front fenders.
    curve("Bonnet | raised shoulder crease", [(-2.30,s*.33,.94),(-1.90,s*.46,1.02),(-1.47,s*.55,1.08),(-.93,s*.60,.96),(-.62,s*.56,.92)], .014, paint_dark)
    curve("Bonnet | specular crease", [(-2.28,s*.35,.945),(-1.82,s*.48,1.025),(-1.42,s*.57,1.095),(-.94,s*.62,.97)], .006, bronze_light)
    # Side mirrors: stem, red aerodynamic pod and dark glass underside.
    curve("Mirror | short stalk", [(-.49,s*.75,1.00),(-.43,s*.88,1.10),(-.38,s*1.00,1.15)], .026, carbon)
    uv_sphere("Mirror | Rosso Alfa shell", (-.34,s*1.01,1.17), (.19,.14,.075), paint)
    uv_sphere("Mirror | reflective glass", (-.315,s*1.125,1.175), (.12,.014,.045), glass, 24, 12)
    # Quadrifoglio badge on the front fender/door shoulder.
    # A small enamel triangular shield with four green leaves and a stem.
    bx, bz = -.93, .91
    panel("Quadrifoglio | enamel shield", [(bx-.105,s*.91,bz-.075),(bx+.105,s*.91,bz-.075),(bx,s*.91,bz+.095)], white, .008, .004)
    for dx,dz in ((-.035,.005),(.035,.005),(-.025,.045),(.025,.045)):
        uv_sphere("Quadrifoglio | leaf", (bx+dx,s*.923,bz+dz), (.025,.008,.022), green, 16, 10)
    curve("Quadrifoglio | stem", [(bx,s*.93,bz-.055),(bx,s*.93,bz-.005)], .006, green)
    # Fender vent behind front wheel and a small metal marker.
    uv_sphere("Front fender | louvre recess", (-1.78,s*.914,.87), (.19,.018,.05), black, 24, 12)
    for j in range(3):
        curve("Front fender | vent slat", [(-1.89,s*.936,.85+j*.018),(-1.70,s*.936,.86+j*.018)], .006, steel)
    uv_sphere("Side marker", (-1.12,s*.94,.79), (.045,.012,.018), white_led, 16, 8)
    # Rear quarter panel character line.
    curve("Rear haunch | upper highlight", [(.86,s*.80,.98),(1.25,s*.92,1.06),(1.58,s*.98,1.11),(1.92,s*.90,1.02)], .012, paint_dark)
    # Fuel / charge flap on rear quarter.
    torus("Fuel flap | fine perimeter", (2.00,s*.87,.93), .112, .006, paint_dark, 'Y', 40, 8)
    # Door sill outlet and small fasteners on the aero skirt.
    for x in (-.7,.55):
        uv_sphere("Aero sill | fastener", (x,s*.925,.385), (.012,.008,.012), steel, 12, 8)

# Side-view door glass frame lower trim and rear engine-deck vents.
for s in (-1,1):
    curve("Window lower bright moulding", [(-.47,s*.704,.99),(-.08,s*.74,.975),(.45,s*.76,.975),(.90,s*.77,.98),(1.13,s*.73,.98)], .012, steel)
    for i in range(5):
        x=1.37+i*.085
        curve("Rear deck | cooling slot", [(x,s*.63,.90),(x+.025,s*.79,.88)], .009, black)

# ---------- front/rear identity details ----------
# Small Alfa roundel on nose (simple enamel circle + clover mark).
torus("Nose | Alfa roundel bezel", (-2.615,0,.91), .067, .009, steel, 'X', 40, 8)
uv_sphere("Nose | enamel centre", (-2.622,0,.91), (.012,.057,.057), front_grille, 24, 12)
# Rear central badge.
torus("Tail | Alfa roundel bezel", (2.55,0,.92), .060, .008, steel, 'X', 40, 8)
uv_sphere("Tail | enamel centre", (2.56,0,.92), (.012,.05,.05), front_grille, 24, 12)

# ---------- studio stage ----------
stage = principled("Studio floor | warm porcelain", (.58,.60,.62), .05, .42)
# large matte floor catches soft contact shadows
cube("Studio floor", (0,0,-.12), (200,200,.18), stage, .01)
world = bpy.data.worlds.new("Soft white studio") if not bpy.data.worlds else bpy.data.worlds[0]
bpy.context.scene.world = world
world.use_nodes = True
world.node_tree.nodes["Background"].inputs["Color"].default_value = (.72,.76,.80,1)
world.node_tree.nodes["Background"].inputs["Strength"].default_value = .32

def area_light(name, loc, power, size, color, target=(0,0,.7), shape='DISK', size_y=None):
    data=bpy.data.lights.new(name, 'AREA')
    data.energy=power
    data.shape=shape
    data.size=size
    if size_y and hasattr(data,'size_y'):
        data.size_y=size_y
    data.color=color
    obj=bpy.data.objects.new(name,data)
    bpy.context.collection.objects.link(obj)
    obj.location=loc
    aim(obj,target)
    return obj

area_light("Key softbox | front-left",(-4.5,-4.0,7.0),1150,5.2,(1.0,.82,.78),shape='RECTANGLE',size_y=3.0)
area_light("Long strip | driver side",(-.5,-5.0,3.6),900,5.0,(.78,.86,1.0),shape='RECTANGLE',size_y=1.0)
area_light("Rim softbox | rear-right",(3.8,3.7,5.0),1450,4.2,(1.0,.34,.26),shape='RECTANGLE',size_y=2.0)
area_light("Top softbox",(0,1.0,7.5),1100,4.5,(1.0,1.0,1.0),shape='RECTANGLE',size_y=3.0)
area_light("Front fill",(-5,2.0,2.5),500,3.0,(.8,.9,1.0),shape='DISK')

# ---------- camera helpers / render setup ----------
def make_camera(name, loc, target, ortho, lens=55):
    data=bpy.data.cameras.new(name)
    data.type='ORTHO'
    data.ortho_scale=ortho
    data.lens=lens
    obj=bpy.data.objects.new(name,data)
    bpy.context.collection.objects.link(obj)
    obj.location=loc
    aim(obj,target)
    return obj

scene=bpy.context.scene
scene.render.engine='CYCLES'
scene.cycles.device='CPU'
scene.cycles.samples=20
scene.cycles.use_denoising=True
scene.render.resolution_x=1280
scene.render.resolution_y=800
scene.render.resolution_percentage=100
scene.render.image_settings.file_format='PNG'
scene.render.film_transparent=False
scene.view_settings.view_transform='AgX'
scene.view_settings.look='AgX - Medium High Contrast'
scene.render.image_settings.color_mode='RGBA'
scene.render.resolution_percentage=100
scene.render.filepath=os.path.join(RENDER_DIR,"alfa_33_front_3q.png")
scene.camera=make_camera("Camera | front three-quarter",(-7.5,-8.2,3.55),(0,0,.78),7.7)

# Save a clean, editable project with a helpful camera and render settings.
blend_path=os.path.join(OUT_DIR,"alfa_romeo_33_stradale.blend")
bpy.ops.wm.save_as_mainfile(filepath=blend_path)

# Render a set of comparison angles. Each view uses the exact same model/materials.
views = [
    ("alfa_33_front_3q.png",(-7.5,-8.2,3.55),(0,0,.78),7.7,1280,800),
    ("alfa_33_front.png",(-9.0,0,2.10),(0,0,.76),6.25,1100,800),
    ("alfa_33_side_left.png",(0,-9.5,2.35),(0,0,.77),6.25,1400,760),
    ("alfa_33_rear_3q.png",(7.4,8.0,3.35),(0,0,.78),7.7,1280,800),
    ("alfa_33_top.png",(0,0,11.0),(0,0,0),6.5,1100,800),
]
for filename, loc, target, ortho, rx, ry in views:
    cam=make_camera("Render camera | "+filename,loc,target,ortho)
    scene.camera=cam
    scene.render.resolution_x=rx
    scene.render.resolution_y=ry
    scene.render.filepath=os.path.join(RENDER_DIR,filename)
    bpy.ops.render.render(write_still=True)

# Keep the hero camera active in the saved project and save final render settings.
scene.camera=make_camera("Camera | hero",(-7.5,-8.2,3.55),(0,0,.78),7.7)
scene.render.resolution_x=1280
scene.render.resolution_y=800
scene.render.filepath=os.path.join(RENDER_DIR,"alfa_33_front_3q.png")
bpy.ops.wm.save_as_mainfile(filepath=blend_path)
print("Saved:",blend_path)
for fn in os.listdir(RENDER_DIR):
    if fn.endswith('.png'):
        print("Render:",os.path.join(RENDER_DIR,fn),os.path.getsize(os.path.join(RENDER_DIR,fn)))
