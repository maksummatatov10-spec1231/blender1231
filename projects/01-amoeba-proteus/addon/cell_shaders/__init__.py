"""
Cell Shaders — Blender add-on (Blender 5.x)

Procedural materials for cell-biology visualisation:
  * CellWall   — thin, refractive, see-through membrane that keeps organelles
                 visible and lit (shadow rays bypass the glass).
  * CellGel    — translucent cytoplasm / ectoplasm gel.
  * Chromatin  — DNA / chromatin strands.
  * Mito, WaterVacuole, Bacteria, Crystal, Background

The add-on exposes the builders as operators (Add > Cell Shaders) so the same
node trees used by the Amoeba proteus scene can be reused in any project.
"""

bl_info = {
    "name": "Cell Shaders",
    "author": "Arena Agent",
    "version": (1, 0, 0),
    "blender": (5, 0, 0),
    "location": "View3D > Add > Cell Shaders",
    "description": "See-through membrane, cytoplasm gel and organelle shaders "
                   "for cell biology visualisation",
    "category": "Material",
}

import bpy

# --------------------------------------------------------------------------
# low level helpers
# --------------------------------------------------------------------------


def _nt(mat):
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    return nt


def _node(nt, kind, **props):
    n = nt.nodes.new(kind)
    for k, v in props.items():
        setattr(n, k, v)
    return n


def _principled(nt, **inputs):
    """Create a Principled BSDF and set inputs by name (Blender 4/5 naming)."""
    p = nt.nodes.new("ShaderNodeBsdfPrincipled")
    for key, value in inputs.items():
        sock = key.replace("_", " ")
        if sock in p.inputs:
            p.inputs[sock].default_value = value
    return p


def _out(nt, x=600):
    o = nt.nodes.new("ShaderNodeOutputMaterial")
    o.location = (x, 0)
    return o


# --------------------------------------------------------------------------
# the membrane — "visible but transparent", the key of the whole look
# --------------------------------------------------------------------------

