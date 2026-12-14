"""High-resolution image compositing for the IZIEdit Birthday card module."""

from __future__ import annotations

import datetime
import os
from dataclasses import dataclass, field
from functools import lru_cache
from typing import Optional, Tuple

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageOps

from templates_config import resource_path

CARD_W = 1536
CARD_H = 2752

# Outer square frame centered in the open middle area of the template
FRAME_X0 = 208
FRAME_Y0 = 855
FRAME_SIZE = 1120
FRAME_X1 = FRAME_X0 + FRAME_SIZE
FRAME_Y1 = FRAME_Y0 + FRAME_SIZE
FRAME_RADIUS = 68
GOLD_BORDER_W = 26
WHITE_INNER_W = 7

PHOTO_X0 = FRAME_X0 + GOLD_BORDER_W + WHITE_INNER_W
PHOTO_Y0 = FRAME_Y0 + GOLD_BORDER_W + WHITE_INNER_W
PHOTO_SIZE = FRAME_SIZE - 2 * (GOLD_BORDER_W + WHITE_INNER_W)
PHOTO_X1 = PHOTO_X0 + PHOTO_SIZE
PHOTO_Y1 = PHOTO_Y0 + PHOTO_SIZE
PHOTO_RADIUS = max(16, FRAME_RADIUS - GOLD_BORDER_W - WHITE_INNER_W)

_WINDOWS_BOLD_FONTS = (
    "segoeuib.ttf",
    "arialbd.ttf",
    "calibrib.ttf",
    "verdanab.ttf",
)


