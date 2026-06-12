"""Auto-articulate a GLB into a print-ready CAPTIVE-JOINT flexi STL.

Studied from a real flexi-unicorn reference (Cj 3DPRINT, 575k-tri single mesh
with 35 disconnected shells). The flexi mechanism is geometric, not file-
structural: one single mesh contains the body + ball-and-socket cavities as
SEPARATE closed shells with a 0.3mm air gap between them. The printer can't
bridge the air gap, so the printed object falls off the bed with already-
articulated joints.

Run via:
    Blender --background --python flexi_blender.py -- \
        --input  /path/to/dolphin.glb \
        --output /path/to/dolphin.stl \
        --segments 4 \
        --joint-radius-mm 3.5 \
        --air-gap-mm 0.30

Algorithm per joint (between two adjacent segments along the spine):
  1. Boolean-difference a thin slab out of the body at the joint location
     → body becomes two disconnected closed shells with air between them
  2. On one half: Boolean-difference a SPHERE bigger than the ball
     → carves a hollow cavity inside that half
  3. On the SAME half: Boolean-difference a CYLINDER (tunnel) connecting
     the cut face to the cavity (so the neck has somewhere to pass through)
  4. Build a separate ball+neck assembly (sphere + cylinder)
  5. Boolean-union the ball+neck into the OTHER half via the neck attachment
     → the ball ends up floating inside the cavity, neck anchored to the other half

Result: one Blender object containing N+1 disconnected closed shells (body
segments) plus N "ball+neck" appendages that are physically captured inside
the carved cavities of the neighboring segments.  Exported as a single STL.
"""
import argparse
import math
import sys
from pathlib import Path

import bpy   # type: ignore — only available inside Blender


# ── Arg parsing ──────────────────────────────────────────────────────────
def parse_args():
    argv = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else []
    p = argparse.ArgumentParser()
    p.add_argument('--input',  required=True, help='Input GLB/GLTF path')
    p.add_argument('--output', required=True, help='Output STL/OBJ/3MF path')
    p.add_argument('--segments',       type=int,   default=4)
    p.add_argument('--air-gap-mm',     type=float, default=0.30,
                   help='Air gap inside captive joints + between segment faces')
    p.add_argument('--joint-radius-mm', type=float, default=3.0,
                   help='Ball radius in mm (cross-section auto-derives a fallback)')
    p.add_argument('--neck-radius-pct', type=float, default=0.5,
                   help='Neck radius as fraction of ball radius (0.5 means neck = half ball width)')
    p.add_argument('--neck-length-pct', type=float, default=2.0,
                   help='Neck length as multiple of ball radius')
    p.add_argument('--target-length-mm', type=float, default=80.0,
                   help='Auto-scale model to this length on its longest axis')
    p.add_argument('--no-remesh', action='store_true',
                   help='Skip voxel remesh. Use for clean hand-modeled meshes '
                        '(Quaternius, Kenney, commissioned art). Keep ON for '
                        'noisy AI-generated meshes (Tripo).')
    return p.parse_args(argv)


# ── Scene helpers ────────────────────────────────────────────────────────
def clean_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)


def import_and_join(mesh_path: Path):
    """Import a mesh file of any supported format (GLB/GLTF/OBJ/FBX/STL)
    and join all sub-meshes into a single body object.
    """
    ext = mesh_path.suffix.lower()
    fp  = str(mesh_path)

    if ext in ('.glb', '.gltf'):
        bpy.ops.import_scene.gltf(filepath=fp)
    elif ext == '.obj':
        # Blender 5.x: wm.obj_import; older: import_scene.obj
        if hasattr(bpy.ops.wm, 'obj_import'):
            bpy.ops.wm.obj_import(filepath=fp)
        else:
            bpy.ops.import_scene.obj(filepath=fp)
    elif ext == '.fbx':
        bpy.ops.import_scene.fbx(filepath=fp)
    elif ext == '.stl':
        if hasattr(bpy.ops.wm, 'stl_import'):
            bpy.ops.wm.stl_import(filepath=fp)
        else:
            bpy.ops.import_mesh.stl(filepath=fp)
    else:
        raise SystemExit(f'Unsupported mesh format: {ext}')

    mesh_objs = [o for o in bpy.context.scene.objects if o.type == 'MESH']
    if not mesh_objs:
        raise SystemExit(f'No mesh found in {mesh_path}')

    bpy.ops.object.select_all(action='DESELECT')
    for o in mesh_objs:
        o.select_set(True)
    bpy.context.view_layer.objects.active = mesh_objs[0]
    if len(mesh_objs) > 1:
        bpy.ops.object.join()

    body = bpy.context.active_object
    body.name = 'Body'
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    return body


