"""Process uploaded 3D meshes for the Studio + AR setup pipelines.

Two outputs:
- ``render_mesh_to_pil`` — flat PIL Image on a chroma stage, used as the AR
  setup reference marker and (legacy v1) as a stage_reference for the AI
  video model.
- ``export_mesh_as_glb`` — normalized .glb file for the WebAR scene to load
  via A-Frame's ``gltf-model``.  Animation is applied at the scene level
  via A-Frame's ``animation`` component (hop / spin / pulse / bounce) so we
  don't need to bake keyframe channels into the GLB itself — a separate
  ``WEBAR_ANIMATION_PRESETS`` table below describes the A-Frame attribute
  strings each preset produces.

Renderer is a tiny, dependency-light orthographic painter's-algorithm pass:
``trimesh`` loads the geometry, ``numpy`` projects the vertices, and ``PIL``
rasterizes the shaded triangles.  No OpenGL / pyrender / display needed —
runs headless on macOS without extra system libs.

Quality target is "shape is unmistakable on a chroma stage so an AI video
model can lock onto it" — not photorealistic.  If we later want
photorealistic renders, swap the implementation behind
``render_mesh_to_pil`` without touching callers.
"""

from __future__ import annotations

from pathlib import Path
from typing import BinaryIO

import numpy as np
from PIL import Image, ImageDraw

SUPPORTED_MESH_EXTENSIONS: tuple[str, ...] = (".stl", ".3mf", ".obj", ".ply", ".glb")

DEFAULT_RENDER_SIZE = (1410, 1875)  # Mirrors the postcard target canvas.
DEFAULT_BACKGROUND_RGB = (0, 200, 0)  # Chroma green; caller overrides.
DEFAULT_FILL_RGB = (235, 235, 235)
DEFAULT_LIGHT_DIRECTION = (0.4, 0.4, 1.0)
DEFAULT_ELEVATION_DEG = 18.0
DEFAULT_AZIMUTH_DEG = 30.0
DEFAULT_PADDING_PCT = 0.10  # Subject occupies ~80% of the shorter axis.


def load_mesh(source: str | Path | BinaryIO, *, file_type: str | None = None):
    """Load a mesh from a path or open file object using trimesh.

    Kept thin so callers can swap loaders later.  ``file_type`` should be the
    extension without the leading dot ("stl", "3mf", ...) when ``source`` is
    a file-like object (Streamlit's UploadedFile).
    """
    import trimesh  # local import so the rest of the app loads even if trimesh isn't installed yet

    if isinstance(source, (str, Path)):
        mesh = trimesh.load(str(source), force="mesh")
    else:
        if not file_type:
            raise ValueError("file_type is required when loading from a stream")
        mesh = trimesh.load(source, file_type=file_type, force="mesh")

    if mesh is None or not hasattr(mesh, "vertices") or len(mesh.vertices) == 0:
        raise ValueError("Mesh file is empty or could not be parsed.")

    return mesh