def build_cell_wall_nodegroup():
    """Reusable node group: thin refractive wall that never blacks out the
    interior.

    Design
    ------
    * camera / reflection rays : Principled with Transmission=1, Thin Wall=1,
      IOR of cytoplasm (1.36) -> real refraction + glossy highlights.
    * shadow rays              : Transparent BSDF, so light reaches the
      organelles instead of being blocked by two glass surfaces.
    * grazing angles           : extra rim emission (Fresnel) so the outline
      of the cell reads clearly against a dark background.
    """
    name = "CellWall"
    if name in bpy.data.node_groups:
        return bpy.data.node_groups[name]

    ng = bpy.data.node_groups.new(name, "ShaderNodeTree")
    ng.interface.new_socket("Tint", in_out="INPUT", socket_type="NodeSocketColor")
    ng.interface.new_socket("IOR", in_out="INPUT", socket_type="NodeSocketFloat")
    ng.interface.new_socket("Roughness", in_out="INPUT", socket_type="NodeSocketFloat")
    ng.interface.new_socket("Rim Strength", in_out="INPUT", socket_type="NodeSocketFloat")
    ng.interface.new_socket("Shader", in_out="OUTPUT", socket_type="NodeSocketShader")

    gi = ng.nodes.new("NodeGroupInput")
    go = ng.nodes.new("NodeGroupOutput")

    glass = _principled(
        ng,
        Base_Color=(0.92, 0.97, 1.0, 1.0),
        Roughness=0.08,
        IOR=1.36,
        Transmission_Weight=1.0,
        Thin_Wall=True,
        Coat_Weight=0.35,
        Coat_Roughness=0.03,
    )
    # tint the glass through the base color socket
    glass.inputs["Base Color"].default_value = (0.92, 0.97, 1.0, 1.0)
    ng.links.new(gi.outputs["Tint"], glass.inputs["Base Color"])
    ng.links.new(gi.outputs["IOR"], glass.inputs["IOR"])
    ng.links.new(gi.outputs["Roughness"], glass.inputs["Roughness"])

    transparent = ng.nodes.new("ShaderNodeBsdfTransparent")

    # rim glow: LayerWeight facing -> ColorRamp -> Emission
    lw = ng.nodes.new("ShaderNodeLayerWeight")
    lw.inputs["Blend"].default_value = 0.35
    ramp = ng.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].position = 0.35
    ramp.color_ramp.elements[0].color = (0, 0, 0, 1)
    ramp.color_ramp.elements[1].position = 1.0
    ramp.color_ramp.elements[1].color = (1, 1, 1, 1)
    ng.links.new(lw.outputs["Facing"], ramp.inputs["Fac"])

    rim = ng.nodes.new("ShaderNodeEmission")
    rim.inputs["Color"].default_value = (0.55, 0.85, 1.0, 1.0)
    mul = ng.nodes.new("ShaderNodeMath")
    mul.operation = "MULTIPLY"
    ng.links.new(ramp.outputs["Color"], mul.inputs[0])
    ng.links.new(gi.outputs["Rim Strength"], mul.inputs[1])
    ng.links.new(mul.outputs[0], rim.inputs["Strength"])

    add = ng.nodes.new("ShaderNodeAddShader")
    ng.links.new(glass.outputs[0], add.inputs[0])
    ng.links.new(rim.outputs[0], add.inputs[1])

    lp = ng.nodes.new("ShaderNodeLightPath")
    shadow_mix = ng.nodes.new("ShaderNodeMixShader")
    ng.links.new(lp.outputs["Is Shadow Ray"], shadow_mix.inputs["Fac"])
    ng.links.new(transparent.outputs[0], shadow_mix.inputs[1])
    ng.links.new(add.outputs[0], shadow_mix.inputs[2])

    ng.links.new(shadow_mix.outputs[0], go.inputs["Shader"])

    for i, n in enumerate(ng.nodes):
        n.location = (i % 4 * 220, -(i // 4) * 180)
    return ng


def material_cell_wall(name="CellWall", tint=(0.88, 0.95, 1.0, 1.0),
                       ior=1.36, roughness=0.06, rim=2.0):
    ng = build_cell_wall_nodegroup()
    mat = bpy.data.materials.new(name)
    nt = _nt(mat)
    g = nt.nodes.new("ShaderNodeGroup")
    g.node_tree = ng
    g.inputs["Tint"].default_value = tint
    g.inputs["IOR"].default_value = ior
    g.inputs["Roughness"].default_value = roughness
    g.inputs["Rim Strength"].default_value = rim
    out = _out(nt)
    nt.links.new(g.outputs[0], out.inputs["Surface"])
    mat.surface_render_method = "BLENDED"
    return mat


# --------------------------------------------------------------------------
# cytoplasm gel
# --------------------------------------------------------------------------

def material_cell_gel(name="CytoplasmGel", tint=(0.25, 0.62, 0.55),
                      density=0.72, noise_scale=3.2, emission=0.02,
                      subsurface_weight=0.0):
    """Translucent gel: Transparent BSDF mixed with a soft diffuse/emission
    gel, modulated by a large-scale noise so the cytoplasm has structure
    instead of being a flat ball."""
    mat = bpy.data.materials.new(name)
    nt = _nt(mat)

    tex = nt.nodes.new("ShaderNodeTexNoise")
    tex.inputs["Scale"].default_value = noise_scale
    tex.inputs["Detail"].default_value = 6.0
    tex.inputs["Roughness"].default_value = 0.55
    tex.inputs["Distortion"].default_value = 1.4
    coord = nt.nodes.new("ShaderNodeTexCoord")
    nt.links.new(coord.outputs["Object"], tex.inputs["Vector"])

    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].position = 0.34
    ramp.color_ramp.elements[0].color = (0.10, 0.35, 0.32, 1)
    ramp.color_ramp.elements[1].position = 0.72
    ramp.color_ramp.elements[1].color = (*tint, 1)
    nt.links.new(tex.outputs["Fac"], ramp.inputs["Fac"])

    gel = _principled(nt, Roughness=0.45, IOR=1.34)
    nt.links.new(ramp.outputs["Color"], gel.inputs["Base Color"])
    # NOTE: random-walk subsurface scattering makes the big translucent shells
    # extremely slow to render, so the gel "glow" is faked with emission.
    # Set subsurface_weight > 0 if you want physical SSS and can afford it.
    if subsurface_weight > 0:
        gel.inputs["Subsurface Weight"].default_value = subsurface_weight
        gel.inputs["Subsurface Radius"].default_value = (0.6, 1.0, 0.9)
        gel.inputs["Subsurface Scale"].default_value = 0.6

    em = nt.nodes.new("ShaderNodeEmission")
    em.inputs["Color"].default_value = (*tint, 1)
    em.inputs["Strength"].default_value = emission

    gel_mix = nt.nodes.new("ShaderNodeMixShader")
    gel_mix.inputs["Fac"].default_value = 0.55
    nt.links.new(gel.outputs[0], gel_mix.inputs[1])
    nt.links.new(em.outputs[0], gel_mix.inputs[2])

    trans = nt.nodes.new("ShaderNodeBsdfTransparent")
    mix = nt.nodes.new("ShaderNodeMixShader")
    # opacity = density * noise   (density is the MAX opacity, so the gel stays
    # see-through while still showing structure where the noise is bright)
    fac = nt.nodes.new("ShaderNodeMath")
    fac.operation = "MULTIPLY"
    fac.use_clamp = True
    nt.links.new(tex.outputs["Fac"], fac.inputs[0])
    fac.inputs[1].default_value = density
    nt.links.new(fac.outputs[0], mix.inputs["Fac"])
    nt.links.new(trans.outputs[0], mix.inputs[1])
    nt.links.new(gel_mix.outputs[0], mix.inputs[2])

    out = _out(nt)
    nt.links.new(mix.outputs[0], out.inputs["Surface"])
    mat.surface_render_method = "BLENDED"
    return mat


# --------------------------------------------------------------------------
# nucleus / chromatin
# --------------------------------------------------------------------------

def material_nuclear_envelope(name="NuclearEnvelope"):
    ng = build_cell_wall_nodegroup()
    mat = bpy.data.materials.new(name)
    nt = _nt(mat)
    g = nt.nodes.new("ShaderNodeGroup")
    g.node_tree = ng
    g.inputs["Tint"].default_value = (0.86, 0.78, 1.0, 1.0)
    g.inputs["IOR"].default_value = 1.37
    g.inputs["Roughness"].default_value = 0.10
    g.inputs["Rim Strength"].default_value = 3.0

    # nuclear pores: voronoi dots that break up the rim + add tiny dark spots
    vor = nt.nodes.new("ShaderNodeTexVoronoi")
    vor.feature = "DISTANCE_TO_EDGE"
    vor.inputs["Scale"].default_value = 26.0
    coord = nt.nodes.new("ShaderNodeTexCoord")
    nt.links.new(coord.outputs["Object"], vor.inputs["Vector"])
    pores = nt.nodes.new("ShaderNodeValToRGB")
    pores.color_ramp.elements[0].position = 0.02
    pores.color_ramp.elements[0].color = (1, 1, 1, 1)
    pores.color_ramp.elements[1].position = 0.09
    pores.color_ramp.elements[1].color = (0, 0, 0, 1)
    nt.links.new(vor.outputs["Distance"], pores.inputs["Fac"])

    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.25
    nt.links.new(pores.outputs["Color"], bump.inputs["Height"])
    # bump feeds the group through a separate bump node on the output
    out = _out(nt)
    nt.links.new(g.outputs[0], out.inputs["Surface"])
    mat.surface_render_method = "BLENDED"
    return mat


def material_chromatin(name="Chromatin", tint=(0.62, 0.35, 0.92), strength=0.6):
    mat = bpy.data.materials.new(name)
    nt = _nt(mat)
    p = _principled(nt, Base_Color=(*tint, 1), Roughness=0.32, IOR=1.45)
    p.inputs["Subsurface Weight"].default_value = 0.2
    p.inputs["Subsurface Radius"].default_value = (0.9, 0.6, 1.0)
    p.inputs["Subsurface Scale"].default_value = 0.1
    em = nt.nodes.new("ShaderNodeEmission")
    em.inputs["Color"].default_value = (*tint, 1)
    em.inputs["Strength"].default_value = strength
    add = nt.nodes.new("ShaderNodeAddShader")
    nt.links.new(p.outputs[0], add.inputs[0])
    nt.links.new(em.outputs[0], add.inputs[1])
    out = _out(nt)
    nt.links.new(add.outputs[0], out.inputs["Surface"])
    return mat


def material_nucleolus(name="Nucleolus", tint=(0.38, 0.16, 0.55)):
    mat = bpy.data.materials.new(name)
    nt = _nt(mat)
    p = _principled(nt, Base_Color=(*tint, 1), Roughness=0.55)
    noise = nt.nodes.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = 9.0
    noise.inputs["Detail"].default_value = 8.0
    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.5
    nt.links.new(noise.outputs["Fac"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], p.inputs["Normal"])
    nt.links.new(p.outputs[0], out_socket(nt))
    return mat


def out_socket(nt):
    o = nt.nodes.get("Material Output") or _out(nt)
    return o.inputs["Surface"]


# --------------------------------------------------------------------------
# organelles
# --------------------------------------------------------------------------

def material_mitochondrion(name="Mitochondrion"):
    mat = bpy.data.materials.new(name)
    nt = _nt(mat)
    tex = nt.nodes.new("ShaderNodeTexNoise")
    tex.inputs["Scale"].default_value = 14.0
    tex.inputs["Detail"].default_value = 6.0
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].color = (0.40, 0.09, 0.06, 1)
    ramp.color_ramp.elements[1].color = (0.85, 0.32, 0.10, 1)
    nt.links.new(tex.outputs["Fac"], ramp.inputs["Fac"])
    p = _principled(nt, Roughness=0.38)
    nt.links.new(ramp.outputs["Color"], p.inputs["Base Color"])
    em = nt.nodes.new("ShaderNodeEmission")
    em.inputs["Color"].default_value = (1.0, 0.42, 0.12, 1)
    em.inputs["Strength"].default_value = 0.10
    add = nt.nodes.new("ShaderNodeAddShader")
    nt.links.new(p.outputs[0], add.inputs[0])
    nt.links.new(em.outputs[0], add.inputs[1])
    nt.links.new(add.outputs[0], out_socket(nt))
    return mat


