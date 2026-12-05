# Alfa Romeo 33 Stradale — Blender model

The scene is an editable, stylized 3D interpretation of the six-view reference pack `alfa_romeo_33_stradale_references.zip` in the repository root. It was built with Blender 5.3.0's `bpy` module and validated with a CPU Cycles render.

## Reference notes used for the model

- **Front:** broad low nose, central inverted-triangle Alfa scudetto, dark lower intake, narrow vertical LED headlamps, and a projecting carbon splitter.
- **Left/right sides:** mid-engine proportions, long low hood, compact fastback cabin, pronounced front and rear haunches, bronze five-spoke/cloverleaf-inspired wheels, recessed side cooling intake, flush door handle, mirror, and Quadrifoglio badge.
- **Rear:** rounded tail, circular lamps joined by a dark crossbar, central quad exhaust, and a deep multi-fin diffuser.
- **Top/underside:** narrow central canopy between wide shoulders, tapering front and rear bodywork, and a flat carbon undertray.

## Files

- `alfa_romeo_33_stradale.blend` — editable scene, materials, lighting, and camera set.
- `renders/alfa_33_front_3q.png` — primary studio view.
- `renders/alfa_33_front.png` — front comparison view.
- `renders/alfa_33_side_left.png` — left-side profile comparison.
- `renders/alfa_33_rear_3q.png` — rear three-quarter comparison.
- `renders/alfa_33_top.png` — top comparison.
- `../build_alfa_romeo.py` — procedural scene builder used to generate the model and renders.

## Validation

- Blender version reported by `bpy.app.version_string`: **5.3.0**.
- Opened the saved `.blend` and rendered an additional CPU Cycles test frame successfully.
- All five comparison renders were regenerated from the final saved scene.

This is a concept/blockout-quality model, not a dimensionally exact production CAD surface. The background-only runtime used for validation is headless; the `.blend` itself is intended to open in a regular Blender installation.