def scale_to_target(body, target_length_mm):
    """Scale uniformly so the longest dimension equals target_length_mm."""
    bb = body.dimensions
    longest = max(bb.x, bb.y, bb.z)
    if longest <= 0:
        return
    target_m = target_length_mm / 1000.0
    scale = target_m / longest
    body.scale = (scale, scale, scale)
    bpy.context.view_layer.objects.active = body
    body.select_set(True)
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)


def fix_normals(body):
    """Recalculate normals + remove duplicate verts so Boolean ops are reliable."""
    bpy.context.view_layer.objects.active = body
    bpy.ops.object.select_all(action='DESELECT')
    body.select_set(True)
    bpy.ops.object.mode_set(mode='EDIT')
    bpy.ops.mesh.select_all(action='SELECT')
    bpy.ops.mesh.remove_doubles(threshold=0.0001)
    bpy.ops.mesh.normals_make_consistent(inside=False)
    bpy.ops.object.mode_set(mode='OBJECT')


def voxel_remesh(body, voxel_size_mm=0.5):
    """Rebuild the body's geometry via voxel remesh.

    This produces a perfectly watertight, manifold, uniform-topology mesh.
    Boolean operations on the remeshed body are FAR more reliable than on
    Tripo's raw output (which has thin shells, n-gons, and noise).

    Detail finer than `voxel_size_mm` is lost — acceptable for a 3D-printed
    toy where slicer tolerance is ~0.2mm anyway.
    """
    bpy.context.view_layer.objects.active = body
    bpy.ops.object.select_all(action='DESELECT')
    body.select_set(True)
    # Voxel remesh uses object's mesh.remesh_voxel_size
    body.data.remesh_voxel_size = voxel_size_mm / 1000.0
    body.data.remesh_voxel_adaptivity = 0.0
    bpy.ops.object.voxel_remesh()
    print(f'[flexi] voxel-remeshed to {voxel_size_mm}mm resolution '
          f'→ {len(body.data.polygons)} faces (was Tripo-mesh)')


def find_spine(body):
    bb = body.dimensions
    axes = {'X': bb.x, 'Y': bb.y, 'Z': bb.z}
    spine = max(axes, key=axes.get)
    cross = min(v for k, v in axes.items() if k != spine)
    return spine, axes[spine], cross


# ── Boolean utility ──────────────────────────────────────────────────────
def boolean(target, cutter, op, name='Bool', solver='EXACT'):
    """Apply a Boolean modifier. Tries given solver first, falls back to
    other solvers if it fails.

    Blender 5.x solvers: FLOAT (fast, default for new), EXACT (slow,
    high-precision), MANIFOLD (newest, requires watertight input).
    """
    def _apply(s):
        bpy.context.view_layer.objects.active = target
        mod = target.modifiers.new(name=name, type='BOOLEAN')
        mod.operation = op
        mod.object = cutter
        mod.solver = s
        bpy.ops.object.modifier_apply(modifier=name)

    fallback_order = [solver]
    for s in ('FLOAT', 'EXACT', 'MANIFOLD'):
        if s not in fallback_order:
            fallback_order.append(s)

    last_err = None
    for s in fallback_order:
        try:
            _apply(s)
            return
        except Exception as e:
            last_err = e
            print(f'[flexi]   boolean {op} solver={s} failed: {e}')
    raise last_err


def primitive_sphere(name, center, radius, segments=32, rings=16):
    bpy.ops.mesh.primitive_uv_sphere_add(
        radius=radius, location=center,
        segments=segments, ring_count=rings,
    )
    obj = bpy.context.active_object
    obj.name = name
    return obj


