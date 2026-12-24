# /// script
# requires-python = ">=3.10"
# dependencies = []
# ///
"""
Hello World: Git, GitHub & Google Antigravity for VS Code
=========================================================
A single-file, uv-callable Tkinter app for Windows 11 that introduces
Git, GitHub, and the Google Antigravity plugin for VS Code.

Run with:
    uv run hello_git_antigravity.py
"""

from __future__ import annotations

import ctypes
import math
import os
from pathlib import Path
import re
import shutil
import struct
import subprocess
import sys
import tkinter as tk
from tkinter import messagebox, ttk
import webbrowser
import xml.etree.ElementTree as ET
import zlib

# ---------------------------------------------------------------------------
# Inlined SVG Icon (parsed and rasterized to PNG in pure Python for Tkinter)
# ---------------------------------------------------------------------------
ICON_SVG = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64" width="64" height="64" role="img" aria-label="Hello GitHub Favicon">
  
  <rect x="2" y="2" width="60" height="60" rx="16" fill="#0d1117" stroke="#30363d" stroke-width="2" />

  
  <path d="M18 18h28a6 6 0 0 1 6 6v14a6 6 0 0 1-6 6H29l-9 7v-7h-2a6 6 0 0 1-6-6V24a6 6 0 0 1 6-6z" fill="#161b22" stroke="#f0f6fc" stroke-width="3" stroke-linejoin="round" />

  
  <path d="M25 26v10M25 36c0-4 14-4 14-10" fill="none" stroke="#3fb950" stroke-width="3" stroke-linecap="round" />
  <circle cx="25" cy="26" r="3" fill="#3fb950" />
  <circle cx="25" cy="36" r="3" fill="#f0f6fc" />
  <circle cx="39" cy="26" r="3" fill="#3fb950" />
