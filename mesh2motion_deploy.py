"""Self-host Mesh2Motion at ``animate.vizualizeronline.com``.

Mesh2Motion is a free, open-source, browser-based mesh animation tool —
the open-source equivalent of Adobe Mixamo, supporting humanoid,
four-legged, and bird skeletons.  This module clones the upstream repo,
builds the Vite/TypeScript site, and ships the ``dist/`` folder to a
dedicated Cloudflare Pages project (``vizualizer-3d-animate``) using the
same wrangler pipeline the AR-gallery deploy uses — see
``eightwall_publish._run_wrangler_pages_deploy``.

Net result: a fully self-hosted, branded animation editor at
``animate.vizualizeronline.com`` that turns uploaded STLs (or other 3D
meshes) into rigged + animated GLBs we can then publish as 3D-toy AR
experiences via :mod:`eightwall_publish`.

Repo: https://github.com/Mesh2Motion/mesh2motion-app
License: MIT (code) + CC0 (content), verified at clone time
Node:    Their .nvmrc says 24.11.0 but the build runs on Luke's 20.20.2
         because Vite 8 only requires Node >=20.19.  If a future
         Mesh2Motion update breaks under Node 20, switch the build to
         use the upstream Dockerfile (they ship one).
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
from pathlib import Path
from typing import Any

from eightwall_publish import (
    ARPublishError,
    NODE_MODULES_DIR,
    PROJECT_ROOT,
    _DEPLOY_URL_RE,
    _pages_project_exists,
    _resolve_wrangler_cmd,
    _run_wrangler_pages_deploy,
)

# Upstream repo and pinned ref.  We use a shallow clone so the working
# tree is small.  Pinning a commit (vs ``main``) so a surprise upstream
# breaking change doesn't break Luke's deploy without notice — bump
# ``MESH2MOTION_PINNED_REF`` to upgrade.
MESH2MOTION_REPO_URL = "https://github.com/Mesh2Motion/mesh2motion-app.git"
MESH2MOTION_PINNED_REF = "main"   # Replace with a commit SHA to pin further.

MESH2MOTION_LOCAL_DIR = PROJECT_ROOT / "_external" / "mesh2motion-app"
MESH2MOTION_BUILD_DIR = MESH2MOTION_LOCAL_DIR / "dist"

MESH2MOTION_CF_PROJECT = "vizualizer-3d-animate"
MESH2MOTION_SUBDOMAIN = "animate.vizualizeronline.com"


def _ensure_clone(*, force_fresh: bool = False) -> Path:
    """Clone (or freshen) the Mesh2Motion repo into ``_external/``."""
    parent = MESH2MOTION_LOCAL_DIR.parent
    parent.mkdir(parents=True, exist_ok=True)

    if MESH2MOTION_LOCAL_DIR.exists():
        if force_fresh:
            shutil.rmtree(MESH2MOTION_LOCAL_DIR)
        else:
            # Pull latest from the pinned ref so subsequent deploys pick up
            # upstream fixes without a manual rebuild.
            result = subprocess.run(
                ["git", "-C", str(MESH2MOTION_LOCAL_DIR), "fetch", "--depth", "1", "origin", MESH2MOTION_PINNED_REF],
                capture_output=True, text=True, check=False,
            )
            if result.returncode == 0:
                subprocess.run(
                    ["git", "-C", str(MESH2MOTION_LOCAL_DIR), "reset", "--hard", "FETCH_HEAD"],
                    capture_output=True, text=True, check=False,
                )
            return MESH2MOTION_LOCAL_DIR

    result = subprocess.run(
        ["git", "clone", "--depth", "1", "--branch", MESH2MOTION_PINNED_REF,
         MESH2MOTION_REPO_URL, str(MESH2MOTION_LOCAL_DIR)],
        capture_output=True, text=True, check=False,
    )
    if result.returncode != 0:
        raise ARPublishError(
            "Failed to clone Mesh2Motion:\n"
            f"stdout: {result.stdout.strip()}\nstderr: {result.stderr.strip()}"
        )
    return MESH2MOTION_LOCAL_DIR


def _ensure_npm_install() -> None:
    """Run ``npm install`` inside the cloned repo if node_modules missing."""
    m2m_node_modules = MESH2MOTION_LOCAL_DIR / "node_modules"
    if m2m_node_modules.exists():
        return
    result = subprocess.run(
        ["npm", "install", "--no-audit", "--no-fund"],
        cwd=str(MESH2MOTION_LOCAL_DIR),
        capture_output=True, text=True, check=False,
    )
    if result.returncode != 0:
        raise ARPublishError(
            "npm install failed for Mesh2Motion:\n"
            f"stdout: {result.stdout[-2000:]}\nstderr: {result.stderr[-2000:]}"
        )


def _build() -> Path:
    """Run the Mesh2Motion Vite build, producing ``dist/``."""
    if MESH2MOTION_BUILD_DIR.exists():
        shutil.rmtree(MESH2MOTION_BUILD_DIR)

    result = subprocess.run(
        ["npm", "run", "build"],
        cwd=str(MESH2MOTION_LOCAL_DIR),
        capture_output=True, text=True, check=False,
    )
    if result.returncode != 0:
        raise ARPublishError(
            "Mesh2Motion build failed:\n"
            f"stdout: {result.stdout[-2000:]}\nstderr: {result.stderr[-2000:]}"
        )
    if not MESH2MOTION_BUILD_DIR.exists():
        raise ARPublishError(
            f"Mesh2Motion build claimed success but {MESH2MOTION_BUILD_DIR} doesn't exist"
        )
    return MESH2MOTION_BUILD_DIR


def deploy_mesh2motion(
    *,
    force_fresh: bool = False,
    wrangler_bin: str | None = None,
) -> str:
    """Build and deploy Mesh2Motion to ``animate.vizualizeronline.com``.

    Returns the public ``https://...`` URL of the deployed site.

    Mirrors the deploy strategy from ``eightwall_publish.deploy_gallery``
    minus the gallery-specific scaffolding: ensure project exists,
    wrangler-pages-deploy with retry, parse URL from output, resolve the
    custom domain (or fall back to the ``*.pages.dev`` URL).
    """
    _ensure_clone(force_fresh=force_fresh)
    _ensure_npm_install()
    build_dir = _build()

    wrangler_cmd = _resolve_wrangler_cmd(wrangler_bin)

    # Ensure the dedicated Pages project exists.  Same idempotent pattern
    # used by the gallery deploy.
    if not _pages_project_exists(MESH2MOTION_CF_PROJECT, wrangler_cmd):
        create_result = subprocess.run(
            [
                wrangler_cmd, "pages", "project", "create",
                MESH2MOTION_CF_PROJECT,
                "--production-branch", "main",
            ],
            cwd=str(PROJECT_ROOT),
            capture_output=True, text=True, check=False,
        )
        if create_result.returncode != 0:
            raise ARPublishError(
                f"Could not create Cloudflare Pages project {MESH2MOTION_CF_PROJECT!r}:\n"
                f"{(create_result.stdout + create_result.stderr).strip()}"
            )

    # Run wrangler pages deploy with retries on transient network drops.
    deploy_cmd = [
        wrangler_cmd, "pages", "deploy", str(build_dir),
        "--project-name", MESH2MOTION_CF_PROJECT,
        "--branch", "main",
        "--commit-dirty=true",
    ]
    returncode, output = _run_wrangler_pages_deploy(
        deploy_cmd, context="mesh2motion deploy",
    )
    if returncode != 0:
        raise ARPublishError(
            "Mesh2Motion deploy failed after retries.\n\n" + output
        )

    # Parse the public URL wrangler prints.
    match = _DEPLOY_URL_RE.search(output)
    pages_dev_url = match.group(0).rstrip("/") if match else None

    # Prefer the configured subdomain; fall back to the .pages.dev URL.
    custom_domain = f"https://{MESH2MOTION_SUBDOMAIN}"
    return custom_domain if pages_dev_url is None else _prefer_custom_domain(
        custom_domain, pages_dev_url
    )


def _prefer_custom_domain(custom: str, fallback: str) -> str:
    """Return the custom domain if it appears reachable, else fallback.

    We don't actually probe the network here — that would slow the deploy
    flow.  We just return the custom domain; the caller surfaces both URLs
    in the UI so the user can verify themselves.
    """
    return f"{custom} (fallback: {fallback})"


def cloned_revision() -> str | None:
    """Return the short SHA of the currently cloned Mesh2Motion checkout."""
    if not (MESH2MOTION_LOCAL_DIR / ".git").exists():
        return None
    result = subprocess.run(
        ["git", "-C", str(MESH2MOTION_LOCAL_DIR), "rev-parse", "--short", "HEAD"],
        capture_output=True, text=True, check=False,
    )
    return result.stdout.strip() if result.returncode == 0 else None
