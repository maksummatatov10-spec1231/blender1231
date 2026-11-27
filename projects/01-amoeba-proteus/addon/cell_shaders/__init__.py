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

def material_mitochondrion(name="Mitochondrion", tint=(0.72, 0.58, 0.45)):
    mat = bpy.data.materials.new(name)
    nt = _nt(mat)
    tex = nt.nodes.new("ShaderNodeTexNoise")
    tex.inputs["Scale"].default_value = 26.0
    tex.inputs["Detail"].default_value = 8.0
    tex.inputs["Roughness"].default_value = 0.65
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].color = (tint[0] * 0.45, tint[1] * 0.45, tint[2] * 0.5, 1)
    ramp.color_ramp.elements[1].color = (*tint, 1)
    nt.links.new(tex.outputs["Fac"], ramp.inputs["Fac"])
    p = _principled(nt, Roughness=0.55)
    nt.links.new(ramp.outputs["Color"], p.inputs["Base Color"])
    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.55
    bump.inputs["Distance"].default_value = 0.05
    nt.links.new(tex.outputs["Fac"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], p.inputs["Normal"])
    em = nt.nodes.new("ShaderNodeEmission")
    em.inputs["Color"].default_value = (*tint, 1)
    em.inputs["Strength"].default_value = 0.05
    add = nt.nodes.new("ShaderNodeAddShader")
    nt.links.new(p.outputs[0], add.inputs[0])
    nt.links.new(em.outputs[0], add.inputs[1])
    nt.links.new(add.outputs[0], out_socket(nt))
    return mat


def material_water_vacuole(name="WaterVacuole", tint=(0.55, 0.85, 1.0), rim=2.5):
    return material_clear_sac(name, tint=tint, rim=rim)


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
# microscopy look (light-microscope reference photos, not "glass sculpture")
# --------------------------------------------------------------------------