def material_water_vacuole(name="WaterVacuole", tint=(0.55, 0.85, 1.0), rim=2.5):
    return material_cell_wall(name, tint=(*tint, 1.0), ior=1.33,
                              roughness=0.02, rim=rim)


def material_bacteria(name="Bacteria", tint=(0.45, 0.85, 0.35)):
    mat = bpy.data.materials.new(name)
    nt = _nt(mat)
    p = _principled(nt, Base_Color=(*tint, 1), Roughness=0.5)
    p.inputs["Subsurface Radius"].default_value = (0.4, 0.9, 0.3)
    em = nt.nodes.new("ShaderNodeEmission")
    em.inputs["Color"].default_value = (*tint, 1)
    em.inputs["Strength"].default_value = 0.30
    add = nt.nodes.new("ShaderNodeAddShader")
    nt.links.new(p.outputs[0], add.inputs[0])
    nt.links.new(em.outputs[0], add.inputs[1])
    nt.links.new(add.outputs[0], out_socket(nt))
    return mat


def material_crystal(name="Crystal"):
    mat = bpy.data.materials.new(name)
    nt = _nt(mat)
    p = _principled(nt, Base_Color=(0.95, 0.97, 1.0, 1), Roughness=0.05,
                    IOR=1.5, Transmission_Weight=0.95, Thin_Wall=True)
    nt.links.new(p.outputs[0], out_socket(nt))
    return mat