def primitive_cylinder(name, center, radius, depth, axis_idx, vertices=24):
    """Cylinder oriented along axis_idx (0=X, 1=Y, 2=Z)."""
    bpy.ops.mesh.primitive_cylinder_add(
        radius=radius, depth=depth, location=center, vertices=vertices,
    )
    obj = bpy.context.active_object
    obj.name = name
    # Default cylinder is along Z. Rotate if needed.
    if axis_idx == 0:
        obj.rotation_euler = (0, math.radians(90), 0)
    elif axis_idx == 1:
        obj.rotation_euler = (math.radians(90), 0, 0)
    bpy.ops.object.transform_apply(rotation=True)
    return obj


def primitive_box(name, center, size_xyz):
    bpy.ops.mesh.primitive_cube_add(size=1, location=center)
    obj = bpy.context.active_object
    obj.scale = size_xyz
    bpy.ops.object.transform_apply(scale=True)
    obj.name = name
    return obj


# ── The captive joint forge ──────────────────────────────────────────────
def forge_captive_joint(body, axis_idx, cut_pos, params):
    """Modify `body` in-place to create a captive ball-and-socket joint
    at `cut_pos` along axis_idx.

    `params` keys:
        air_gap     — meters (e.g. 0.0003 for 0.3mm)
        ball_r      — ball radius in meters
        neck_r      — neck cylinder radius in meters
        neck_len    — neck cylinder length in meters
        bbox_extent — model extent perpendicular to spine (for slab width)
    """
    air_gap = params['air_gap']
    ball_r  = params['ball_r']
    neck_r  = params['neck_r']
    neck_len = params['neck_len']
    bbox_extent = params['bbox_extent']

    # The joint axis points along the spine; we work in the spine direction here.
    # "Lower" half = below cut_pos along spine; "Upper" half = above.
    # The BALL+NECK will be attached to the lower half, protruding upward.
    # The CAVITY+TUNNEL will be carved into the upper half.

    # ── (1) Cut a thin slab out of the body to create the air gap ───────
    # Larger slab thickness than air_gap to be unambiguous — FLOAT-precision
    # Boolean operations can re-merge near-touching surfaces, so we give
    # ourselves a comfortable margin.
    slab_thickness = max(air_gap, 0.0008)  # at least 0.8mm — 2-3 slicer layers
    slab_size = [bbox_extent * 2] * 3
    slab_size[axis_idx] = slab_thickness
    slab_center = [0.0, 0.0, 0.0]
    slab_center[axis_idx] = cut_pos
    slab = primitive_box('Slab', tuple(slab_center), tuple(slab_size))
    boolean(body, slab, 'DIFFERENCE', name='SlabCut', solver='EXACT')
    bpy.data.objects.remove(slab, do_unlink=True)

    # Body's lower half now ends at (cut_pos - slab_thickness/2),
    # upper half starts at (cut_pos + slab_thickness/2).
    lower_face_pos = cut_pos - slab_thickness / 2
    upper_face_pos = cut_pos + slab_thickness / 2

    # Ball center: inside what will become the upper half's hollow cavity.
    # Give the ball more breathing room from the upper face so FLOAT-precision
    # mesh boundaries can't accidentally re-fuse with the upper half.
    ball_center_pos = upper_face_pos + ball_r + air_gap * 2
    cavity_r = ball_r + air_gap * 2   # generous cavity — ball floats free

    # ── (2) Carve CAVITY + TUNNEL into the upper half FIRST ─────────────
    # This MUST come before the ball+neck union — otherwise the cavity
    # carve would also delete the ball.
    cavity_center = [0.0, 0.0, 0.0]
    cavity_center[axis_idx] = ball_center_pos
    cavity = primitive_sphere('Cavity', tuple(cavity_center), cavity_r)
    boolean(body, cavity, 'DIFFERENCE', name='CavityCarve', solver='EXACT')
    bpy.data.objects.remove(cavity, do_unlink=True)

    tunnel_r = neck_r + air_gap * 2
    tunnel_top    = ball_center_pos - cavity_r * 0.4
    tunnel_bottom = upper_face_pos
    tunnel_center = (tunnel_top + tunnel_bottom) / 2
    tunnel_depth  = abs(tunnel_top - tunnel_bottom) + 0.001
    tunnel_loc = [0.0, 0.0, 0.0]
    tunnel_loc[axis_idx] = tunnel_center
    tunnel = primitive_cylinder('Tunnel', tuple(tunnel_loc), tunnel_r, tunnel_depth, axis_idx)
    boolean(body, tunnel, 'DIFFERENCE', name='TunnelCarve', solver='EXACT')
    bpy.data.objects.remove(tunnel, do_unlink=True)

    # ── (3) Build ball+neck assembly, then UNION into body ──────────────
    # Ball ends up inside the hollow cavity (free-floating relative to the
    # upper half's mesh).  Neck passes through the tunnel with clearance,
    # bottom anchors inside the lower half → ball+neck merges with lower
    # half's mesh, becomes its appendage.
    ball_center = [0.0, 0.0, 0.0]
    ball_center[axis_idx] = ball_center_pos
    neck_top    = ball_center_pos
    neck_bottom = lower_face_pos - neck_len / 4
    neck_center = (neck_top + neck_bottom) / 2
    neck_depth  = neck_top - neck_bottom

    ball = primitive_sphere('Ball', tuple(ball_center), ball_r)
    neck_loc = [0.0, 0.0, 0.0]
    neck_loc[axis_idx] = neck_center
    neck = primitive_cylinder('Neck', tuple(neck_loc), neck_r, neck_depth, axis_idx)

    # ANCHOR SPHERE: a chunky ball deep inside the lower half — guarantees
    # the assembly merges with the lower half's mesh by giving Blender's
    # Boolean solver an obvious overlap region to work with.  Sized to a
    # meaningful fraction of the body cross-section so it fills the body
    # interior with confidence.
    anchor_r = max(ball_r * 1.5, params['bbox_extent'] * 0.08)
    anchor_center_pos = lower_face_pos - anchor_r * 0.75
    anchor_center = [0.0, 0.0, 0.0]
    anchor_center[axis_idx] = anchor_center_pos
    anchor = primitive_sphere('Anchor', tuple(anchor_center), anchor_r)

    # Build ball-on-stick-with-anchor assembly. UNION the three primitives
    # together first (clean topology between primitives), then UNION the
    # whole thing into the body.
    boolean(neck, ball, 'UNION', name='BallToNeck', solver='EXACT')
    bpy.data.objects.remove(ball, do_unlink=True)
    boolean(neck, anchor, 'UNION', name='AnchorToNeck', solver='EXACT')
    bpy.data.objects.remove(anchor, do_unlink=True)

    # FAST solver is much more reliable than EXACT on Tripo meshes — the
    # tradeoff is slightly less precise boolean cuts (acceptable for a 3D
    # print where slicer tolerance is ~0.2mm anyway).
    boolean(body, neck, 'UNION', name='AssemblyToBody', solver='EXACT')
    bpy.data.objects.remove(neck, do_unlink=True)