def material_cytoplasm(name="Cytoplasm", tint=(0.62, 0.70, 0.72),
                       absorption=9.0, density=1.0, scale=3.0,
                       roughness=0.42, emission=0.035):
    """Bulk cytoplasm seen under a light microscope.

    Instead of a refracting shell this uses *volume absorption*: light travels
    through the cell and is gradually tinted by the cytoplasm, exactly like a
    real wet mount. A Principled surface adds the soft waxy sheen of the
    cytoplasm surface; a Density multiplier lets the outer ectoplasm stay
    clearer than the inner endoplasm.
    """
    mat = bpy.data.materials.new(name)
    nt = _nt(mat)

    coord = nt.nodes.new("ShaderNodeTexCoord")

    # large scale texture that breaks the absorption up (organelle-rich zones)
    tex = nt.nodes.new("ShaderNodeTexNoise")
    tex.inputs["Scale"].default_value = scale
    tex.inputs["Detail"].default_value = 6.0
    tex.inputs["Roughness"].default_value = 0.6
    nt.links.new(coord.outputs["Object"], tex.inputs["Vector"])

    dens = nt.nodes.new("ShaderNodeMapRange")
    dens.inputs["From Min"].default_value = 0.30
    dens.inputs["From Max"].default_value = 0.72
    dens.inputs["To Min"].default_value = density * 0.55
    dens.inputs["To Max"].default_value = density * 1.25
    nt.links.new(tex.outputs["Fac"], dens.inputs["Value"])

    absorb = nt.nodes.new("ShaderNodeVolumeAbsorption")
    absorb.inputs["Color"].default_value = (*tint, 1)
    mul = nt.nodes.new("ShaderNodeMath")
    mul.operation = "MULTIPLY"
    nt.links.new(dens.outputs["Result"], mul.inputs[0])
    mul.inputs[1].default_value = absorption
    nt.links.new(mul.outputs[0], absorb.inputs["Density"])

    # a little scattering gives the milky, slightly hazy look of cytoplasm
    scat = nt.nodes.new("ShaderNodeVolumeScatter")
    scat.inputs["Color"].default_value = (0.92, 0.96, 0.98, 1)
    scat.inputs["Anisotropy"].default_value = 0.15
    sdens = nt.nodes.new("ShaderNodeMath")
    sdens.operation = "MULTIPLY"
    nt.links.new(dens.outputs["Result"], sdens.inputs[0])
    sdens.inputs[1].default_value = absorption * 0.02
    nt.links.new(sdens.outputs[0], scat.inputs["Density"])

    vol = nt.nodes.new("ShaderNodeAddShader")
    nt.links.new(absorb.outputs[0], vol.inputs[0])
    nt.links.new(scat.outputs[0], vol.inputs[1])

    surf = _principled(nt, Roughness=roughness, IOR=1.36)
    surf.inputs["Base Color"].default_value = (*tint, 1)
    surf.inputs["Specular IOR Level"].default_value = 0.45
    surf.inputs["Coat Weight"].default_value = 0.3
    surf.inputs["Coat Roughness"].default_value = 0.22
    em = nt.nodes.new("ShaderNodeEmission")
    em.inputs["Color"].default_value = (0.85, 0.93, 0.95, 1)
    em.inputs["Strength"].default_value = emission
    s_add = nt.nodes.new("ShaderNodeAddShader")
    nt.links.new(surf.outputs[0], s_add.inputs[0])
    nt.links.new(em.outputs[0], s_add.inputs[1])

    # The surface itself is glass-clear: only grazing angles pick up the waxy
    # sheen, the rest is like looking through a wet cover slip. Everything
    # inside the cell is therefore visible.
    trans = nt.nodes.new("ShaderNodeBsdfTransparent")
    lw = nt.nodes.new("ShaderNodeLayerWeight")
    lw.inputs["Blend"].default_value = 0.30
    fres = nt.nodes.new("ShaderNodeMapRange")
    fres.inputs["From Min"].default_value = 0.55
    fres.inputs["From Max"].default_value = 1.0
    fres.inputs["To Min"].default_value = 0.02
    fres.inputs["To Max"].default_value = 0.85
    nt.links.new(lw.outputs["Facing"], fres.inputs["Value"])

    clear = nt.nodes.new("ShaderNodeMixShader")
    nt.links.new(fres.outputs["Result"], clear.inputs["Fac"])
    nt.links.new(trans.outputs[0], clear.inputs[1])
    nt.links.new(s_add.outputs[0], clear.inputs[2])

    out = _out(nt)
    nt.links.new(clear.outputs[0], out.inputs["Surface"])
    nt.links.new(vol.outputs[0], out.inputs["Volume"])
    return mat


def material_granular_bulk(name="GranularBulk", tint=(0.80, 0.86, 0.88),
                           grain_scale=190.0, bump=0.85, roughness=0.55,
                           emission=0.05):
    """Grainy cell content: thousands of tiny vesicles and ribosomes read as a
    rough, granular surface under the microscope. Pure shading detail - no
    extra geometry, so it is cheap."""
    mat = bpy.data.materials.new(name)
    nt = _nt(mat)
    coord = nt.nodes.new("ShaderNodeTexCoord")

    vor = nt.nodes.new("ShaderNodeTexVoronoi")
    vor.feature = "F1"
    vor.inputs["Scale"].default_value = grain_scale
    vor.inputs["Randomness"].default_value = 1.0
    nt.links.new(coord.outputs["Object"], vor.inputs["Vector"])

    nrm = nt.nodes.new("ShaderNodeTexNoise")
    nrm.inputs["Scale"].default_value = grain_scale * 0.35
    nrm.inputs["Detail"].default_value = 4.0
    nt.links.new(coord.outputs["Object"], nrm.inputs["Vector"])

    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].position = 0.05
    ramp.color_ramp.elements[0].color = (0.55, 0.62, 0.64, 1)
    ramp.color_ramp.elements[1].position = 0.55
    ramp.color_ramp.elements[1].color = (*tint, 1)
    nt.links.new(vor.outputs["Distance"], ramp.inputs["Fac"])

    p = _principled(nt, Roughness=roughness, IOR=1.36)
    p.inputs["Specular IOR Level"].default_value = 0.5
    nt.links.new(ramp.outputs["Color"], p.inputs["Base Color"])

    bmp = nt.nodes.new("ShaderNodeBump")
    bmp.inputs["Strength"].default_value = bump
    bmp.inputs["Distance"].default_value = 0.02
    hsum = nt.nodes.new("ShaderNodeMath")
    hsum.operation = "MULTIPLY_ADD"
    nt.links.new(vor.outputs["Distance"], hsum.inputs[0])
    hsum.inputs[1].default_value = 1.0
    nt.links.new(nrm.outputs["Fac"], hsum.inputs[2])
    nt.links.new(hsum.outputs[0], bmp.inputs["Height"])
    nt.links.new(bmp.outputs["Normal"], p.inputs["Normal"])

    em = nt.nodes.new("ShaderNodeEmission")
    em.inputs["Color"].default_value = (*tint, 1)
    em.inputs["Strength"].default_value = emission
    add = nt.nodes.new("ShaderNodeAddShader")
    nt.links.new(p.outputs[0], add.inputs[0])
    nt.links.new(em.outputs[0], add.inputs[1])
    nt.links.new(add.outputs[0], out_socket(nt))
    return mat


