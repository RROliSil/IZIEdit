"""Print-ready PDF exporter with front/back alignment, 3mm Christmas border, and dashed cut-guides."""

from __future__ import annotations

import io
from typing import List, Sequence, Tuple

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageOps
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen import canvas

from birthday_composer import CARD_H, CARD_W, BirthdayComposer, BirthdayState
from image_composer import DollComposer, PhotoTransform
from templates_config import DollTemplate

CUT_MARGIN_MM = 3.0


def _pil_to_reader(img: Image.Image) -> ImageReader:
    """Convert a PIL RGBA image onto a white background as an in-memory PNG ImageReader."""
    white_bg = Image.new("RGB", img.size, (255, 255, 255))
    white_bg.paste(img, (0, 0), img)
    buf = io.BytesIO()
    white_bg.save(buf, format="PNG", dpi=(300, 300))
    buf.seek(0)
    return ImageReader(buf)


def _make_christmas_pattern(w: int, h: int) -> Image.Image:
    """Generate a festive Christmas tile pattern (soft stripes, holly berries, gold stars)."""
    tile_s = 64
    tile = Image.new("RGBA", (tile_s, tile_s), (245, 248, 242, 255))
    td = ImageDraw.Draw(tile)

    for k in range(-tile_s, tile_s * 2, 16):
        color = (225, 240, 226, 255) if (k // 16) % 2 == 0 else (250, 228, 228, 255)
        td.line([(k, 0), (k + tile_s, tile_s)], fill=color, width=6)

    for bx, by in [(14, 14), (46, 46)]:
        td.ellipse((bx - 3, by - 3, bx + 3, by + 3), fill=(198, 40, 40, 255))
        td.ellipse((bx + 2, by - 1, bx + 7, by + 4), fill=(211, 47, 47, 255))
        td.polygon([(bx - 5, by + 2), (bx - 1, by - 4), (bx - 8, by - 3)], fill=(46, 125, 50, 255))

    for sx, sy in [(46, 16), (16, 48)]:
        td.line([(sx - 4, sy), (sx + 4, sy)], fill=(245, 166, 35, 255), width=2)
        td.line([(sx, sy - 4), (sx, sy + 4)], fill=(245, 166, 35, 255), width=2)
        td.line([(sx - 2, sy - 2), (sx + 2, sy + 2)], fill=(255, 200, 60, 255), width=1)
        td.line([(sx - 2, sy + 2), (sx + 2, sy - 2)], fill=(255, 200, 60, 255), width=1)

    pat = Image.new("RGBA", (w, h))
    for y in range(0, h, tile_s):
        for x in range(0, w, tile_s):
            pat.paste(tile, (x, y))
    return pat


def _trace_outer_contour(binary: np.ndarray) -> List[Tuple[int, int]]:
    """Trace the main outer 8-connected boundary of a boolean mask."""
    h, w = binary.shape
    ys, xs = np.where(binary)
    if len(xs) == 0:
        return []

    start = (int(xs[0]), int(ys[0]))
    dirs = [(-1, 0), (-1, -1), (0, -1), (1, -1), (1, 0), (1, 1), (0, 1), (-1, 1)]

    contour: List[Tuple[int, int]] = [start]
    curr = start
    backtrack_idx = 0
    max_steps = h * w * 2

    for _ in range(max_steps):
        found = False
        for i in range(8):
            idx = (backtrack_idx + i) % 8
            dx, dy = dirs[idx]
            nx, ny = curr[0] + dx, curr[1] + dy
            if 0 <= nx < w and 0 <= ny < h and binary[ny, nx]:
                nxt = (nx, ny)
                if nxt == start and len(contour) > 4:
                    return contour
                contour.append(nxt)
                curr = nxt
                backtrack_idx = (idx + 5) % 8
                found = True
                break
        if not found:
            break

    return contour


def _build_doll_with_3mm_border(
    doll_img: Image.Image,
    face_mask: Image.Image,
    offset_px: float,
) -> Tuple[Image.Image, List[Tuple[float, float]]]:
    """Wrap the entire doll (hat + face + body) in a 3mm Christmas border and return contour points."""
    iw, ih = doll_img.size
    pad = int(round(offset_px)) + 10
    pw, ph = iw + 2 * pad, ih + 2 * pad

    # Union doll alpha with face mask so hat, face, and body always form one connected silhouette
    combined_alpha = np.maximum(np.array(doll_img.split()[3]), np.array(face_mask))
    padded_sil = Image.new("L", (pw, ph), 0)
    padded_sil.paste(Image.fromarray(combined_alpha, mode="L"), (pad, pad))

    # Downscale for fast, smooth circular dilation
    scale = min(1.0, 360.0 / max(pw, ph))
    sw = max(16, int(round(pw * scale)))
    sh = max(16, int(round(ph * scale)))
    small = padded_sil.resize((sw, sh), Image.Resampling.BILINEAR)

    arr = (np.array(small) > 20).astype(np.uint8) * 255
    mask_im = Image.fromarray(arr, mode="L")

    r_px = max(2, int(round(offset_px * scale)))
    k = r_px * 2 + 1
    if k % 2 == 0:
        k += 1

    dilated = mask_im.filter(ImageFilter.MaxFilter(k))
    dilated = dilated.filter(ImageFilter.GaussianBlur(radius=max(1.2, r_px * 0.35)))
    binary = np.array(dilated) > 65

    raw_pts = _trace_outer_contour(binary)
    contour_pts: List[Tuple[float, float]] = []
    if len(raw_pts) >= 3:
        step = max(1, len(raw_pts) // 240)
        contour_pts = [(x / scale, y / scale) for (x, y) in raw_pts[::step]]

    outer_small = Image.fromarray((binary.astype(np.uint8) * 255), mode="L")
    outer_full = outer_small.resize((pw, ph), Image.Resampling.BILINEAR)

    pat = _make_christmas_pattern(pw, ph)
    pat.putalpha(outer_full)

    composed = Image.new("RGBA", (pw, ph), (0, 0, 0, 0))
    composed = Image.alpha_composite(composed, pat)
    # Keep the interior face oval clean white when exporting empty templates
    white_face = Image.new("RGBA", (iw, ih), (255, 255, 255, 255))
    white_face.putalpha(face_mask)
    composed.paste(white_face, (pad, pad), white_face)
    composed.paste(doll_img, (pad, pad), doll_img)

    return composed, contour_pts


def _draw_fitted_doll(
    pdf: canvas.Canvas,
    doll_img: Image.Image,
    face_mask: Image.Image,
    box_x: float,
    box_y: float,
    box_w: float,
    box_h: float,
    draw_cut_contour: bool = True,
) -> None:
    """Draw doll centered in box, with optional 3mm Christmas border and dashed cut line."""
    iw, ih = doll_img.size

    if not draw_cut_contour:
        scale = min(box_w / iw, box_h / ih)
        draw_w = iw * scale
        draw_h = ih * scale
        dx = box_x + (box_w - draw_w) / 2.0
        dy = box_y + (box_h - draw_h) / 2.0
        pdf.drawImage(_pil_to_reader(doll_img), dx, dy, width=draw_w, height=draw_h, mask=None)
        return

    # Compute pixel scale for the padded image (doll + ~3mm border on all sides)
    avail_w = max(10.0, box_w - 2 * (CUT_MARGIN_MM + 1.0) * mm)
    avail_h = max(10.0, box_h - 2 * (CUT_MARGIN_MM + 1.0) * mm)
    base_scale = min(avail_w / iw, avail_h / ih)
    offset_px = (CUT_MARGIN_MM * mm) / base_scale

    bordered_img, pts = _build_doll_with_3mm_border(doll_img, face_mask, offset_px=offset_px)
    bw, bh = bordered_img.size

    scale = min(box_w / bw, box_h / bh)
    draw_w = bw * scale
    draw_h = bh * scale
    dx = box_x + (box_w - draw_w) / 2.0
    dy = box_y + (box_h - draw_h) / 2.0

    pdf.drawImage(_pil_to_reader(bordered_img), dx, dy, width=draw_w, height=draw_h, mask=None)

    if len(pts) >= 3:
        pdf.saveState()
        pdf.setStrokeColor(colors.Color(0.32, 0.32, 0.32))
        pdf.setLineWidth(0.9)
        pdf.setDash(4, 3)

        path = pdf.beginPath()
        x0, y0 = pts[0]
        path.moveTo(dx + x0 * scale, dy + (bh - y0) * scale)
        for px, py in pts[1:]:
            path.lineTo(dx + px * scale, dy + (bh - py) * scale)
        path.close()
        pdf.drawPath(path, stroke=1, fill=0)
        pdf.restoreState()


def export_dolls_pdf(
    output_path: str,
    templates: Sequence[DollTemplate],
    transforms: Sequence[PhotoTransform],
    composer: DollComposer,
    layout_mode: str = "a4_4up",
    show_cut_guides: bool = True,
) -> None:
    """Export all 4 dolls (front + mirrored back) to a high-quality print PDF."""
    page_w, page_h = A4
    pdf = canvas.Canvas(output_path, pagesize=A4)
    pdf.setTitle("Bonecos de Natal - Frente e Verso")

    front_dolls = [
        composer.render_doll(tmpl, tr, mirrored_back=False)
        for tmpl, tr in zip(templates, transforms)
    ]
    front_masks = [composer.get_face_mask(tmpl, tr) for tmpl, tr in zip(templates, transforms)]

    back_dolls = [
        composer.render_doll(tmpl, tr, mirrored_back=True)
        for tmpl, tr in zip(templates, transforms)
    ]
    back_masks = [ImageOps.mirror(m) for m in front_masks]

    if layout_mode == "a4_1up":
        margin = 8 * mm
        box_w = page_w - 2 * margin
        box_h = page_h - 2 * margin
        for f_img, f_mask, b_img, b_mask in zip(
            front_dolls, front_masks, back_dolls, back_masks
        ):
            _draw_fitted_doll(
                pdf, f_img, f_mask, margin, margin, box_w, box_h, draw_cut_contour=show_cut_guides
            )
            pdf.showPage()

            _draw_fitted_doll(
                pdf, b_img, b_mask, margin, margin, box_w, box_h, draw_cut_contour=show_cut_guides
            )
            pdf.showPage()
    else:
        # A4 2x2 grid: Front on Page 1, Horizontally-swapped & mirrored Back on Page 2
        margin = 8 * mm
        gap = 4 * mm
        cell_w = (page_w - 2 * margin - gap) / 2.0
        cell_h = (page_h - 2 * margin - gap) / 2.0

        positions = [
            (margin, margin + cell_h + gap),                 # Top-Left (slot 0)
            (margin + cell_w + gap, margin + cell_h + gap),  # Top-Right (slot 1)
            (margin, margin),                                # Bottom-Left (slot 2)
            (margin + cell_w + gap, margin),                 # Bottom-Right (slot 3)
        ]

        # Page 1: Front
        for img, msk, (bx, by) in zip(front_dolls, front_masks, positions):
            _draw_fitted_doll(
                pdf, img, msk, bx, by, cell_w, cell_h, draw_cut_contour=show_cut_guides
            )
        pdf.showPage()

        # Page 2: Back (columns swapped so duplex flip-on-long-edge aligns 100%)
        back_doll_order = [back_dolls[1], back_dolls[0], back_dolls[3], back_dolls[2]]
        back_mask_order = [back_masks[1], back_masks[0], back_masks[3], back_masks[2]]
        for img, msk, (bx, by) in zip(back_doll_order, back_mask_order, positions):
            _draw_fitted_doll(
                pdf, img, msk, bx, by, cell_w, cell_h, draw_cut_contour=show_cut_guides
            )
        pdf.showPage()

    pdf.save()


def export_birthday_png(
    output_path: str,
    state: BirthdayState,
    composer: BirthdayComposer,
) -> None:
    """Export the birthday card as a full-resolution (1536x2752, 300 DPI) PNG."""
    card = composer.render_card(state)
    card.save(output_path, format="PNG", dpi=(300, 300))


def export_birthday_pdf(
    output_path: str,
    state: BirthdayState,
    composer: BirthdayComposer,
) -> None:
    """Export the birthday card as a 300-DPI full-bleed PDF matching the original template size."""
    card = composer.render_card(state)
    page_w = CARD_W * 72.0 / 300.0
    page_h = CARD_H * 72.0 / 300.0

    buf = io.BytesIO()
    card.save(buf, format="PNG", dpi=(300, 300))
    buf.seek(0)

    pdf = canvas.Canvas(output_path, pagesize=(page_w, page_h))
    title_name = state.person_name.strip() or "Colaborador"
    pdf.setTitle(f"Aniversário - {title_name}")
    pdf.drawImage(ImageReader(buf), 0, 0, width=page_w, height=page_h, mask=None)
    pdf.showPage()
    pdf.save()