# ── Triangulate + decimate ──────────────────────────────────────────────
def triangulate_body(body):
    bpy.context.view_layer.objects.active = body
    bpy.ops.object.select_all(action='DESELECT')
    body.select_set(True)
    bpy.ops.object.mode_set(mode='EDIT')
    bpy.ops.mesh.select_all(action='SELECT')
    bpy.ops.mesh.quads_convert_to_tris(quad_method='BEAUTY', ngon_method='BEAUTY')
    bpy.ops.object.mode_set(mode='OBJECT')


def decimate_body(body, target_faces=150_000):
    """Reduce face count to keep slicer responsive without losing detail."""
    current = len(body.data.polygons)
    if current <= target_faces:
        return
    ratio = target_faces / current
    bpy.context.view_layer.objects.active = body
    mod = body.modifiers.new(name='Decimate', type='DECIMATE')
    mod.ratio = ratio
    mod.decimate_type = 'COLLAPSE'
    try:
        bpy.ops.object.modifier_apply(modifier='Decimate')
        print(f'[flexi] decimated {current} → {len(body.data.polygons)} faces')
    except Exception as e:
        print(f'[flexi] decimate failed: {e}')


# ── Export ───────────────────────────────────────────────────────────────
def export_stl(body, filepath):
    bpy.ops.object.select_all(action='DESELECT')
    body.select_set(True)
    bpy.context.view_layer.objects.active = body
    # Blender 5.x: wm.stl_export
    candidates = [
        ('wm.stl_export',  {'filepath': filepath, 'export_selected_objects': True,
                            'apply_modifiers': True}),
        ('wm.stl_export',  {'filepath': filepath}),
        ('export_mesh.stl', {'filepath': filepath, 'use_selection': True}),
    ]
    for op_path, kwargs in candidates:
        op = bpy.ops
        for part in op_path.split('.'):
            op = getattr(op, part, None)
            if op is None:
                break
        if op is None:
            continue
        try:
            op(**kwargs)
            return True
        except Exception as e:
            print(f'[flexi]   STL op {op_path} failed: {e}')
    return False