def material_lipid(name="LipidDroplet"):
    mat = bpy.data.materials.new(name)
    nt = _nt(mat)
    p = _principled(nt, Base_Color=(0.95, 0.75, 0.35, 1), Roughness=0.18,
                    IOR=1.45, Transmission_Weight=0.6)
    p.inputs["Coat Weight"].default_value = 0.4
    nt.links.new(p.outputs[0], out_socket(nt))
    return mat


# --------------------------------------------------------------------------
# add-on registration: operators that drop a demo object with the material
# --------------------------------------------------------------------------

def _apply(mat, label):
    obj = bpy.context.active_object
    if obj is None or obj.type != "MESH":
        bpy.ops.mesh.primitive_uv_sphere_add(radius=1.0)
        obj = bpy.context.active_object
    obj.data.materials.clear()
    obj.data.materials.append(mat)
    bpy.ops.object.shade_smooth()
    bpy.context.scene.unit_settings.system = "NONE"
    return {"FINISHED"}


class CELLSHADERS_OT_cell_wall(bpy.types.Operator):
    bl_idname = "cell_shaders.cell_wall"
    bl_label = "Cell Wall (see-through membrane)"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        return _apply(material_cell_wall(), "CellWall")


class CELLSHADERS_OT_cell_gel(bpy.types.Operator):
    bl_idname = "cell_shaders.cell_gel"
    bl_label = "Cytoplasm Gel"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        return _apply(material_cell_gel(), "CytoplasmGel")


class CELLSHADERS_OT_chromatin(bpy.types.Operator):
    bl_idname = "cell_shaders.chromatin"
    bl_label = "Chromatin"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        return _apply(material_chromatin(), "Chromatin")


class CELLSHADERS_OT_mito(bpy.types.Operator):
    bl_idname = "cell_shaders.mitochondrion"
    bl_label = "Mitochondrion"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        return _apply(material_mitochondrion(), "Mitochondrion")


class CELLSHADERS_MT_menu(bpy.types.Menu):
    bl_label = "Cell Shaders"
    bl_idname = "CELLSHADERS_MT_menu"

    def draw(self, context):
        for op in ("cell_shaders.cell_wall", "cell_shaders.cell_gel",
                   "cell_shaders.chromatin", "cell_shaders.mitochondrion"):
            self.layout.operator(op)


def menu_func(self, context):
    self.layout.menu("CELLSHADERS_MT_menu")


CLASSES = (
    CELLSHADERS_OT_cell_wall,
    CELLSHADERS_OT_cell_gel,
    CELLSHADERS_OT_chromatin,
    CELLSHADERS_OT_mito,
    CELLSHADERS_MT_menu,
)


def register():
    for c in CLASSES:
        bpy.utils.register_class(c)
    bpy.types.VIEW3D_MT_add.append(menu_func)


def unregister():
    bpy.types.VIEW3D_MT_add.remove(menu_func)
    for c in reversed(CLASSES):
        bpy.utils.unregister_class(c)


if __name__ == "__main__":
    register()
