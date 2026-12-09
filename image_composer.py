"""High-resolution image compositing for Christmas doll templates."""

from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Dict, Optional, Tuple

from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageOps

from templates_config import DollTemplate

_WINDOWS_FESTIVE_FONTS = (
    "segoescb.ttf",
    "segoesc.ttf",
    "georgiaz.ttf",
    "segoeuib.ttf",
    "arialbd.ttf",
)


def _load_festive_font(size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    """Load a festive Windows TrueType font with graceful fallbacks."""
    fonts_dir = os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts")
    for font_name in _WINDOWS_FESTIVE_FONTS:
        font_path = os.path.join(fonts_dir, font_name)
        if os.path.isfile(font_path):
            try:
                return ImageFont.truetype(font_path, size=size)
            except OSError:
                continue
    return ImageFont.load_default()


def _hex_to_rgba(hex_color: str, alpha: int = 255) -> Tuple[int, int, int, int]:
    h = hex_color.lstrip("#")
    return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16), alpha)


@dataclass
class PhotoTransform:
    """User adjustments for positioning a collaborator photo and face mask."""

    photo_path: Optional[str] = None
    zoom: float = 1.0
    offset_x: float = 0.0
    offset_y: float = 0.0
    rotation: float = 0.0
    flip_h: bool = False
    # Custom face-mask adjustments (relative to template.face_box)
    mask_scale_x: float = 1.0
    mask_scale_y: float = 1.0
    mask_offset_x: float = 0.0
    mask_offset_y: float = 0.0

    def reset_adjustments(self) -> None:
        self.zoom = 1.0
        self.offset_x = 0.0
        self.offset_y = 0.0
        self.rotation = 0.0
        self.flip_h = False

    def reset_mask(self) -> None:
        self.mask_scale_x = 1.0
        self.mask_scale_y = 1.0
        self.mask_offset_x = 0.0
        self.mask_offset_y = 0.0