# ── Main ─────────────────────────────────────────────────────────────────
def main():
    args = parse_args()
    print(f'[flexi] input  = {args.input}')
    print(f'[flexi] output = {args.output}')
    print(f'[flexi] segments = {args.segments}  air-gap = {args.air_gap_mm}mm  '
          f'joint-r = {args.joint_radius_mm}mm')

    clean_scene()
    body = import_and_join(Path(args.input))
    scale_to_target(body, args.target_length_mm)
    fix_normals(body)
    if not args.no_remesh:
        # Voxel-remesh to clean noisy topology before Boolean ops.  Reliable
        # on AI-generated meshes (Tripo) but destroys thin features (fins,
        # tails) on clean low-poly hand-modeled meshes (Quaternius).
        voxel_remesh(body, voxel_size_mm=0.4)
    else:
        print('[flexi] skipping voxel remesh (--no-remesh)')

    spine_axis, spine_length, cross_section = find_spine(body)
    axis_idx = 'XYZ'.index(spine_axis)
    print(f'[flexi] spine = {spine_axis}, length = {spine_length*1000:.1f}mm, '
          f'cross-section = {cross_section*1000:.1f}mm')

    # Joint geometry — convert mm → meters once
    air_gap   = args.air_gap_mm / 1000.0
    ball_r    = args.joint_radius_mm / 1000.0
    neck_r    = ball_r * args.neck_radius_pct
    neck_len  = ball_r * args.neck_length_pct

    # Don't let ball be bigger than the body's cross-section
    max_ball_r = cross_section * 0.35
    if ball_r > max_ball_r:
        ball_r = max_ball_r
        neck_r = ball_r * args.neck_radius_pct
        neck_len = ball_r * args.neck_length_pct
        print(f'[flexi] clamped ball radius to {ball_r*1000:.2f}mm (cross-section bound)')

    # Compute cut positions along the spine
    bb_min = min(v[axis_idx] for v in body.bound_box) + body.location[axis_idx]
    bb_max = max(v[axis_idx] for v in body.bound_box) + body.location[axis_idx]
    step = (bb_max - bb_min) / args.segments
    cut_positions = [bb_min + step * i for i in range(1, args.segments)]
    print(f'[flexi] cut positions (m): {[round(c, 4) for c in cut_positions]}')

    joint_params = {
        'air_gap':     air_gap,
        'ball_r':      ball_r,
        'neck_r':      neck_r,
        'neck_len':    neck_len,
        'bbox_extent': max(spine_length, cross_section) * 0.6,
    }
    print(f'[flexi] joint params: ball_r={ball_r*1000:.2f}mm neck_r={neck_r*1000:.2f}mm '
          f'neck_len={neck_len*1000:.2f}mm gap={air_gap*1000:.2f}mm')

    for i, cut_pos in enumerate(cut_positions):
        print(f'[flexi] forging joint {i+1}/{len(cut_positions)} at {cut_pos*1000:.2f}mm')
        forge_captive_joint(body, axis_idx, cut_pos, joint_params)

    triangulate_body(body)
    decimate_body(body, target_faces=150_000)

    out = Path(args.output)
    out.parent.mkdir(parents=True, exist_ok=True)
    if export_stl(body, str(out)):
        print(f'[flexi] ✓ exported {out}')
    else:
        raise SystemExit('STL export failed under all operator names')


if __name__ == '__main__':
    main()