def material_food_vacuole(name="FoodVacuole", tint=(0.20, 0.34, 0.06),
                          rim=(0.46, 0.64, 0.22), emission=0.0):
    """Digestion vacuole: a dense olive-green sac with mottled, partly digested
    content and a darker wall. Deliberately simple and opaque — an opaque dark
    green body reads correctly at any distance, unlike a translucent one that
    washes out under the key light."""
    mat = bpy.data.materials.new(name)
    nt = _nt(mat)
    coord = nt.nodes.new("ShaderNodeTexCoord")

    vor = nt.nodes.new("ShaderNodeTexVoronoi")
    vor.feature = "SMOOTH_F1"
    vor.inputs["Scale"].default_value = 9.0
    nt.links.new(coord.outputs["Object"], vor.inputs["Vector"])

    noise = nt.nodes.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = 4.0
    noise.inputs["Detail"].default_value = 6.0
    nt.links.new(coord.outputs["Object"], noise.inputs["Vector"])

    mix = nt.nodes.new("ShaderNodeMix")
    mix.data_type = "FLOAT"
    mix.inputs[0].default_value = 0.5
    nt.links.new(vor.outputs["Distance"], mix.inputs[2])
    nt.links.new(noise.outputs["Fac"], mix.inputs[3])

    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.interpolation = "EASE"
    e0 = ramp.color_ramp.elements[0]
    e0.position = 0.05
    e0.color = (tint[0] * 0.25, tint[1] * 0.28, tint[2] * 0.25, 1)
    e1 = ramp.color_ramp.elements[1]
    e1.position = 0.95
    e1.color = (min(1, tint[0] * 3.2), min(1, tint[1] * 3.0),
                min(1, tint[2] * 2.2), 1)
    mid = ramp.color_ramp.elements.new(0.55)
    mid.color = (*tint, 1)
    mid2 = ramp.color_ramp.elements.new(0.28)
    mid2.color = (tint[0] * 0.6, tint[1] * 0.65, tint[2] * 0.5, 1)
    nt.links.new(mix.outputs[0], ramp.inputs["Fac"])

    p = _principled(nt, Roughness=1.0, IOR=1.38)
    p.inputs["Specular IOR Level"].default_value = 0.0
    p.inputs["Coat Weight"].default_value = 0.0
    nt.links.new(ramp.outputs["Color"], p.inputs["Base Color"])

    # darkening at the silhouette: the vacuole wall absorbs light
    lw = nt.nodes.new("ShaderNodeLayerWeight")
    lw.inputs["Blend"].default_value = 0.45
    wall = nt.nodes.new("ShaderNodeMapRange")
    wall.inputs["From Min"].default_value = 0.70
    wall.inputs["From Max"].default_value = 1.0
    wall.inputs["To Min"].default_value = 0.0
    wall.inputs["To Max"].default_value = 0.85
    wall.clamp = True
    nt.links.new(lw.outputs["Facing"], wall.inputs["Value"])
    dark_em = nt.nodes.new("ShaderNodeEmission")
    dark_em.inputs["Color"].default_value = (0.02, 0.04, 0.01, 1)
    dark_em.inputs["Strength"].default_value = 1.0
    wall_mix = nt.nodes.new("ShaderNodeMixShader")
    nt.links.new(wall.outputs["Result"], wall_mix.inputs["Fac"])

    bmp = nt.nodes.new("ShaderNodeBump")
    bmp.inputs["Strength"].default_value = 0.40
    bmp.inputs["Distance"].default_value = 0.02
    nt.links.new(vor.outputs["Distance"], bmp.inputs["Height"])
    nt.links.new(bmp.outputs["Normal"], p.inputs["Normal"])

    nt.links.new(p.outputs[0], wall_mix.inputs[1])
    nt.links.new(dark_em.outputs[0], wall_mix.inputs[2])
    if emission > 0:
        em = nt.nodes.new("ShaderNodeEmission")
        em.inputs["Color"].default_value = (*rim, 1)
        em.inputs["Strength"].default_value = emission
        add = nt.nodes.new("ShaderNodeAddShader")
        nt.links.new(wall_mix.outputs[0], add.inputs[0])
        nt.links.new(em.outputs[0], add.inputs[1])
        nt.links.new(add.outputs[0], out_socket(nt))
    else:
        nt.links.new(wall_mix.outputs[0], out_socket(nt))
    return mat