</svg>"""


# ---------------------------------------------------------------------------
# Pure-Python SVG -> PNG Rasterizer (zero external dependencies)
# ---------------------------------------------------------------------------
def _parse_hex_color(value: str | None) -> tuple[int, int, int] | None:
    if not value or value.strip().lower() == "none":
        return None
    hex_str = value.strip().lstrip("#")
    if len(hex_str) == 3:
        hex_str = "".join(c * 2 for c in hex_str)
    return (int(hex_str[0:2], 16), int(hex_str[2:4], 16), int(hex_str[4:6], 16))


def _arc_to_points(
    x1: float,
    y1: float,
    rx: float,
    ry: float,
    phi_deg: float,
    large_arc: int,
    sweep: int,
    x2: float,
    y2: float,
    steps: int = 16,
) -> list[tuple[float, float]]:
    """Convert an SVG elliptical arc command into polyline points."""
    if rx == 0 or ry == 0:
        return [(x2, y2)]
    rx, ry = abs(rx), abs(ry)
    phi = math.radians(phi_deg % 360.0)
    cos_p, sin_p = math.cos(phi), math.sin(phi)

    dx2, dy2 = (x1 - x2) / 2.0, (y1 - y2) / 2.0
    x1p = cos_p * dx2 + sin_p * dy2
    y1p = -sin_p * dx2 + cos_p * dy2

    lam = (x1p * x1p) / (rx * rx) + (y1p * y1p) / (ry * ry)
    if lam > 1.0:
        scale = math.sqrt(lam)
        rx *= scale
        ry *= scale

    num = max(0.0, rx * rx * ry * ry - rx * rx * y1p * y1p - ry * ry * x1p * x1p)
    den = rx * rx * y1p * y1p + ry * ry * x1p * x1p
    factor = math.sqrt(num / den) if den > 1e-12 else 0.0
    if large_arc == sweep:
        factor = -factor

    cxp = factor * (rx * y1p / ry)
    cyp = factor * (-ry * x1p / rx)

    cx = cos_p * cxp - sin_p * cyp + (x1 + x2) / 2.0
    cy = sin_p * cxp + cos_p * cyp + (y1 + y2) / 2.0

    def _angle(ux: float, uy: float, vx: float, vy: float) -> float:
        dot = ux * vx + uy * vy
        mag = math.hypot(ux, uy) * math.hypot(vx, vy)
        ang = math.acos(max(-1.0, min(1.0, dot / mag))) if mag > 1e-12 else 0.0
        return -ang if (ux * vy - uy * vx) < 0 else ang

    ux, uy = (x1p - cxp) / rx, (y1p - cyp) / ry
    vx, vy = (-x1p - cxp) / rx, (-y1p - cyp) / ry
    theta1 = _angle(1.0, 0.0, ux, uy)
    dtheta = _angle(ux, uy, vx, vy)

    if not sweep and dtheta > 0:
        dtheta -= 2.0 * math.pi
    elif sweep and dtheta < 0:
        dtheta += 2.0 * math.pi

    pts: list[tuple[float, float]] = []
    for i in range(1, steps + 1):
        t = theta1 + dtheta * (i / steps)
        ct, st = math.cos(t), math.sin(t)
        px = cos_p * rx * ct - sin_p * ry * st + cx
        py = sin_p * rx * ct + cos_p * ry * st + cy
        pts.append((px, py))
    return pts


def _parse_svg_path(d: str) -> list[tuple[list[tuple[float, float]], bool]]:
    """Parse an SVG path 'd' attribute into a list of (points, is_closed) subpaths."""
    tokens = re.findall(r"[a-zA-Z]|[-+]?(?:\d*\.\d+|\d+)(?:[eE][-+]?\d+)?", d)
    subpaths: list[tuple[list[tuple[float, float]], bool]] = []
    cur_pts: list[tuple[float, float]] = []
    cx = cy = sx = sy = 0.0
    cmd = ""
    i = 0

    def next_float() -> float:
        nonlocal i
        val = float(tokens[i])
        i += 1
        return val

    while i < len(tokens):
        if tokens[i].isalpha():
            cmd = tokens[i]
            i += 1
            if cmd in ("Z", "z"):
                if cur_pts:
                    subpaths.append((cur_pts, True))
                    cur_pts = []
                cx, cy = sx, sy
                continue

        if cmd in ("M", "m"):
            if cur_pts:
                subpaths.append((cur_pts, False))
                cur_pts = []
            x, y = next_float(), next_float()
            if cmd == "m":
                x, y = cx + x, cy + y
            cx, cy = sx, sy = x, y
            cur_pts = [(cx, cy)]
            cmd = "L" if cmd == "M" else "l"
        elif cmd in ("L", "l"):
            x, y = next_float(), next_float()
            if cmd == "l":
                x, y = cx + x, cy + y
            cx, cy = x, y
            cur_pts.append((cx, cy))
        elif cmd in ("H", "h"):
            x = next_float()
            cx = cx + x if cmd == "h" else x
            cur_pts.append((cx, cy))
        elif cmd in ("V", "v"):
            y = next_float()
            cy = cy + y if cmd == "v" else y
            cur_pts.append((cx, cy))
        elif cmd in ("C", "c"):
            x1, y1 = next_float(), next_float()
            x2, y2 = next_float(), next_float()
            x, y = next_float(), next_float()
            if cmd == "c":
                x1, y1 = cx + x1, cy + y1
                x2, y2 = cx + x2, cy + y2
                x, y = cx + x, cy + y
            steps = 24
            for step in range(1, steps + 1):
                t = step / steps
                mt = 1.0 - t
                px = mt**3 * cx + 3 * mt**2 * t * x1 + 3 * mt * t**2 * x2 + t**3 * x
                py = mt**3 * cy + 3 * mt**2 * t * y1 + 3 * mt * t**2 * y2 + t**3 * y
                cur_pts.append((px, py))
            cx, cy = x, y
        elif cmd in ("A", "a"):
            rx, ry = next_float(), next_float()
            x_rot = next_float()
            large_arc, sweep = int(next_float()), int(next_float())
            x, y = next_float(), next_float()
            if cmd == "a":
                x, y = cx + x, cy + y
            cur_pts.extend(_arc_to_points(cx, cy, rx, ry, x_rot, large_arc, sweep, x, y))
            cx, cy = x, y
        else:
            break

    if cur_pts:
        subpaths.append((cur_pts, False))
    return subpaths


def _point_seg_dist(
    px: float, py: float, ax: float, ay: float, bx: float, by: float
) -> float:
    dx, dy = bx - ax, by - ay
    len_sq = dx * dx + dy * dy
    if len_sq == 0.0:
        return math.hypot(px - ax, py - ay)
    t = max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / len_sq))
    return math.hypot(px - (ax + t * dx), py - (ay + t * dy))


def _point_in_polygon(px: float, py: float, pts: list[tuple[float, float]]) -> bool:
    inside = False
    n = len(pts)
    j = n - 1
    for i in range(n):
        xi, yi = pts[i]
        xj, yj = pts[j]
        if ((yi > py) != (yj > py)) and (
            px < (xj - xi) * (py - yi) / (yj - yi) + xi
        ):
            inside = not inside
        j = i
    return inside


def _rounded_rect_sdf(
    px: float, py: float, x: float, y: float, w: float, h: float, r: float
) -> float:
    cx, cy = x + w / 2.0, y + h / 2.0
    hx, hy = w / 2.0 - r, h / 2.0 - r
    qx = abs(px - cx) - hx
    qy = abs(py - cy) - hy
    return math.hypot(max(qx, 0.0), max(qy, 0.0)) + min(max(qx, qy), 0.0) - r


def _blend_pixel(
    buf: bytearray, idx: int, rgb: tuple[int, int, int], alpha: float
) -> None:
    if alpha <= 0.0:
        return
    a = min(1.0, alpha)
    da = buf[idx + 3] / 255.0
    out_a = a + da * (1.0 - a)
    if out_a <= 1e-6:
        return
    for c in range(3):
        src = rgb[c] / 255.0
        dst = buf[idx + c] / 255.0
        out = (src * a + dst * da * (1.0 - a)) / out_a
        buf[idx + c] = int(round(out * 255.0))
    buf[idx + 3] = int(round(out_a * 255.0))


def _encode_png(width: int, height: int, rgba: bytearray) -> bytes:
    def chunk(tag: bytes, data: bytes) -> bytes:
        return (
            struct.pack("!I", len(data))
            + tag
            + data
            + struct.pack("!I", zlib.crc32(tag + data) & 0xFFFFFFFF)
        )

    raw = bytearray()
    stride = width * 4
    for y in range(height):
        raw.append(0)  # filter type 0 (None)
        raw.extend(rgba[y * stride : (y + 1) * stride])

    ihdr = struct.pack("!IIBBBBB", width, height, 8, 6, 0, 0, 0)
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", ihdr)
        + chunk(b"IDAT", zlib.compress(bytes(raw), 9))
        + chunk(b"IEND", b"")
    )


def render_svg_to_png_bytes(svg_text: str, size: int = 64) -> bytes:
    """Parse the inlined SVG XML and rasterize it into anti-aliased PNG bytes."""
    root = ET.fromstring(svg_text)
    view_box = root.attrib.get("viewBox", "0 0 64 64").split()
    vb_x, vb_y, vb_w, vb_h = (float(v) for v in view_box)
    scale_x, scale_y = vb_w / size, vb_h / size
    aa_px = max(scale_x, scale_y)  # 1 output pixel in SVG units

    buf = bytearray(size * size * 4)

    for elem in root:
        tag = elem.tag.split("}")[-1]
        fill = _parse_hex_color(elem.attrib.get("fill"))
        stroke = _parse_hex_color(elem.attrib.get("stroke"))
        sw = float(elem.attrib.get("stroke-width", "0")) / 2.0

        if tag == "rect":
            rx = float(elem.attrib.get("x", "0"))
            ry = float(elem.attrib.get("y", "0"))
            rw = float(elem.attrib.get("width", "0"))
            rh = float(elem.attrib.get("height", "0"))
            rad = float(elem.attrib.get("rx", "0"))
            for py in range(size):
                sy = vb_y + (py + 0.5) * scale_y
                for px in range(size):
                    sx = vb_x + (px + 0.5) * scale_x
                    d = _rounded_rect_sdf(sx, sy, rx, ry, rw, rh, rad)
                    idx = (py * size + px) * 4
                    if fill is not None:
                        cov = max(0.0, min(1.0, 0.5 - d / aa_px))
                        _blend_pixel(buf, idx, fill, cov)
                    if stroke is not None and sw > 0:
                        sd = abs(d) - sw
                        cov = max(0.0, min(1.0, 0.5 - sd / aa_px))
                        _blend_pixel(buf, idx, stroke, cov)

        elif tag == "circle":
            cx = float(elem.attrib.get("cx", "0"))
            cy = float(elem.attrib.get("cy", "0"))
            r = float(elem.attrib.get("r", "0"))
            for py in range(size):
                sy = vb_y + (py + 0.5) * scale_y
                for px in range(size):
                    sx = vb_x + (px + 0.5) * scale_x
                    d = math.hypot(sx - cx, sy - cy) - r
                    idx = (py * size + px) * 4
                    if fill is not None:
                        cov = max(0.0, min(1.0, 0.5 - d / aa_px))
                        _blend_pixel(buf, idx, fill, cov)
                    if stroke is not None and sw > 0:
                        sd = abs(d) - sw
                        cov = max(0.0, min(1.0, 0.5 - sd / aa_px))
                        _blend_pixel(buf, idx, stroke, cov)

        elif tag == "path":
            subpaths = _parse_svg_path(elem.attrib.get("d", ""))
            segments_per_sub: list[
                tuple[list[tuple[float, float, float, float]], list[tuple[float, float]], bool]
            ] = []
            for pts, closed in subpaths:
                segs: list[tuple[float, float, float, float]] = []
                for k in range(len(pts) - 1):
                    segs.append((pts[k][0], pts[k][1], pts[k + 1][0], pts[k + 1][1]))
                if closed and len(pts) > 2:
                    segs.append((pts[-1][0], pts[-1][1], pts[0][0], pts[0][1]))
                segments_per_sub.append((segs, pts, closed))

            for py in range(size):
                sy = vb_y + (py + 0.5) * scale_y
                for px in range(size):
                    sx = vb_x + (px + 0.5) * scale_x
                    idx = (py * size + px) * 4
                    min_dist = 1e9
                    inside_any = False
                    for segs, pts, closed in segments_per_sub:
                        for ax, ay, bx, by in segs:
                            dist = _point_seg_dist(sx, sy, ax, ay, bx, by)
                            if dist < min_dist:
                                min_dist = dist
                        if closed and fill is not None and _point_in_polygon(sx, sy, pts):
                            inside_any = not inside_any

                    if fill is not None:
                        signed = -min_dist if inside_any else min_dist
                        cov = max(0.0, min(1.0, 0.5 - signed / aa_px))
                        _blend_pixel(buf, idx, fill, cov)
                    if stroke is not None and sw > 0:
                        sd = min_dist - sw
                        cov = max(0.0, min(1.0, 0.5 - sd / aa_px))
                        _blend_pixel(buf, idx, stroke, cov)

    return _encode_png(size, size, buf)


def render_svg_to_ico_bytes(
    svg_text: str, sizes: tuple[int, ...] = (64, 48, 32, 16)
) -> bytes:
    """Wrap multi-size PNGs rendered from the inline SVG into a valid Windows .ico file."""
    images = [(sz, render_svg_to_png_bytes(svg_text, size=sz)) for sz in sizes]
    header = struct.pack("<HHH", 0, 1, len(images))  # reserved=0, type=1 (ICO), count
    offset = 6 + 16 * len(images)
    entries = bytearray()
    payload = bytearray()
    for sz, png in images:
        dim = 0 if sz >= 256 else sz
        entries.extend(struct.pack("<BBBBHHII", dim, dim, 0, 0, 1, 32, len(png), offset))
        payload.extend(png)
        offset += len(png)
    return header + bytes(entries) + bytes(payload)


def install_windows_shortcuts(
    desktop: bool = True, start_menu: bool = True
) -> list[Path]:
    """Create clickable Windows 11 Desktop and/or Start Menu shortcuts using the inline SVG icon."""
    if sys.platform != "win32":
        raise RuntimeError("Windows shortcuts can only be created on Windows.")

    app_data_dir = Path(os.environ.get("LOCALAPPDATA", Path.home())) / "HelloGitAntigravity"
    app_data_dir.mkdir(parents=True, exist_ok=True)
    ico_path = app_data_dir / "hello_git_antigravity.ico"
    ico_path.write_bytes(render_svg_to_ico_bytes(ICON_SVG))

    # Prefer the uv-installed GUI launcher if available; otherwise fall back to pythonw + script
    installed_exe = shutil.which("hello-git-antigravity")
    if installed_exe:
        target_path = str(Path(installed_exe).resolve())
        arguments = ""
        working_dir = str(Path.home())
    else:
        py_exe = Path(sys.executable)
        pyw_exe = py_exe.with_name("pythonw.exe")
        target_path = str(pyw_exe if pyw_exe.exists() else py_exe)
        script_path = Path(__file__).resolve()
        arguments = f'"{script_path}"'
        working_dir = str(script_path.parent)

    destinations: list[Path] = []
    if desktop:
        destinations.append(Path.home() / "Desktop" / "Hello Git Antigravity.lnk")
    if start_menu:
        roaming = Path(os.environ.get("APPDATA", Path.home() / "AppData" / "Roaming"))
        destinations.append(
            roaming
            / "Microsoft"
            / "Windows"
            / "Start Menu"
            / "Programs"
            / "Hello Git Antigravity.lnk"
        )

    def _ps_quote(text: str) -> str:
        return "'" + text.replace("'", "''") + "'"

    ps_lines = ["$ws = New-Object -ComObject WScript.Shell"]
    for lnk_path in destinations:
        lnk_path.parent.mkdir(parents=True, exist_ok=True)
        ps_lines.extend(
            [
                f"$sc = $ws.CreateShortcut({_ps_quote(str(lnk_path))})",
                f"$sc.TargetPath = {_ps_quote(target_path)}",
                f"$sc.Arguments = {_ps_quote(arguments)}",
                f"$sc.WorkingDirectory = {_ps_quote(working_dir)}",
                f"$sc.IconLocation = {_ps_quote(str(ico_path) + ',0')}",
                "$sc.Description = 'Hello World: Git, GitHub & Google Antigravity'",
                "$sc.Save()",
            ]
        )

    creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    res = subprocess.run(
        ["powershell", "-NoProfile", "-Command", "; ".join(ps_lines)],
        capture_output=True,
        text=True,
        timeout=15,
        creationflags=creationflags,
    )
    if res.returncode != 0:
        raise RuntimeError((res.stderr or res.stdout).strip() or "Failed to create shortcuts.")
    return destinations


# ---------------------------------------------------------------------------
# Educational Content Data
# ---------------------------------------------------------------------------
GIT_COMMANDS = [
    (
        "git init",
        "Initialize a new local Git repository in the current folder.",
        "Run this once inside a new project folder so Git starts tracking changes.",
        None,
    ),
    (
        "git status",
        "Show modified, staged, and untracked files plus your current branch.",
        "Your #1 everyday command — run it whenever you want to know what is going on.",
        ["git", "status"],
    ),
    (
        "git add .",
        "Stage all new and modified files for the next commit.",
        "Think of staging as placing items into a shipping box before sealing it.",
        None,
    ),
    (
        'git commit -m "Initial commit"',
        "Save a permanent snapshot of staged files in your local Git history.",
        "Commit often with short, clear messages so you can always revert safely.",
        None,
    ),
    (
        "git diff",
        "Inspect exact line-by-line changes not yet staged.",
        "Ideal for reviewing edits made by yourself or by Google Antigravity.",
        ["git", "diff", "--stat"],
    ),
    (
        "git log --oneline -n 10",
        "View a compact history of your recent commits.",
        "Each commit has a short hash you can inspect or restore at any time.",
        ["git", "log", "--oneline", "-n", "10"],
    ),
    (
        "git switch -c feature/my-idea",
        "Create and switch to a new branch for an experiment or feature.",
        "Branches let you try ideas without risking your working 'main' branch.",
        None,
    ),
    (
        "git branch -a",
        "List all local and remote branches.",
        "The branch marked with '*' is the one you are currently working on.",
        ["git", "branch", "-a"],
    ),
]

GITHUB_STEPS = [
    (
        "1. Create an empty repository on GitHub",
        "Go to github.com/new, enter a name (e.g. hello-git-antigravity), leave it empty, and click Create repository.",
        "https://github.com/new",
    ),
    (
        "2. Rename your default branch to main",
        "Ensure your local default branch matches GitHub's modern 'main' convention.",
        "git branch -M main",
    ),
    (
        "3. Connect your local repo to GitHub",
        "Link your local folder to the remote GitHub URL (replace <USER> with your GitHub username).",
        "git remote add origin https://github.com/<USER>/hello-git-antigravity.git",
    ),
    (
        "4. Push your commits to GitHub",
        "Upload your local commits to GitHub and set upstream tracking for future pushes.",
        "git push -u origin main",
    ),
    (
        "5. Pull updates & collaborate with Pull Requests",
        "Fetch and merge remote changes, or open a Pull Request on GitHub to review a feature branch before merging.",
        "git pull origin main",
    ),
]

ANTIGRAVITY_PROMPTS = [
    (
        "Explain the inline SVG renderer",
        "Explain how render_svg_to_png_bytes in hello_git_antigravity.py converts the inlined SVG into a Tkinter window icon.",
    ),
    (
        "Add a .gitignore generator button",
        "Add a button to hello_git_antigravity.py that creates a clean Python .gitignore file in the current folder if one doesn't exist.",
    ),
    (
        "Create a project README",
        "Create a concise README.md in this folder explaining how to run hello_git_antigravity.py with uv on Windows 11.",
    ),
    (
        "Add a Light / Dark theme toggle",
        "Add a Light / Dark theme toggle button in the header of hello_git_antigravity.py.",
    ),
]


# ---------------------------------------------------------------------------
# Shell Helper (safe, read-only checks)
# ---------------------------------------------------------------------------
def run_cmd_capture(args: list[str], cwd: str | None = None) -> tuple[bool, str]:
    try:
        creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        res = subprocess.run(
            args,
            cwd=cwd,
            capture_output=True,
            text=True,
            timeout=5,
            creationflags=creationflags,
        )
        out = (res.stdout or res.stderr).strip()
        return res.returncode == 0, out or "(no output)"
    except FileNotFoundError:
        return False, f"'{args[0]}' not found in PATH"
    except Exception as exc:
        return False, str(exc)


# ---------------------------------------------------------------------------
# Main Tkinter Application
# ---------------------------------------------------------------------------
class HelloGitAntigravityApp(tk.Tk):
    # GitHub Dark palette matching the inlined SVG icon
    BG = "#0d1117"
    CARD = "#161b22"
    CARD_ALT = "#1f242c"
    BORDER = "#30363d"
    FG = "#f0f6fc"
    MUTED = "#8b949e"
    GREEN = "#3fb950"
    GREEN_DARK = "#238636"
    BLUE = "#58a6ff"
    YELLOW = "#d29922"

    def __init__(self) -> None:
        super().__init__()
        self.title("Hello World — Git, GitHub & Google Antigravity")
        self.geometry("920x660")
        self.minsize(780, 560)
        self.configure(bg=self.BG)

        # Render inlined SVG once for both the window icon and the header logo
        icon_png = render_svg_to_png_bytes(ICON_SVG, size=64)
        self._icon_photo = tk.PhotoImage(data=icon_png)
        self.iconphoto(True, self._icon_photo)

        header_png = render_svg_to_png_bytes(ICON_SVG, size=48)
        self._header_photo = tk.PhotoImage(data=header_png)

        self._configure_styles()
        self._build_header()
        self._build_tabs()
        self._build_statusbar()
        self._refresh_environment()

    def _configure_styles(self) -> None:
        style = ttk.Style(self)
        style.theme_use("clam")

        style.configure("TFrame", background=self.BG)
        style.configure("Card.TFrame", background=self.CARD)
        style.configure(
            "TNotebook",
            background=self.BG,
            borderwidth=0,
            tabmargins=(8, 4, 8, 0),
        )
        style.configure(
            "TNotebook.Tab",
            background=self.CARD,
            foreground=self.MUTED,
            padding=(14, 8),
            font=("Segoe UI", 10, "bold"),
            borderwidth=0,
        )
        style.map(
            "TNotebook.Tab",
            background=[("selected", self.CARD_ALT), ("active", self.CARD_ALT)],
            foreground=[("selected", self.FG), ("active", self.FG)],
        )

    def _copy_to_clipboard(self, text: str, label: str = "Copied to clipboard") -> None:
        self.clipboard_clear()
        self.clipboard_append(text)
        self.update_idletasks()
        self.set_status(f"{label}: {text[:70]}")

    def set_status(self, message: str) -> None:
        self._status_var.set(message)

    # -- Header -------------------------------------------------------------
    def _build_header(self) -> None:
        header = tk.Frame(self, bg=self.CARD, highlightbackground=self.BORDER, highlightthickness=1)
        header.pack(fill="x", padx=14, pady=(14, 8))

        logo = tk.Label(header, image=self._header_photo, bg=self.CARD)
        logo.pack(side="left", padx=(14, 12), pady=12)

        title_box = tk.Frame(header, bg=self.CARD)
        title_box.pack(side="left", fill="x", expand=True, pady=10)

        tk.Label(
            title_box,
            text="Hello World: Git, GitHub & Google Antigravity",
            font=("Segoe UI", 15, "bold"),
            bg=self.CARD,
            fg=self.FG,
            anchor="w",
        ).pack(fill="x")

        tk.Label(
            title_box,
            text="Single-file uv + Tkinter starter app on Windows 11  •  Inline SVG Icon",
            font=("Segoe UI", 9),
            bg=self.CARD,
            fg=self.MUTED,
            anchor="w",
        ).pack(fill="x", pady=(2, 0))

        tk.Button(
            header,
            text="Create Windows Shortcut",
            command=self._create_shortcuts,
            font=("Segoe UI", 9, "bold"),
            bg=self.GREEN_DARK,
            fg=self.FG,
            activebackground=self.GREEN,
            activeforeground=self.BG,
            relief="flat",
            padx=12,
            pady=5,
            cursor="hand2",
        ).pack(side="right", padx=(6, 14))

        badge = tk.Label(
            header,
            text=" uv run ready ",
            font=("Consolas", 9, "bold"),
            bg=self.CARD_ALT,
            fg=self.GREEN,
            padx=8,
            pady=4,
        )
        badge.pack(side="right", padx=(14, 0))

    # -- Tabs ---------------------------------------------------------------
    def _build_tabs(self) -> None:
        self._notebook = ttk.Notebook(self)
        self._notebook.pack(fill="both", expand=True, padx=14, pady=4)

        self._tab_hello = tk.Frame(self._notebook, bg=self.BG)
        self._tab_git = tk.Frame(self._notebook, bg=self.BG)
        self._tab_github = tk.Frame(self._notebook, bg=self.BG)
        self._tab_ag = tk.Frame(self._notebook, bg=self.BG)

        self._notebook.add(self._tab_hello, text="  1. Hello World & Setup  ")
        self._notebook.add(self._tab_git, text="  2. Git (Local)  ")
        self._notebook.add(self._tab_github, text="  3. GitHub (Remote)  ")
        self._notebook.add(self._tab_ag, text="  4. Antigravity + VS Code  ")

        self._build_hello_tab()
        self._build_git_tab()
        self._build_github_tab()
        self._build_antigravity_tab()

    # -- Tab 1: Hello World & Live Environment ------------------------------
    def _build_hello_tab(self) -> None:
        # Greeting card
        greet_card = self._make_card(self._tab_hello, "Interactive Hello World")
        greet_card.pack(fill="x", padx=6, pady=(10, 8))

        row = tk.Frame(greet_card, bg=self.CARD)
        row.pack(fill="x", padx=12, pady=(4, 8))

        tk.Label(row, text="Your name:", font=("Segoe UI", 10), bg=self.CARD, fg=self.MUTED).pack(
            side="left"
        )
        self._name_var = tk.StringVar(value=os.environ.get("USERNAME", "Developer"))
        entry = tk.Entry(
            row,
            textvariable=self._name_var,
            font=("Segoe UI", 10),
            bg=self.BG,
            fg=self.FG,
            insertbackground=self.FG,
            relief="flat",
            highlightbackground=self.BORDER,
            highlightthickness=1,
            width=26,
        )
        entry.pack(side="left", padx=8, ipady=4)
        entry.bind("<Return>", lambda _e: self._say_hello())

        tk.Button(
            row,
            text="Say Hello!",
            command=self._say_hello,
            font=("Segoe UI", 9, "bold"),
            bg=self.GREEN_DARK,
            fg=self.FG,
            activebackground=self.GREEN,
            activeforeground=self.BG,
            relief="flat",
            padx=14,
            pady=4,
            cursor="hand2",
        ).pack(side="left")

        self._greeting_var = tk.StringVar(
            value=f"Hello, {self._name_var.get()}! Ready to explore Git, GitHub & Antigravity."
        )
        tk.Label(
            greet_card,
            textvariable=self._greeting_var,
            font=("Segoe UI", 11, "bold"),
            bg=self.CARD,
            fg=self.GREEN,
            anchor="w",
        ).pack(fill="x", padx=12, pady=(0, 10))

        # Two-column bottom section: Environment Check + Learning Checklist
        cols = tk.Frame(self._tab_hello, bg=self.BG)
        cols.pack(fill="both", expand=True, padx=6, pady=(0, 8))

        env_card = self._make_card(cols, "Windows 11 Environment Check")
        env_card.pack(side="left", fill="both", expand=True, padx=(0, 6))

        self._env_text = tk.Text(
            env_card,
            font=("Consolas", 9),
            bg=self.BG,
            fg=self.FG,
            relief="flat",
            height=11,
            padx=10,
            pady=8,
            state="disabled",
            wrap="word",
        )
        self._env_text.pack(fill="both", expand=True, padx=12, pady=(4, 8))

        tk.Button(
            env_card,
            text="Refresh Environment",
            command=self._refresh_environment,
            font=("Segoe UI", 9),
            bg=self.CARD_ALT,
            fg=self.FG,
            activebackground=self.BORDER,
            activeforeground=self.FG,
            relief="flat",
            padx=12,
            pady=4,
            cursor="hand2",
        ).pack(anchor="e", padx=12, pady=(0, 10))

        # Checklist card
        check_card = self._make_card(cols, "Your First-Time Checklist")
        check_card.pack(side="right", fill="both", expand=True, padx=(6, 0))

        items = [
            "Run this app with: uv run hello_git_antigravity.py",
            "Initialize Git in this folder (git init)",
            "Stage and make your first commit (git add . / git commit)",
            "Create a GitHub repo and push your main branch",
            "Open this folder in VS Code with Google Antigravity",
            "Ask Antigravity to add a feature, then check git diff!",
        ]
        self._check_vars: list[tk.BooleanVar] = []
        for idx, text in enumerate(items):
            var = tk.BooleanVar(value=(idx == 0))
            self._check_vars.append(var)
            cb = tk.Checkbutton(
                check_card,
                text=text,
                variable=var,
                command=self._update_checklist_progress,
                font=("Segoe UI", 9),
                bg=self.CARD,
                fg=self.FG,
                selectcolor=self.BG,
                activebackground=self.CARD,
                activeforeground=self.FG,
                anchor="w",
                wraplength=360,
                justify="left",
            )
            cb.pack(fill="x", padx=12, pady=3)

        self._progress_var = tk.StringVar()
        tk.Label(
            check_card,
            textvariable=self._progress_var,
            font=("Segoe UI", 9, "bold"),
            bg=self.CARD,
            fg=self.BLUE,
            anchor="w",
        ).pack(fill="x", padx=12, pady=(8, 10))
        self._update_checklist_progress()

    def _say_hello(self) -> None:
        name = self._name_var.get().strip() or "World"
        self._greeting_var.set(
            f"Hello, {name}! Welcome to Git, GitHub, and Google Antigravity in VS Code."
        )
        self.set_status(f"Greeted {name}")

    def _create_shortcuts(self) -> None:
        try:
            created = install_windows_shortcuts(desktop=True, start_menu=True)
        except Exception as exc:
            messagebox.showerror("Shortcut Error", str(exc), parent=self)
            self.set_status("Could not create Windows shortcuts.")
            return
        paths_text = "\n".join(f"• {p}" for p in created)
        messagebox.showinfo(
            "Windows Shortcuts Created",
            f"Clickable shortcuts with your SVG icon were created at:\n\n{paths_text}\n\n"
            "You can also search 'Hello Git Antigravity' in the Start Menu and pin it to your Taskbar!",
            parent=self,
        )
        self.set_status("Created Desktop & Start Menu shortcuts.")

    def _update_checklist_progress(self) -> None:
        done = sum(1 for v in self._check_vars if v.get())
        total = len(self._check_vars)
        self._progress_var.set(f"Progress: {done} / {total} completed")

    def _refresh_environment(self) -> None:
        cwd = os.getcwd()
        ok_uv, uv_ver = run_cmd_capture(["uv", "--version"])
        ok_git, git_ver = run_cmd_capture(["git", "--version"])
        ok_repo, branch = run_cmd_capture(["git", "rev-parse", "--abbrev-ref", "HEAD"], cwd=cwd)
        ok_remote, remote = run_cmd_capture(["git", "remote", "get-url", "origin"], cwd=cwd)

        lines = [
            f"Python  : {sys.version.split()[0]} (Tk {tk.TkVersion})",
            f"uv      : {uv_ver if ok_uv else 'Not found'}",
            f"Git     : {git_ver if ok_git else 'Not found'}",
            f"Folder  : {cwd}",
            f"Git Repo: {'Yes (branch: ' + branch + ')' if ok_repo else 'Not initialized yet (run git init)'}",
            f"Origin  : {remote if ok_remote else 'No GitHub remote configured yet'}",
        ]
        self._env_text.configure(state="normal")
        self._env_text.delete("1.0", "end")
        self._env_text.insert("1.0", "\n".join(lines))
        self._env_text.configure(state="disabled")
        self.set_status("Environment status refreshed.")

    # -- Tab 2: Git Basics (Local) ------------------------------------------
    def _build_git_tab(self) -> None:
        flow_card = self._make_card(self._tab_git, "Mental Model: How Local Git Works")
        flow_card.pack(fill="x", padx=6, pady=(10, 8))
        tk.Label(
            flow_card,
            text="  Working Folder (edit files)  --->  git add  --->  Staging Area  --->  git commit  --->  Local Git History (.git)",
            font=("Consolas", 9, "bold"),
            bg=self.CARD,
            fg=self.GREEN,
            anchor="w",
        ).pack(fill="x", padx=12, pady=(2, 10))

        body = tk.Frame(self._tab_git, bg=self.BG)
        body.pack(fill="both", expand=True, padx=6, pady=(0, 8))

        # Left list of commands
        left = self._make_card(body, "Essential Commands (Click to Inspect)")
        left.pack(side="left", fill="y", padx=(0, 6))

        self._git_listbox = tk.Listbox(
            left,
            font=("Consolas", 10),
            bg=self.BG,
            fg=self.FG,
            selectbackground=self.GREEN_DARK,
            selectforeground=self.FG,
            relief="flat",
            width=30,
            activestyle="none",
        )
        self._git_listbox.pack(fill="both", expand=True, padx=10, pady=(4, 10))
        for cmd, _, _, _ in GIT_COMMANDS:
            self._git_listbox.insert("end", f" {cmd}")
        self._git_listbox.bind("<<ListboxSelect>>", self._on_git_select)

        # Right details + safe runner
        right = self._make_card(body, "Command Details & Safe Preview")
        right.pack(side="right", fill="both", expand=True, padx=(6, 0))

        self._git_cmd_var = tk.StringVar()
        tk.Label(
            right,
            textvariable=self._git_cmd_var,
            font=("Consolas", 12, "bold"),
            bg=self.CARD,
            fg=self.BLUE,
            anchor="w",
        ).pack(fill="x", padx=12, pady=(6, 4))

        self._git_desc_var = tk.StringVar()
        tk.Label(
            right,
            textvariable=self._git_desc_var,
            font=("Segoe UI", 10),
            bg=self.CARD,
            fg=self.FG,
            anchor="w",
            wraplength=460,
            justify="left",
        ).pack(fill="x", padx=12, pady=(0, 4))

        self._git_tip_var = tk.StringVar()
        tk.Label(
            right,
            textvariable=self._git_tip_var,
            font=("Segoe UI", 9, "italic"),
            bg=self.CARD,
            fg=self.MUTED,
            anchor="w",
            wraplength=460,
            justify="left",
        ).pack(fill="x", padx=12, pady=(0, 8))

        btn_row = tk.Frame(right, bg=self.CARD)
        btn_row.pack(fill="x", padx=12, pady=(0, 8))

        tk.Button(
            btn_row,
            text="Copy Command",
            command=self._copy_selected_git_cmd,
            font=("Segoe UI", 9, "bold"),
            bg=self.GREEN_DARK,
            fg=self.FG,
            relief="flat",
            padx=12,
            pady=4,
            cursor="hand2",
        ).pack(side="left", padx=(0, 8))

        self._run_git_btn = tk.Button(
            btn_row,
            text="Run Safe Read-Only Preview",
            command=self._run_selected_git_cmd,
            font=("Segoe UI", 9),
            bg=self.CARD_ALT,
            fg=self.FG,
            relief="flat",
            padx=12,
            pady=4,
            cursor="hand2",
        )
        self._run_git_btn.pack(side="left")

        self._git_output = tk.Text(
            right,
            font=("Consolas", 9),
            bg=self.BG,
            fg=self.FG,
            relief="flat",
            height=9,
            padx=10,
            pady=8,
            state="disabled",
        )
        self._git_output.pack(fill="both", expand=True, padx=12, pady=(0, 10))

        self._git_listbox.selection_set(1)  # default to 'git status'
        self._on_git_select()

    def _on_git_select(self, _event: object = None) -> None:
        sel = self._git_listbox.curselection()
        if not sel:
            return
        idx = sel[0]
        cmd, desc, tip, safe_args = GIT_COMMANDS[idx]
        self._selected_git = (cmd, safe_args)
        self._git_cmd_var.set(cmd)
        self._git_desc_var.set(desc)
        self._git_tip_var.set(f"Tip: {tip}")
        if safe_args:
            self._run_git_btn.configure(state="normal")
        else:
            self._run_git_btn.configure(state="disabled")

    def _copy_selected_git_cmd(self) -> None:
        cmd, _ = self._selected_git
        self._copy_to_clipboard(cmd, "Copied Git command")

    def _run_selected_git_cmd(self) -> None:
        _, safe_args = self._selected_git
        if not safe_args:
            return
        ok, out = run_cmd_capture(safe_args, cwd=os.getcwd())
        prefix = "$ " + " ".join(safe_args) + "\n" + ("-" * 42) + "\n"
        self._git_output.configure(state="normal")
        self._git_output.delete("1.0", "end")
        self._git_output.insert("1.0", prefix + out)
        self._git_output.configure(state="disabled")
        self.set_status("Ran read-only command." if ok else "Command returned a non-zero exit code.")

    # -- Tab 3: GitHub (Remote) ---------------------------------------------
    def _build_github_tab(self) -> None:
        intro = self._make_card(self._tab_github, "Git vs. GitHub — What's the Difference?")
        intro.pack(fill="x", padx=6, pady=(10, 8))
        tk.Label(
            intro,
            text=(
                "• Git is the free tool installed on your Windows 11 PC that tracks file history locally.\n"
                "• GitHub is the cloud platform where you back up Git repositories, collaborate, and open Pull Requests."
            ),
            font=("Segoe UI", 10),
            bg=self.CARD,
            fg=self.FG,
            anchor="w",
            justify="left",
        ).pack(fill="x", padx=12, pady=(2, 10))

        steps_card = self._make_card(self._tab_github, "Publish This App to GitHub in 5 Steps")
        steps_card.pack(fill="both", expand=True, padx=6, pady=(0, 8))

        for title, desc, snippet in GITHUB_STEPS:
            row = tk.Frame(steps_card, bg=self.CARD_ALT, highlightbackground=self.BORDER, highlightthickness=1)
            row.pack(fill="x", padx=12, pady=4)

            text_col = tk.Frame(row, bg=self.CARD_ALT)
            text_col.pack(side="left", fill="x", expand=True, padx=10, pady=6)

            tk.Label(
                text_col,
                text=title,
                font=("Segoe UI", 10, "bold"),
                bg=self.CARD_ALT,
                fg=self.FG,
                anchor="w",
            ).pack(fill="x")
            tk.Label(
                text_col,
                text=desc,
                font=("Segoe UI", 9),
                bg=self.CARD_ALT,
                fg=self.MUTED,
                anchor="w",
                wraplength=600,
                justify="left",
            ).pack(fill="x")
            tk.Label(
                text_col,
                text=snippet,
                font=("Consolas", 9),
                bg=self.CARD_ALT,
                fg=self.GREEN,
                anchor="w",
            ).pack(fill="x", pady=(2, 0))

            if snippet.startswith("https://"):
                tk.Button(
                    row,
                    text="Open URL",
                    command=lambda u=snippet: webbrowser.open(u),
                    font=("Segoe UI", 9, "bold"),
                    bg=self.BLUE,
                    fg=self.BG,
                    relief="flat",
                    padx=10,
                    pady=4,
                    cursor="hand2",
                ).pack(side="right", padx=10)
            else:
                tk.Button(
                    row,
                    text="Copy",
                    command=lambda s=snippet: self._copy_to_clipboard(s, "Copied GitHub step"),
                    font=("Segoe UI", 9, "bold"),
                    bg=self.GREEN_DARK,
                    fg=self.FG,
                    relief="flat",
                    padx=12,
                    pady=4,
                    cursor="hand2",
                ).pack(side="right", padx=10)

    # -- Tab 4: Google Antigravity + VS Code --------------------------------
    def _build_antigravity_tab(self) -> None:
        workflow = self._make_card(
            self._tab_ag, "How Google Antigravity + VS Code + Git Work Together"
        )
        workflow.pack(fill="x", padx=6, pady=(10, 8))

        tips = (
            "1. Create a Git save point first: run 'git commit' before asking Antigravity for big edits.\n"
            "2. Open this project folder in VS Code and describe your goal in the Antigravity panel.\n"
            "3. Review every AI edit using VS Code's Source Control view (Ctrl+Shift+G) or 'git diff'.\n"
            "4. Run 'uv run hello_git_antigravity.py' to verify the change, then commit & push to GitHub.\n"
            "5. If an experiment goes sideways, undo cleanly with 'git restore .' — Git has your back!"
        )
        tk.Label(
            workflow,
            text=tips,
            font=("Segoe UI", 10),
            bg=self.CARD,
            fg=self.FG,
            anchor="w",
            justify="left",
        ).pack(fill="x", padx=12, pady=(4, 10))

        prompts_card = self._make_card(
            self._tab_ag, "Practice Prompts to Try in Google Antigravity (Copy & Paste)"
        )
        prompts_card.pack(fill="both", expand=True, padx=6, pady=(0, 8))

        for title, prompt in ANTIGRAVITY_PROMPTS:
            row = tk.Frame(
                prompts_card, bg=self.CARD_ALT, highlightbackground=self.BORDER, highlightthickness=1
            )
            row.pack(fill="x", padx=12, pady=5)

            col = tk.Frame(row, bg=self.CARD_ALT)
            col.pack(side="left", fill="x", expand=True, padx=10, pady=8)

            tk.Label(
                col,
                text=title,
                font=("Segoe UI", 10, "bold"),
                bg=self.CARD_ALT,
                fg=self.YELLOW,
                anchor="w",
            ).pack(fill="x")
            tk.Label(
                col,
                text=f'"{prompt}"',
                font=("Segoe UI", 9),
                bg=self.CARD_ALT,
                fg=self.FG,
                anchor="w",
                wraplength=640,
                justify="left",
            ).pack(fill="x", pady=(2, 0))

            tk.Button(
                row,
                text="Copy Prompt",
                command=lambda p=prompt: self._copy_to_clipboard(p, "Copied Antigravity prompt"),
                font=("Segoe UI", 9, "bold"),
                bg=self.GREEN_DARK,
                fg=self.FG,
                relief="flat",
                padx=12,
                pady=4,
                cursor="hand2",
            ).pack(side="right", padx=10)

    # -- Shared UI Helpers --------------------------------------------------
    def _make_card(self, parent: tk.Widget, title: str) -> tk.Frame:
        card = tk.Frame(
            parent, bg=self.CARD, highlightbackground=self.BORDER, highlightthickness=1
        )
        tk.Label(
            card,
            text=title,
            font=("Segoe UI", 10, "bold"),
            bg=self.CARD,
            fg=self.FG,
            anchor="w",
        ).pack(fill="x", padx=12, pady=(10, 4))
        return card

    def _build_statusbar(self) -> None:
        self._status_var = tk.StringVar(value="Ready.")
        bar = tk.Label(
            self,
            textvariable=self._status_var,
            font=("Segoe UI", 9),
            bg=self.CARD,
            fg=self.MUTED,
            anchor="w",
            padx=12,
            pady=5,
        )
        bar.pack(fill="x", side="bottom")


def _configure_windows_shell() -> None:
    """Improve HiDPI sharpness and custom taskbar icon display on Windows 11."""
    if sys.platform != "win32":
        return
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        pass
    try:
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(
            "hello.git.github.antigravity.demo"
        )
    except Exception:
        pass


def main() -> None:
    if "--install-shortcut" in sys.argv[1:]:
        created = install_windows_shortcuts(desktop=True, start_menu=True)
        for path in created:
            print(f"Created shortcut: {path}")
        return
    _configure_windows_shell()
    app = HelloGitAntigravityApp()
    app.mainloop()


if __name__ == "__main__":
    main()