def render_mesh_to_pil(
    source: str | Path | BinaryIO,
    *,
    file_type: str | None = None,
    size: tuple[int, int] = DEFAULT_RENDER_SIZE,
    background_rgb: tuple[int, int, int] = DEFAULT_BACKGROUND_RGB,
    fill_rgb: tuple[int, int, int] = DEFAULT_FILL_RGB,
    light_direction: tuple[float, float, float] = DEFAULT_LIGHT_DIRECTION,
    elevation_deg: float = DEFAULT_ELEVATION_DEG,
    azimuth_deg: float = DEFAULT_AZIMUTH_DEG,
    padding_pct: float = DEFAULT_PADDING_PCT,
) -> Image.Image:
    """Render the mesh to an RGB PIL image on a flat chroma background.

    The mesh is centered and uniformly scaled to fit the canvas with the
    configured padding.  Triangles are shaded with a simple Lambertian model
    and painted back-to-front (painter's algorithm).
    """
    mesh = load_mesh(source, file_type=file_type)
    vertices = np.asarray(mesh.vertices, dtype=np.float64)
    faces = np.asarray(mesh.faces, dtype=np.int64)
    if faces.size == 0:
        raise ValueError("Mesh has no faces to render.")

    rotation = _rotation_matrix(elevation_deg, azimuth_deg)
    transformed = vertices @ rotation.T

    width, height = size
    projected_2d, depths = _project_to_canvas(transformed, width, height, padding_pct)

    image = Image.new("RGB", size, background_rgb)
    draw = ImageDraw.Draw(image)

    face_vertices = projected_2d[faces]
    face_depths = depths[faces].mean(axis=1)
    face_normals = _face_normals(transformed[faces])

    light = np.asarray(light_direction, dtype=np.float64)
    light = light / (np.linalg.norm(light) + 1e-9)
    intensities = np.clip(face_normals @ light, 0.0, 1.0)
    intensities = 0.25 + 0.75 * intensities  # ambient floor

    order = np.argsort(-face_depths)  # back-to-front (larger depth = farther)

    fill = np.asarray(fill_rgb, dtype=np.float64)
    for idx in order:
        shade = float(intensities[idx])
        color = tuple(int(c) for c in (fill * shade).clip(0, 255))
        triangle = face_vertices[idx]
        if not np.isfinite(triangle).all():
            continue
        draw.polygon([(float(x), float(y)) for x, y in triangle], fill=color)

    return image


def _rotation_matrix(elevation_deg: float, azimuth_deg: float) -> np.ndarray:
    elevation = np.deg2rad(elevation_deg)
    azimuth = np.deg2rad(azimuth_deg)

    cos_a, sin_a = np.cos(azimuth), np.sin(azimuth)
    rot_y = np.array(
        [
            [cos_a, 0.0, sin_a],
            [0.0, 1.0, 0.0],
            [-sin_a, 0.0, cos_a],
        ]
    )

    cos_e, sin_e = np.cos(elevation), np.sin(elevation)
    rot_x = np.array(
        [
            [1.0, 0.0, 0.0],
            [0.0, cos_e, -sin_e],
            [0.0, sin_e, cos_e],
        ]
    )

    return rot_x @ rot_y


def _project_to_canvas(
    vertices_3d: np.ndarray,
    width: int,
    height: int,
    padding_pct: float,
) -> tuple[np.ndarray, np.ndarray]:
    xy = vertices_3d[:, :2]
    z = vertices_3d[:, 2]

    min_xy = xy.min(axis=0)
    max_xy = xy.max(axis=0)
    extent = np.maximum(max_xy - min_xy, 1e-9)

    available_w = width * (1.0 - 2.0 * padding_pct)
    available_h = height * (1.0 - 2.0 * padding_pct)
    scale = min(available_w / extent[0], available_h / extent[1])

    centered = xy - (min_xy + max_xy) / 2.0
    scaled = centered * scale
    # Image coordinates: y grows downward.
    canvas_xy = np.column_stack(
        [scaled[:, 0] + width / 2.0, height / 2.0 - scaled[:, 1]]
    )
    return canvas_xy, z


def _face_normals(triangles: np.ndarray) -> np.ndarray:
    edge1 = triangles[:, 1] - triangles[:, 0]
    edge2 = triangles[:, 2] - triangles[:, 0]
    normals = np.cross(edge1, edge2)
    lengths = np.linalg.norm(normals, axis=1, keepdims=True)
    lengths = np.where(lengths < 1e-9, 1.0, lengths)
    return normals / lengths


# ── GLB export for WebAR scene ──────────────────────────────────────────
#
# A-Frame's ``animation`` component reads attribute strings of the form
# ``property: rotation; to: 0 360 0; loop: true; dur: 4000``.  We don't bake
# keyframe channels into the GLB — the scene template applies these
# attributes at render time, so the GLB stays a clean static mesh and we can
# remix animations without re-exporting.