@lru_cache(maxsize=64)
def _load_bold_font(size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    fonts_dir = os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts")
    for font_name in _WINDOWS_BOLD_FONTS:
        font_path = os.path.join(fonts_dir, font_name)
        if os.path.isfile(font_path):
            try:
                return ImageFont.truetype(font_path, size=size)
            except OSError:
                continue
    return ImageFont.load_default()


@dataclass
class BirthdayState:
    """Editable fields and photo adjustments for the birthday card."""

    photo_path: Optional[str] = None
    person_name: str = ""
    birth_date: str = field(
        default_factory=lambda: datetime.date.today().strftime("%d/%m/%Y")
    )
    zoom: float = 1.0
    offset_x: float = 0.0
    offset_y: float = 0.0
    rotation: float = 0.0
    flip_h: bool = False

    def reset_photo_adjustments(self) -> None:
        self.zoom = 1.0
        self.offset_x = 0.0
        self.offset_y = 0.0
        self.rotation = 0.0
        self.flip_h = False


class BirthdayComposer:
    """Renders the high-resolution (1536x2752) birthday card with styled frame and live text."""

    def __init__(self) -> None:
        self._bg: Optional[Image.Image] = None
        self._frame_shadow: Optional[Image.Image] = None
        self._frame_ring: Optional[Image.Image] = None
        self._photo_mask: Optional[Image.Image] = None
        self._photo_cache: dict[str, Image.Image] = {}
        self._preview_photo_cache: dict[str, Image.Image] = {}
        self._preview_static_key: Optional[tuple] = None
        self._preview_base_img: Optional[Image.Image] = None
        self._preview_geom_size: Optional[Tuple[int, int]] = None
        self._preview_photo_box: Tuple[int, int, int, int] = (0, 0, 1, 1)
        self._preview_mask: Optional[Image.Image] = None
        self._preview_ring_crop: Optional[Image.Image] = None
        self._preview_ring_pos: Tuple[int, int] = (0, 0)
        self._preview_transformed_key: Optional[tuple] = None
        self._preview_transformed_photo: Optional[Image.Image] = None
        self._preview_transformed_is_fast: bool = False

    def _get_bg(self) -> Image.Image:
        if self._bg is None:
            path = resource_path(os.path.join("templates", "aniversario_bg.png"))
            self._bg = Image.open(path).convert("RGBA")
        return self._bg

    def _get_photo_mask(self) -> Image.Image:
        """Anti-aliased rounded-rectangle mask for the photo opening (PHOTO_SIZE x PHOTO_SIZE)."""
        if self._photo_mask is None:
            ss = 2
            m = Image.new("L", (PHOTO_SIZE * ss, PHOTO_SIZE * ss), 0)
            draw = ImageDraw.Draw(m)
            draw.rounded_rectangle(
                (0, 0, PHOTO_SIZE * ss - 1, PHOTO_SIZE * ss - 1),
                radius=PHOTO_RADIUS * ss,
                fill=255,
            )
            self._photo_mask = m.resize((PHOTO_SIZE, PHOTO_SIZE), Image.Resampling.LANCZOS)
        return self._photo_mask

    def _ensure_frame_layers(self) -> Tuple[Image.Image, Image.Image]:
        """Pre-render soft drop shadow and luxury rounded gold-gradient frame with white inner rim."""
        if self._frame_shadow is not None and self._frame_ring is not None:
            return self._frame_shadow, self._frame_ring

        # 1. Soft warm drop shadow behind the frame
        shadow_layer = Image.new("RGBA", (CARD_W, CARD_H), (0, 0, 0, 0))
        sdraw = ImageDraw.Draw(shadow_layer)
        sdraw.rounded_rectangle(
            (FRAME_X0, FRAME_Y0 + 18, FRAME_X1, FRAME_Y1 + 18),
            radius=FRAME_RADIUS,
            fill=(85, 28, 0, 130),
        )
        self._frame_shadow = shadow_layer.filter(ImageFilter.GaussianBlur(radius=28))

        # 2. Diagonal metallic gold gradient for the outer frame
        yy, xx = np.mgrid[0:FRAME_SIZE, 0:FRAME_SIZE].astype(np.float32)
        t = (xx + yy) / (2.0 * (FRAME_SIZE - 1))
        stops = np.array([0.0, 0.25, 0.52, 0.78, 1.0], dtype=np.float32)
        r_ch = np.interp(t, stops, [255, 255, 235, 255, 245])
        g_ch = np.interp(t, stops, [242, 214, 158, 224, 178])
        b_ch = np.interp(t, stops, [175, 88, 28, 115, 38])
        grad_rgb = np.stack([r_ch, g_ch, b_ch], axis=-1).clip(0, 255).astype(np.uint8)
        grad_img = Image.fromarray(grad_rgb, mode="RGB").convert("RGBA")

        ss = 2
        outer_m = Image.new("L", (FRAME_SIZE * ss, FRAME_SIZE * ss), 0)
        od = ImageDraw.Draw(outer_m)
        od.rounded_rectangle(
            (0, 0, FRAME_SIZE * ss - 1, FRAME_SIZE * ss - 1),
            radius=FRAME_RADIUS * ss,
            fill=255,
        )
        inner_pad = GOLD_BORDER_W * ss
        od.rounded_rectangle(
            (
                inner_pad,
                inner_pad,
                FRAME_SIZE * ss - 1 - inner_pad,
                FRAME_SIZE * ss - 1 - inner_pad,
            ),
            radius=max(10, (FRAME_RADIUS - GOLD_BORDER_W) * ss),
            fill=0,
        )
        outer_m = outer_m.resize((FRAME_SIZE, FRAME_SIZE), Image.Resampling.LANCZOS)
        grad_img.putalpha(outer_m)

        # Subtle bright specular highlight along outer edge
        edge_layer = Image.new("RGBA", (FRAME_SIZE * ss, FRAME_SIZE * ss), (0, 0, 0, 0))
        ed = ImageDraw.Draw(edge_layer)
        ed.rounded_rectangle(
            (3, 3, FRAME_SIZE * ss - 4, FRAME_SIZE * ss - 4),
            radius=FRAME_RADIUS * ss,
            outline=(255, 250, 225, 195),
            width=4,
        )
        edge_layer = edge_layer.resize((FRAME_SIZE, FRAME_SIZE), Image.Resampling.LANCZOS)

        # 3. Crisp white inner hairline separating gold border from photo
        white_ring = Image.new("RGBA", (FRAME_SIZE * ss, FRAME_SIZE * ss), (0, 0, 0, 0))
        wd = ImageDraw.Draw(white_ring)
        wd.rounded_rectangle(
            (
                inner_pad,
                inner_pad,
                FRAME_SIZE * ss - 1 - inner_pad,
                FRAME_SIZE * ss - 1 - inner_pad,
            ),
            radius=max(10, (FRAME_RADIUS - GOLD_BORDER_W) * ss),
            fill=(255, 255, 255, 248),
        )
        photo_pad = (GOLD_BORDER_W + WHITE_INNER_W) * ss
        wd.rounded_rectangle(
            (
                photo_pad,
                photo_pad,
                FRAME_SIZE * ss - 1 - photo_pad,
                FRAME_SIZE * ss - 1 - photo_pad,
            ),
            radius=PHOTO_RADIUS * ss,
            fill=(0, 0, 0, 0),
        )
        white_ring = white_ring.resize((FRAME_SIZE, FRAME_SIZE), Image.Resampling.LANCZOS)

        frame_block = Image.alpha_composite(grad_img, edge_layer)
        frame_block = Image.alpha_composite(frame_block, white_ring)

        ring_layer = Image.new("RGBA", (CARD_W, CARD_H), (0, 0, 0, 0))
        ring_layer.paste(frame_block, (FRAME_X0, FRAME_Y0), frame_block)
        self._frame_ring = ring_layer
        return self._frame_shadow, self._frame_ring

    def load_photo(self, path: str) -> Image.Image:
        if path not in self._photo_cache:
            with Image.open(path) as raw:
                oriented = ImageOps.exif_transpose(raw)
                self._photo_cache[path] = oriented.convert("RGBA")
        return self._photo_cache[path]

    def clear_photo_cache(self, path: Optional[str] = None) -> None:
        if path is None:
            self._photo_cache.clear()
            self._preview_photo_cache.clear()
        else:
            self._photo_cache.pop(path, None)
            self._preview_photo_cache.pop(path, None)
        self._preview_transformed_key = None
        self._preview_transformed_photo = None
        self._preview_transformed_is_fast = False

    def _load_preview_photo(self, path: str) -> Image.Image:
        """Return a downscaled copy of the photo (max 1024 px) for fluid preview transforms."""
        if path not in self._preview_photo_cache:
            full = self.load_photo(path)
            max_side = 1024
            if max(full.width, full.height) > max_side:
                scale = max_side / max(full.width, full.height)
                nw = max(1, int(round(full.width * scale)))
                nh = max(1, int(round(full.height * scale)))
                self._preview_photo_cache[path] = full.resize(
                    (nw, nh), Image.Resampling.LANCZOS
                )
            else:
                self._preview_photo_cache[path] = full
        return self._preview_photo_cache[path]

    def _ensure_preview_geometry(self, target_size: Tuple[int, int]) -> None:
        """Precompute scaled photo slot mask and cropped gold frame ring for preview size."""
        if self._preview_geom_size == target_size:
            return

        tw, th = target_size
        sx = tw / CARD_W
        sy = th / CARD_H

        px0 = int(round(PHOTO_X0 * sx))
        py0 = int(round(PHOTO_Y0 * sy))
        px1 = int(round(PHOTO_X1 * sx))
        py1 = int(round(PHOTO_Y1 * sy))
        slot_w = max(1, px1 - px0)
        slot_h = max(1, py1 - py0)
        self._preview_photo_box = (px0, py0, slot_w, slot_h)
        self._preview_mask = self._get_photo_mask().resize(
            (slot_w, slot_h), Image.Resampling.LANCZOS
        )

        _, frame_ring = self._ensure_frame_layers()
        fx0 = int(round(FRAME_X0 * sx))
        fy0 = int(round(FRAME_Y0 * sy))
        fx1 = int(round(FRAME_X1 * sx))
        fy1 = int(round(FRAME_Y1 * sy))
        ring_crop = frame_ring.crop((FRAME_X0, FRAME_Y0, FRAME_X1, FRAME_Y1))
        self._preview_ring_crop = ring_crop.resize(
            (max(1, fx1 - fx0), max(1, fy1 - fy0)),
            Image.Resampling.LANCZOS,
        )
        self._preview_ring_pos = (fx0, fy0)
        self._preview_geom_size = target_size

    def _get_preview_base(
        self,
        state: BirthdayState,
        target_size: Tuple[int, int],
    ) -> Image.Image:
        """Return cached preview-sized card background with shadow, text, and footer."""
        key = (
            target_size,
            state.birth_date,
            state.person_name,
        )
        if self._preview_static_key == key and self._preview_base_img is not None:
            return self._preview_base_img

        card = self._get_bg().copy()
        frame_shadow, _ = self._ensure_frame_layers()
        card = Image.alpha_composite(card, frame_shadow)
        self._draw_date_and_name(card, state)

        base_rgb = card.convert("RGB")
        if base_rgb.size != target_size:
            base_rgb = base_rgb.resize(target_size, Image.Resampling.LANCZOS)

        self._preview_static_key = key
        self._preview_base_img = base_rgb
        return base_rgb

    def _get_preview_transformed_photo(
        self,
        state: BirthdayState,
        slot_w: int,
        slot_h: int,
        fast: bool,
    ) -> Image.Image:
        """Cache flipped/rotated/scaled preview photo so dragging only translates it."""
        key = (
            state.photo_path,
            state.flip_h,
            round(state.rotation, 2),
            round(state.zoom, 4),
            slot_w,
            slot_h,
        )
        if (
            self._preview_transformed_key == key
            and self._preview_transformed_photo is not None
            and (fast or not self._preview_transformed_is_fast)
        ):
            return self._preview_transformed_photo

        assert state.photo_path is not None
        photo = self._load_preview_photo(state.photo_path)
        if state.flip_h:
            photo = ImageOps.mirror(photo)

        if abs(state.rotation) > 0.05:
            rot_resample = Image.Resampling.BILINEAR if fast else Image.Resampling.BICUBIC
            photo = photo.rotate(-state.rotation, resample=rot_resample, expand=True)

        pw, ph = photo.size
        base_scale = max(slot_w / max(pw, 1), slot_h / max(ph, 1))
        final_scale = base_scale * max(0.2, state.zoom)
        new_w = max(1, int(round(pw * final_scale)))
        new_h = max(1, int(round(ph * final_scale)))
        sz_resample = Image.Resampling.BILINEAR if fast else Image.Resampling.LANCZOS
        resized = photo.resize((new_w, new_h), sz_resample)

        self._preview_transformed_key = key
        self._preview_transformed_photo = resized
        self._preview_transformed_is_fast = fast
        return resized

    def render_preview(
        self,
        state: BirthdayState,
        target_size: Tuple[int, int],
        fast: bool = False,
    ) -> Image.Image:
        """Fast preview-resolution renderer for fluid interactive drag, zoom, and rotation."""
        self._ensure_preview_geometry(target_size)
        base = self._get_preview_base(state, target_size).copy()

        px0, py0, slot_w, slot_h = self._preview_photo_box
        mask = self._preview_mask
        assert mask is not None

        if not state.photo_path:
            placeholder = Image.new("RGB", (slot_w, slot_h), (255, 246, 232))
            base.paste(placeholder, (px0, py0), mask)
        else:
            resized = self._get_preview_transformed_photo(state, slot_w, slot_h, fast=fast)
            scale_x = slot_w / PHOTO_SIZE
            scale_y = slot_h / PHOTO_SIZE
            paste_x = int(round((slot_w - resized.width) / 2.0 + state.offset_x * scale_x))
            paste_y = int(round((slot_h - resized.height) / 2.0 + state.offset_y * scale_y))
            slot = Image.new("RGB", (slot_w, slot_h), (245, 240, 235))
            slot.paste(resized, (paste_x, paste_y), resized)
            base.paste(slot, (px0, py0), mask)

        if self._preview_ring_crop is not None:
            base.paste(
                self._preview_ring_crop,
                self._preview_ring_pos,
                self._preview_ring_crop,
            )
        return base

    def _render_photo_slot(self, state: BirthdayState) -> Image.Image:
        """Render the photo (or warm placeholder) clipped to the rounded inner box."""
        mask = self._get_photo_mask()
        if not state.photo_path:
            placeholder = Image.new("RGBA", (PHOTO_SIZE, PHOTO_SIZE), (255, 246, 232, 235))
            placeholder.putalpha(mask)
            return placeholder

        photo = self.load_photo(state.photo_path)
        if state.flip_h:
            photo = ImageOps.mirror(photo)

        if abs(state.rotation) > 0.05:
            photo = photo.rotate(
                -state.rotation,
                resample=Image.Resampling.BICUBIC,
                expand=True,
            )

        pw, ph = photo.size
        base_scale = max(PHOTO_SIZE / max(pw, 1), PHOTO_SIZE / max(ph, 1))
        final_scale = base_scale * max(0.2, state.zoom)
        new_w = max(1, int(round(pw * final_scale)))
        new_h = max(1, int(round(ph * final_scale)))
        resized = photo.resize((new_w, new_h), Image.Resampling.LANCZOS)

        slot = Image.new("RGBA", (PHOTO_SIZE, PHOTO_SIZE), (245, 240, 235, 255))
        paste_x = int(round((PHOTO_SIZE - new_w) / 2.0 + state.offset_x))
        paste_y = int(round((PHOTO_SIZE - new_h) / 2.0 + state.offset_y))
        slot.paste(resized, (paste_x, paste_y), resized)

        r, g, b, a = slot.split()
        clipped_a = Image.composite(a, Image.new("L", (PHOTO_SIZE, PHOTO_SIZE), 0), mask)
        return Image.merge("RGBA", (r, g, b, clipped_a))

    def _draw_date_and_name(self, card: Image.Image, state: BirthdayState) -> None:
        draw = ImageDraw.Draw(card)

        # 1. Birthday date (top-left)
        date_text = state.birth_date.strip()
        if date_text:
            date_font = _load_bold_font(78)
            dx, dy = 74, 405
            # Subtle shadow
            draw.text((dx + 2, dy + 3), date_text, font=date_font, fill=(130, 45, 0, 120))
            draw.text((dx, dy), date_text, font=date_font, fill=(255, 255, 255, 255))

        # 2. Collaborator name (centered below "PARABÉNS")
        raw_name = state.person_name.strip()
        display_name = raw_name.upper() if raw_name else "NOME AQUI"
        is_placeholder = not bool(raw_name)

        max_w = 1360
        chosen_font = _load_bold_font(56)
        stroke_w = 8
        for font_size in range(106, 46, -2):
            font = _load_bold_font(font_size)
            sw = max(4, int(round(font_size * 0.075)))
            bbox = draw.textbbox((0, 0), display_name, font=font, stroke_width=sw)
            if (bbox[2] - bbox[0]) <= max_w:
                chosen_font = font
                stroke_w = sw
                break

        bbox = draw.textbbox((0, 0), display_name, font=chosen_font, stroke_width=stroke_w)
        tw = bbox[2] - bbox[0]
        th = bbox[3] - bbox[1]
        tx = (CARD_W - tw) / 2.0 - bbox[0]
        ty = 2324 - th / 2.0 - bbox[1]

        fill_color = (255, 255, 255, 195) if is_placeholder else (255, 255, 255, 255)
        stroke_color = (225, 42, 18, 175) if is_placeholder else (225, 42, 18, 255)

        # Soft shadow behind name
        draw.text(
            (tx, ty + 6),
            display_name,
            font=chosen_font,
            fill=(140, 35, 0, 95),
            stroke_width=stroke_w,
            stroke_fill=(140, 35, 0, 95),
        )
        draw.text(
            (tx, ty),
            display_name,
            font=chosen_font,
            fill=fill_color,
            stroke_width=stroke_w,
            stroke_fill=stroke_color,
        )

    def render_card(
        self,
        state: BirthdayState,
        target_size: Optional[Tuple[int, int]] = None,
    ) -> Image.Image:
        """Render the complete birthday card as RGB/RGBA."""
        card = self._get_bg().copy()

        # Frame shadow behind photo, then clipped photo, then gold/white border ring on top
        frame_shadow, frame_ring = self._ensure_frame_layers()
        photo_slot = self._render_photo_slot(state)

        card = Image.alpha_composite(card, frame_shadow)
        card.paste(photo_slot, (PHOTO_X0, PHOTO_Y0), photo_slot)
        card = Image.alpha_composite(card, frame_ring)

        # Draw date & collaborator name
        self._draw_date_and_name(card, state)

        result = card.convert("RGB")
        if target_size is not None and target_size != result.size:
            result = result.resize(target_size, Image.Resampling.LANCZOS)
        return result