def material_nucleus_dark(name="NucleusDark", tint=(0.055, 0.070, 0.095),
                          rim=(0.46, 0.52, 0.62), chromatin=0.35):
    """Nucleus as it reads under bright-field illumination: a dark, dense
    lens-shaped body, faintly mottled by chromatin, with a thin refracting
    edge where the envelope curves away from the camera."""
    mat = bpy.data.materials.new(name)
    nt = _nt(mat)
    coord = nt.nodes.new("ShaderNodeTexCoord")

    # soft chromatin mottling (very low amplitude: the nucleus stays dense)
    noise = nt.nodes.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = 26.0
    noise.inputs["Detail"].default_value = 6.0
    noise.inputs["Roughness"].default_value = 0.62
    nt.links.new(coord.outputs["Object"], noise.inputs["Vector"])

    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.interpolation = "EASE"
    ramp.color_ramp.elements[0].position = 0.30
    ramp.color_ramp.elements[0].color = (tint[0] * 0.40, tint[1] * 0.40,
                                         tint[2] * 0.45, 1)
    ramp.color_ramp.elements[1].position = 0.80
    ramp.color_ramp.elements[1].color = (tint[0] * (1 + chromatin),
                                         tint[1] * (1 + chromatin),
                                         tint[2] * (1 + chromatin), 1)
    nt.links.new(noise.outputs["Fac"], ramp.inputs["Fac"])

    p = _principled(nt, Roughness=0.85, IOR=1.40)
    p.inputs["Specular IOR Level"].default_value = 0.0
    p.inputs["Coat Weight"].default_value = 0.0
    nt.links.new(ramp.outputs["Color"], p.inputs["Base Color"])

    bmp = nt.nodes.new("ShaderNodeBump")
    bmp.inputs["Strength"].default_value = 0.15
    bmp.inputs["Distance"].default_value = 0.01
    nt.links.new(noise.outputs["Fac"], bmp.inputs["Height"])
    nt.links.new(bmp.outputs["Normal"], p.inputs["Normal"])

    # thin bright edge: only the very last few percent of facing angles
    lw = nt.nodes.new("ShaderNodeLayerWeight")
    lw.inputs["Blend"].default_value = 0.5
    edge = nt.nodes.new("ShaderNodeMapRange")
    edge.inputs["From Min"].default_value = 0.90
    edge.inputs["From Max"].default_value = 0.985
    edge.inputs["To Min"].default_value = 0.0
    edge.inputs["To Max"].default_value = 0.9
    edge.clamp = True
    nt.links.new(lw.outputs["Facing"], edge.inputs["Value"])

    em = nt.nodes.new("ShaderNodeEmission")
    em.inputs["Color"].default_value = (*rim, 1)
    em.inputs["Strength"].default_value = 1.0
    ring = nt.nodes.new("ShaderNodeMixShader")
    nt.links.new(edge.outputs["Result"], ring.inputs["Fac"])
    nt.links.new(p.outputs[0], ring.inputs[1])
    nt.links.new(em.outputs[0], ring.inputs[2])
    nt.links.new(ring.outputs[0], out_socket(nt))
    return mat