class DollComposer:
    """Caches templates/masks and renders front and mirrored-back doll images."""

    def __init__(self) -> None:
        self._template_cache: Dict[str, Image.Image] = {}
        self._mask_cache: Dict[str, Image.Image] = {}
        self._photo_cache: Dict[str, Image.Image] = {}

    def get_template(self, template: DollTemplate) -> Image.Image:
        if template.filename not in self._template_cache:
            img = Image.open(template.image_path).convert("RGBA")
            self._template_cache[template.filename] = img
        return self._template_cache[template.filename]

    def get_face_mask(
        self,
        template: DollTemplate,
        transform: Optional[PhotoTransform] = None,
    ) -> Image.Image:
        is_default = (
            transform is None
            or (
                abs(transform.mask_scale_x - 1.0) < 1e-3
                and abs(transform.mask_scale_y - 1.0) < 1e-3
                and abs(transform.mask_offset_x) < 1e-3
                and abs(transform.mask_offset_y) < 1e-3
            )
        )
        if is_default and template.filename in self._mask_cache:
            return self._mask_cache[template.filename]

        tmpl = self.get_template(template)
        mask = Image.new("L", tmpl.size, 0)
        draw = ImageDraw.Draw(mask)
        cx, cy, rx, ry = template.face_box
        if transform is not None and not is_default:
            cx = cx + transform.mask_offset_x
            cy = cy + transform.mask_offset_y
            rx = max(10.0, rx * transform.mask_scale_x)
            ry = max(10.0, ry * transform.mask_scale_y)
        draw.ellipse((cx - rx, cy - ry, cx + rx, cy + ry), fill=255)
        # Subtle 2px blur avoids harsh aliasing on the oval boundary
        mask = mask.filter(ImageFilter.GaussianBlur(radius=2))
        if is_default:
            self._mask_cache[template.filename] = mask
        return mask

    def load_photo(self, path: str) -> Image.Image:
        if path not in self._photo_cache:
            with Image.open(path) as raw:
                oriented = ImageOps.exif_transpose(raw)
                self._photo_cache[path] = oriented.convert("RGBA")
        return self._photo_cache[path]

    def clear_photo_cache(self, path: Optional[str] = None) -> None:
        if path is None:
            self._photo_cache.clear()
        else:
            self._photo_cache.pop(path, None)

    def _draw_face_greeting(
        self,
        canvas_img: Image.Image,
        template: DollTemplate,
        transform: PhotoTransform,
        mirrored_back: bool,
    ) -> None:
        """Draw readable festive text centered inside the face opening."""
        if not template.face_text:
            return

        tw, _ = canvas_img.size
        cx, cy, rx, ry = template.face_box
        mcx = cx + transform.mask_offset_x
        mcy = cy + transform.mask_offset_y
        mrx = max(20.0, rx * transform.mask_scale_x)
        mry = max(20.0, ry * transform.mask_scale_y)

        if mirrored_back:
            mcx = tw - mcx

        # Slight downward optical shift so text sits clearly below hats/headbands
        text_cy = mcy + mry * 0.08
        max_w = mrx * 1.38
        max_h = mry * 1.12

        draw = ImageDraw.Draw(canvas_img)
        text = template.face_text

        chosen_font = _load_festive_font(24)
        for font_size in range(72, 16, -2):
            font = _load_festive_font(font_size)
            bbox = draw.multiline_textbbox(
                (0, 0),
                text,
                font=font,
                align="center",
                spacing=int(font_size * 0.12),
            )
            bw = bbox[2] - bbox[0]
            bh = bbox[3] - bbox[1]
            if bw <= max_w and bh <= max_h:
                chosen_font = font
                break

        spacing = int(getattr(chosen_font, "size", 24) * 0.12)
        bbox = draw.multiline_textbbox(
            (0, 0), text, font=chosen_font, align="center", spacing=spacing
        )
        bw = bbox[2] - bbox[0]
        bh = bbox[3] - bbox[1]
        tx = mcx - bw / 2.0 - bbox[0]
        ty = text_cy - bh / 2.0 - bbox[1]

        text_color = _hex_to_rgba(template.accent_color, 255)
        draw.multiline_text(
            (tx, ty),
            text,
            fill=text_color,
            font=chosen_font,
            align="center",
            spacing=spacing,
        )

    def render_doll(
        self,
        template: DollTemplate,
        transform: PhotoTransform,
        mirrored_back: bool = False,
        target_size: Optional[Tuple[int, int]] = None,
    ) -> Image.Image:
        """Render a single doll (front or horizontally mirrored back) as RGBA."""
        tmpl = self.get_template(template)
        tw, th = tmpl.size

        if not transform.photo_path:
            base_tmpl = ImageOps.mirror(tmpl) if mirrored_back else tmpl.copy()
            if template.face_text:
                face_mask = self.get_face_mask(template, transform)
                if mirrored_back:
                    face_mask = ImageOps.mirror(face_mask)
                face_bg = Image.new("RGBA", (tw, th), (255, 255, 255, 255))
                face_bg.putalpha(face_mask)
                self._draw_face_greeting(face_bg, template, transform, mirrored_back)
                result = Image.alpha_composite(face_bg, base_tmpl)
            else:
                result = base_tmpl
        else:
            photo = self.load_photo(transform.photo_path)
            if transform.flip_h:
                photo = ImageOps.mirror(photo)

            if abs(transform.rotation) > 0.05:
                photo = photo.rotate(
                    -transform.rotation,
                    resample=Image.Resampling.BICUBIC,
                    expand=True,
                )

            cx, cy, rx, ry = template.face_box
            box_w, box_h = rx * 2, ry * 2
            pw, ph = photo.size

            # Base scale so the photo covers the face oval comfortably
            base_scale = max(box_w / max(pw, 1), box_h / max(ph, 1))
            final_scale = base_scale * max(0.2, transform.zoom)

            new_w = max(1, int(round(pw * final_scale)))
            new_h = max(1, int(round(ph * final_scale)))
            resized = photo.resize((new_w, new_h), Image.Resampling.LANCZOS)

            photo_layer = Image.new("RGBA", (tw, th), (0, 0, 0, 0))
            paste_x = int(round(cx - new_w / 2 + transform.offset_x))
            paste_y = int(round(cy - new_h / 2 + transform.offset_y))
            photo_layer.paste(resized, (paste_x, paste_y), resized)

            # Clip photo to the face oval so it never bleeds outside the doll
            face_mask = self.get_face_mask(template, transform)
            r, g, b, a = photo_layer.split()
            clipped_alpha = Image.composite(a, Image.new("L", (tw, th), 0), face_mask)
            photo_layer = Image.merge("RGBA", (r, g, b, clipped_alpha))

            result = Image.alpha_composite(photo_layer, tmpl)
            if mirrored_back:
                result = ImageOps.mirror(result)

        if target_size is not None and target_size != result.size:
            result = result.resize(target_size, Image.Resampling.LANCZOS)

        return result