WEBAR_ANIMATION_PRESETS: dict[str, dict[str, str]] = {
    "idle_breathe": {
        "label": "Idle breathe",
        "summary": "Gentle scale pulse — looks alive without moving.",
        "aframe": "property: scale; from: 1 1 1; to: 1.04 1.04 1.04; dir: alternate; loop: true; dur: 1600; easing: easeInOutSine",
    },
    "spin": {
        "label": "Spin",
        "summary": "Continuous Y-axis rotation. Reliable on every shape.",
        "aframe": "property: rotation; from: 0 0 0; to: 0 360 0; loop: true; dur: 4000; easing: linear",
    },
    "hop": {
        "label": "Hop",
        "summary": "Vertical bob — toy hops in place.",
        "aframe": "property: position; from: 0 0 0; to: 0 0.15 0; dir: alternate; loop: true; dur: 600; easing: easeOutQuad",
    },
    "wobble": {
        "label": "Wobble",
        "summary": "Side-to-side tilt — playful, character-like sway.",
        "aframe": "property: rotation; from: 0 0 -8; to: 0 0 8; dir: alternate; loop: true; dur: 900; easing: easeInOutSine",
    },
    "bounce_spin": {
        "label": "Bounce + spin",
        "summary": "Hops and spins at the same time.  Most life of any preset.",
        "aframe": (
            "property: position; from: 0 0 0; to: 0 0.15 0; dir: alternate; loop: true; dur: 600; easing: easeOutQuad"
        ),
        "aframe_extra": (
            "property: rotation; from: 0 0 0; to: 0 360 0; loop: true; dur: 4000; easing: linear"
        ),
    },
    "swim": {
        "label": "Swim (fish-like)",
        "summary": (
            "Yaws side-to-side, tilts head-up / head-down, drifts up + down.  "
            "Designed for elongated bodies (fish, dolphins, snakes) where "
            "bounce+spin reads as too 'jumpy' for the shape."
        ),
        # Heading yaw — the toy slowly turns left then right, like it's
        # swimming in a gentle arc.  Big enough to read at glance, slow
        # enough to feel calm.
        "aframe": (
            "property: rotation; from: 0 -25 0; to: 0 25 0; dir: alternate; loop: true; dur: 2200; easing: easeInOutSine"
        ),
        # Pitch + slow vertical drift on a second channel.  Bigger
        # amplitude than bounce so it reads as "buoyant fish" not
        # "rubber duck hop."
        "aframe_extra": (
            "property: position; from: 0 0 0; to: 0 0.25 0; dir: alternate; loop: true; dur: 1800; easing: easeInOutSine"
        ),
    },
    "swim_dramatic": {
        "label": "Swim (dramatic)",
        "summary": (
            "Big sweeping yaw turns + pronounced rise-and-fall.  Use when "
            "the subtle Swim preset reads as 'barely moving' on a small toy."
        ),
        "aframe": (
            "property: rotation; from: 0 -55 0; to: 0 55 0; dir: alternate; loop: true; dur: 1600; easing: easeInOutSine"
        ),
        "aframe_extra": (
            "property: position; from: 0 -0.1 0; to: 0 0.45 0; dir: alternate; loop: true; dur: 1400; easing: easeInOutSine"
        ),
    },
}

DEFAULT_GLB_TARGET_EXTENT = 1.0  # Largest mesh dimension after normalization (A-Frame world units).