def material_amoeba_body(name="AmoebaBody", tint=(0.72, 0.78, 0.80),
                         absorb_tint=(0.55, 0.68, 0.70), absorption=0.0,
                         grain_scale=42.0, granulation=1.0,
                         hyaline=0.10, rim=0.6, emission=0.06,
                         radial_attr="radial"):
    """Body of a flattened *Amoeba proteus* under a light microscope.

    The key: the cell is not an opaque object, it is a bag of translucent
    protoplasm. So

      * the surface is a *mix of Transparent and a soft granular diffuse*,
        driven by a fine Voronoi pattern -> individual granules are visible
        everywhere and the cell looks grainy but see-through;
      * the `radial` vertex attribute (0 at the centre, 1 at the edge) makes the
        outer band clearer — the hyaline ectoplasm — and keeps the middle
        dense, exactly as in the reference photo;
      * real volume absorption inside tint the transmitted light.
    """
    mat = bpy.data.materials.new(name)
    nt = _nt(mat)
    coord = nt.nodes.new("ShaderNodeTexCoord")

    # ---- fine granulation ------------------------------------------------
    vor = nt.nodes.new("ShaderNodeTexVoronoi")
    vor.feature = "F1"
    vor.inputs["Scale"].default_value = grain_scale
    nt.links.new(coord.outputs["Object"], vor.inputs["Vector"])

    # a second, coarser pattern -> organelle-sized clumps
    vor2 = nt.nodes.new("ShaderNodeTexVoronoi")
    vor2.feature = "SMOOTH_F1"
    vor2.inputs["Scale"].default_value = grain_scale * 0.22
    nt.links.new(coord.outputs["Object"], vor2.inputs["Vector"])

    mix = nt.nodes.new("ShaderNodeMix")
    mix.data_type = "FLOAT"
    mix.inputs[0].default_value = 0.42
    nt.links.new(vor.outputs["Distance"], mix.inputs[2])
    nt.links.new(vor2.outputs["Distance"], mix.inputs[3])

    # Voronoi distance only spans ~0.15..0.55, so stretch it to full contrast,
    # otherwise the granules wash out into a flat grey.
    stretch = nt.nodes.new("ShaderNodeMapRange")
    stretch.inputs["From Min"].default_value = 0.16
    stretch.inputs["From Max"].default_value = 0.58
    stretch.inputs["To Min"].default_value = 0.0
    stretch.inputs["To Max"].default_value = 1.0
    stretch.clamp = True
    nt.links.new(mix.outputs[0], stretch.inputs["Value"])

    # ---- radial attribute: hyaline rim -----------------------------------
    attr = nt.nodes.new("ShaderNodeAttribute")
    attr.attribute_name = radial_attr

    edge = nt.nodes.new("ShaderNodeMapRange")
    edge.inputs["From Min"].default_value = 0.88
    edge.inputs["From Max"].default_value = 1.0
    edge.inputs["To Min"].default_value = 0.0
    edge.inputs["To Max"].default_value = 1.0
    nt.links.new(attr.outputs["Fac"], edge.inputs["Value"])
    # edge = 0 in the middle, 1 at the rim

    dens = nt.nodes.new("ShaderNodeMath")   # granulation fades out at the rim
    dens.operation = "MULTIPLY_ADD"
    nt.links.new(edge.outputs["Result"], dens.inputs[0])
    dens.inputs[1].default_value = -1.0     # -edge
    dens.inputs[2].default_value = 1.0
    gran = nt.nodes.new("ShaderNodeMath")
    gran.operation = "MULTIPLY"
    nt.links.new(dens.outputs[0], gran.inputs[0])
    gran.inputs[1].default_value = granulation

    # ---- granule colour --------------------------------------------------
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.interpolation = "EASE"
    ramp.color_ramp.elements[0].position = 0.05
    ramp.color_ramp.elements[0].color = (0.98, 0.99, 0.99, 1)  # bright granule
    ramp.color_ramp.elements[1].position = 0.42
    ramp.color_ramp.elements[1].color = (*tint, 1)
    dark = ramp.color_ramp.elements.new(0.78)
    dark.color = (tint[0] * 0.62, tint[1] * 0.62, tint[2] * 0.62, 1)
    nt.links.new(stretch.outputs["Result"], ramp.inputs["Fac"])

    body_bsdf = _principled(nt, Roughness=0.62, IOR=1.35)
    body_bsdf.inputs["Specular IOR Level"].default_value = 0.20
    body_bsdf.inputs["Subsurface Weight"].default_value = 0.0
    if granulation > 0:
        # shader-level grain (cheap, used when there are no GN granules)
        nt.links.new(ramp.outputs["Color"], body_bsdf.inputs["Base Color"])
    else:
        # flat tint: the grain comes from real instanced granules instead
        flat = nt.nodes.new("ShaderNodeRGB")
        flat.outputs[0].default_value = (*tint, 1)
        flat.location = (-200, 240)
        nt.links.new(flat.outputs[0], body_bsdf.inputs["Base Color"])

    bump = nt.nodes.new("ShaderNodeBump")
    # only bake the voronoi pattern into the normal when shader grain is on;
    # with GN granules the body itself must stay perfectly smooth
    bump.inputs["Strength"].default_value = 0.55 if granulation > 0 else 0.0
    bump.inputs["Distance"].default_value = 0.02
    nt.links.new(stretch.outputs["Result"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], body_bsdf.inputs["Normal"])

    # ---- translucency: how much of the surface is see-through ------------
    trans_mix = nt.nodes.new("ShaderNodeMath")
    trans_mix.operation = "MULTIPLY_ADD"
    trans_mix.use_clamp = True
    nt.links.new(edge.outputs["Result"], trans_mix.inputs[0])
    trans_mix.inputs[1].default_value = 0.55     # rim is much clearer
    trans_mix.inputs[2].default_value = hyaline   # base transparency

    trans = nt.nodes.new("ShaderNodeBsdfTransparent")
    trans.inputs["Color"].default_value = (0.92, 0.96, 0.97, 1)
    clear = nt.nodes.new("ShaderNodeMixShader")
    nt.links.new(trans_mix.outputs[0], clear.inputs["Fac"])
    nt.links.new(trans.outputs[0], clear.inputs[1])
    nt.links.new(body_bsdf.outputs[0], clear.inputs[2])

    # ---- rim light of the plasma membrane --------------------------------
    lw = nt.nodes.new("ShaderNodeLayerWeight")
    lw.inputs["Blend"].default_value = 0.42
    fres = nt.nodes.new("ShaderNodeMath")
    fres.operation = "POWER"
    nt.links.new(lw.outputs["Facing"], fres.inputs[0])
    fres.inputs[1].default_value = 5.0
    rim_em = nt.nodes.new("ShaderNodeEmission")
    rim_em.inputs["Color"].default_value = (0.86, 0.94, 1.0, 1)
    rim_em.inputs["Strength"].default_value = rim
    # the pellicle: a bright thin line exactly at the body outline
    pell = nt.nodes.new("ShaderNodeMapRange")
    pell.inputs["From Min"].default_value = 0.988
    pell.inputs["From Max"].default_value = 0.9995
    pell.inputs["To Min"].default_value = 0.0
    pell.inputs["To Max"].default_value = 1.0
    pell.clamp = True
    nt.links.new(attr.outputs["Fac"], pell.inputs["Value"])

    rim_mix = nt.nodes.new("ShaderNodeMixShader")
    nt.links.new(fres.outputs[0], rim_mix.inputs["Fac"])
    nt.links.new(clear.outputs[0], rim_mix.inputs[1])
    nt.links.new(rim_em.outputs[0], rim_mix.inputs[2])

    pell_em = nt.nodes.new("ShaderNodeEmission")
    pell_em.inputs["Color"].default_value = (0.92, 0.97, 1.0, 1)
    pell_em.inputs["Strength"].default_value = max(0.0, rim) * 1.1
    pell_mix = nt.nodes.new("ShaderNodeMixShader")
    nt.links.new(pell.outputs["Result"], pell_mix.inputs["Fac"])
    nt.links.new(rim_mix.outputs[0], pell_mix.inputs[1])
    nt.links.new(pell_em.outputs[0], pell_mix.inputs[2])

    # ---- faint inner glow (light scattering through protoplasm) ----------
    glow = nt.nodes.new("ShaderNodeEmission")
    glow.inputs["Color"].default_value = (0.55, 0.72, 0.74, 1)
    glow.inputs["Strength"].default_value = emission * 0.25
    add = nt.nodes.new("ShaderNodeAddShader")
    nt.links.new(pell_mix.outputs[0], add.inputs[0])
    nt.links.new(glow.outputs[0], add.inputs[1])

    # ---- volume absorption ----------------------------------------------
    absorb = nt.nodes.new("ShaderNodeVolumeAbsorption")
    absorb.inputs["Color"].default_value = (*absorb_tint, 1)
    amul = nt.nodes.new("ShaderNodeMath")
    amul.operation = "MULTIPLY"
    nt.links.new(dens.outputs[0], amul.inputs[0])
    amul.inputs[1].default_value = absorption
    nt.links.new(amul.outputs[0], absorb.inputs["Density"])

    out = _out(nt)
    nt.links.new(add.outputs[0], out.inputs["Surface"])
    if absorption > 0:
        nt.links.new(absorb.outputs[0], out.inputs["Volume"])
    return mat



def material_clear_sac(name="ClearSac", tint=(0.85, 0.95, 1.0), rim=2.0,
                       tint_strength=0.4, roughness=0.05):
    """Transparent vacuole / vesicle: mostly see-through with a bright
    refracting rim, the way clear vacuoles read in a light microscope."""
    mat = bpy.data.materials.new(name)
    nt = _nt(mat)
    glass = _principled(nt, Roughness=roughness, IOR=1.34)
    glass.inputs["Base Color"].default_value = (1, 1, 1, 1)
    glass.inputs["Specular IOR Level"].default_value = 1.0

    trans = nt.nodes.new("ShaderNodeBsdfTransparent")
    trans.inputs["Color"].default_value = (0.96, 0.99, 1.0, 1)

    lw = nt.nodes.new("ShaderNodeLayerWeight")
    lw.inputs["Blend"].default_value = 0.30
    fres = nt.nodes.new("ShaderNodeMapRange")
    fres.inputs["From Min"].default_value = 0.25
    fres.inputs["From Max"].default_value = 1.0
    fres.inputs["To Min"].default_value = tint_strength * 0.35
    fres.inputs["To Max"].default_value = 0.95
    nt.links.new(lw.outputs["Facing"], fres.inputs["Value"])

    mix = nt.nodes.new("ShaderNodeMixShader")
    nt.links.new(fres.outputs["Result"], mix.inputs["Fac"])
    nt.links.new(trans.outputs[0], mix.inputs[1])
    nt.links.new(glass.outputs[0], mix.inputs[2])

    # thin bright ring where the sac wall curves away (a refracting meniscus)
    ring = nt.nodes.new("ShaderNodeMath")
    ring.operation = "POWER"
    nt.links.new(lw.outputs["Facing"], ring.inputs[0])
    ring.inputs[1].default_value = 4.0
    ring_amt = nt.nodes.new("ShaderNodeMath")
    ring_amt.operation = "MULTIPLY"
    nt.links.new(ring.outputs[0], ring_amt.inputs[0])
    ring_amt.inputs[1].default_value = rim
    em = nt.nodes.new("ShaderNodeEmission")
    em.inputs["Color"].default_value = (*tint, 1)
    em.inputs["Strength"].default_value = 1.0
    ring_mix = nt.nodes.new("ShaderNodeMixShader")
    nt.links.new(ring_amt.outputs[0], ring_mix.inputs["Fac"])
    nt.links.new(mix.outputs[0], ring_mix.inputs[1])
    nt.links.new(em.outputs[0], ring_mix.inputs[2])
    nt.links.new(ring_mix.outputs[0], out_socket(nt))
    mat.surface_render_method = "BLENDED"
    return mat