def export_mesh_as_glb(
    source: str | Path | BinaryIO,
    dest: str | Path,
    *,
    file_type: str | None = None,
    normalize: bool = True,
    target_extent: float = DEFAULT_GLB_TARGET_EXTENT,
    center: bool = True,
    rotate_xyz_deg: tuple[float, float, float] = (0.0, 0.0, 0.0),
) -> Path:
    """Load a mesh and export it as ``.glb`` ready for A-Frame ``gltf-model``.

    By default the mesh is centered at the origin and uniformly scaled so its
    largest axis matches ``target_extent``.

    ``rotate_xyz_deg`` applies a pre-export rotation (degrees, X then Y
    then Z, applied in that order).  Useful for STL / 3MF files that
    come in with a non-standard "up" axis — set e.g. ``(-90, 0, 0)`` to
    convert a Z-up STL into Y-up before export, or ``(180, 0, 0)`` to
    flip an upside-down model.  Defaults to no rotation — the source's
    native orientation is preserved.
    """
    mesh = load_mesh(source, file_type=file_type)

    # Always copy — we apply in-place transforms below and don't want
    # to mutate whatever the caller passed in.
    mesh = mesh.copy()

    # ── Optional user-controlled orientation fix ─────────────────
    # Different DCC tools export STL with different "up" conventions
    # (Z-up in 3D-printer slicers, Y-up in some game-engine exporters,
    # arbitrary in others).  Auto-detecting is unreliable.  We let the
    # caller specify pitch / yaw / roll explicitly in degrees and just
    # apply that.  Defaults to no rotation (source's native).
    rx, ry, rz = (float(v) for v in rotate_xyz_deg)
    if any(abs(v) > 1e-6 for v in (rx, ry, rz)):
        import trimesh as _trimesh_local
        if abs(rx) > 1e-6:
            mesh.apply_transform(_trimesh_local.transformations.rotation_matrix(
                np.deg2rad(rx), [1.0, 0.0, 0.0]
            ))
        if abs(ry) > 1e-6:
            mesh.apply_transform(_trimesh_local.transformations.rotation_matrix(
                np.deg2rad(ry), [0.0, 1.0, 0.0]
            ))
        if abs(rz) > 1e-6:
            mesh.apply_transform(_trimesh_local.transformations.rotation_matrix(
                np.deg2rad(rz), [0.0, 0.0, 1.0]
            ))

    if center:
        bounds_center = mesh.bounds.mean(axis=0)
        mesh.apply_translation(-bounds_center)

    if normalize:
        current_extent = float(np.max(mesh.extents))
        if current_extent > 1e-9:
            mesh.apply_scale(target_extent / current_extent)

    dest_path = Path(dest)
    dest_path.parent.mkdir(parents=True, exist_ok=True)
    glb_bytes = mesh.export(file_type="glb")
    dest_path.write_bytes(glb_bytes)
    return dest_path


def mesh_topology_summary(source: str | Path | BinaryIO, *, file_type: str | None = None) -> dict:
    """Quick stats about a loaded mesh.

    Used by the Studio + AR setup tabs to surface basic facts (vertex /
    triangle count, bounding box, whether the model is roughly humanoid by
    aspect ratio) so we can pick sensible animation defaults and warn on
    pathological inputs.
    """
    mesh = load_mesh(source, file_type=file_type)
    bounds = mesh.bounds
    extents = mesh.extents
    longest_axis = int(np.argmax(extents))
    shortest_axis = int(np.argmin(extents))
    aspect = float(extents[longest_axis]) / max(float(extents[shortest_axis]), 1e-9)
    # Rough humanoid heuristic: tallest-axis is Y or Z, and the model is at
    # least 1.6x taller than its shorter horizontal axis.  Anything more
    # precise belongs in a dedicated classifier.
    looks_humanoid = aspect >= 1.6 and longest_axis in (1, 2)
    return {
        "vertex_count": int(len(mesh.vertices)),
        "face_count": int(len(mesh.faces)),
        "bounds_min": [float(v) for v in bounds[0]],
        "bounds_max": [float(v) for v in bounds[1]],
        "extents": [float(v) for v in extents],
        "longest_axis": longest_axis,
        "aspect_ratio": aspect,
        "looks_humanoid": looks_humanoid,
        "is_watertight": bool(getattr(mesh, "is_watertight", False)),
    }