def material_granule_scatter(name="Granules", dark=(0.44, 0.50, 0.52),
                             light=(0.88, 0.92, 0.93), scale=40.0,
                             roughness=0.55, emission=0.0, bump=0.25):
    """Granules for Geometry-Nodes instancing.

    Each instance gets a slightly different tone from `Object Info > Random`
    (whitespace-safe for instance mode), which is exactly what makes a real
    cytoplasm look like a swarm of vesicles instead of a uniform texture.
    """
    mat = bpy.data.materials.new(name)
    nt = _nt(mat)
    info = nt.nodes.new("ShaderNodeObjectInfo")
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.interpolation = "EASE"
    ramp.color_ramp.elements[0].color = (*dark, 1)
    ramp.color_ramp.elements[1].color = (*light, 1)
    nt.links.new(info.outputs["Random"], ramp.inputs["Fac"])

    coord = nt.nodes.new("ShaderNodeTexCoord")
    vor = nt.nodes.new("ShaderNodeTexVoronoi")
    vor.inputs["Scale"].default_value = scale
    nt.links.new(coord.outputs["Object"], vor.inputs["Vector"])

    p = _principled(nt, Roughness=roughness, IOR=1.34)
    p.inputs["Specular IOR Level"].default_value = 0.06
    nt.links.new(ramp.outputs["Color"], p.inputs["Base Color"])

    bmp = nt.nodes.new("ShaderNodeBump")
    bmp.inputs["Strength"].default_value = bump
    bmp.inputs["Distance"].default_value = 0.01
    nt.links.new(vor.outputs["Distance"], bmp.inputs["Height"])
    nt.links.new(bmp.outputs["Normal"], p.inputs["Normal"])

    if emission > 0:
        em = nt.nodes.new("ShaderNodeEmission")
        em.inputs["Color"].default_value = (*light, 1)
        em.inputs["Strength"].default_value = emission
        add = nt.nodes.new("ShaderNodeAddShader")
        nt.links.new(p.outputs[0], add.inputs[0])
        nt.links.new(em.outputs[0], add.inputs[1])
        nt.links.new(add.outputs[0], out_socket(nt))
    else:
        nt.links.new(p.outputs[0], out_socket(nt))
    return mat



def material_bubble(name="Bubble", tint=(0.50, 0.60, 0.68), ring=(0.10, 0.16, 0.20),
                    glow=0.10, roughness=0.30):
    """A clear vacuole as it actually reads in a wet mount: a bright milky
    bubble with a thin dark refracting ring at its silhouette."""
    mat = bpy.data.materials.new(name)
    nt = _nt(mat)
    p = _principled(nt, Roughness=roughness, IOR=1.33)
    p.inputs["Base Color"].default_value = (*tint, 1)
    p.inputs["Specular IOR Level"].default_value = 0.8

    lw = nt.nodes.new("ShaderNodeLayerWeight")
    lw.inputs["Blend"].default_value = 0.42
    ringfac = nt.nodes.new("ShaderNodeMapRange")
    ringfac.inputs["From Min"].default_value = 0.80
    ringfac.inputs["From Max"].default_value = 1.0
    ringfac.inputs["To Min"].default_value = 0.0
    ringfac.inputs["To Max"].default_value = 1.0
    ringfac.clamp = True
    nt.links.new(lw.outputs["Facing"], ringfac.inputs["Value"])

    ring_em = nt.nodes.new("ShaderNodeEmission")
    ring_em.inputs["Color"].default_value = (*ring, 1)
    ring_em.inputs["Strength"].default_value = 0.9
    rim_mix = nt.nodes.new("ShaderNodeMixShader")
    nt.links.new(ringfac.outputs["Result"], rim_mix.inputs["Fac"])
    nt.links.new(p.outputs[0], rim_mix.inputs[1])
    nt.links.new(ring_em.outputs[0], rim_mix.inputs[2])

    if glow > 0:
        em = nt.nodes.new("ShaderNodeEmission")
        em.inputs["Color"].default_value = (*tint, 1)
        em.inputs["Strength"].default_value = glow
        add = nt.nodes.new("ShaderNodeAddShader")
        nt.links.new(rim_mix.outputs[0], add.inputs[0])
        nt.links.new(em.outputs[0], add.inputs[1])
        nt.links.new(add.outputs[0], out_socket(nt))
    else:
        nt.links.new(rim_mix.outputs[0], out_socket(nt))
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
