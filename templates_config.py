"""Configuration and resource helpers for the Christmas doll templates."""

from __future__ import annotations

import os
import sys
from dataclasses import dataclass
from typing import Optional, Tuple


def resource_path(relative_path: str) -> str:
    """Resolve resource path both in development and inside PyInstaller bundle."""
    base_path = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base_path, relative_path)


@dataclass(frozen=True)
class DollTemplate:
    """Metadata, optional festive face text, and face-mask geometry for a doll template."""

    key: str
    title: str
    filename: str
    # Ellipse center (cx, cy) and radii (rx, ry) in template pixel coordinates
    face_box: Tuple[int, int, int, int]
    accent_color: str
    face_text: Optional[str] = None

    @property
    def image_path(self) -> str:
        return resource_path(os.path.join("templates", self.filename))


BASE_TEMPLATES: Tuple[DollTemplate, ...] = (
    DollTemplate(
        key="papai_noel",
        title="1. Papai Noel",
        filename="papai_noel.png",
        face_box=(320, 390, 165, 165),
        accent_color="#C62828",
    ),
    DollTemplate(
        key="duende",
        title="2. Duende",
        filename="duende.png",
        face_box=(320, 395, 175, 175),
        accent_color="#2E7D32",
    ),
    DollTemplate(
        key="grinch",
        title="3. Grinch",
        filename="grinch.png",
        face_box=(355, 275, 102, 108),
        accent_color="#558B2F",
    ),
    DollTemplate(
        key="arvore",
        title="4. Árvore de Natal",
        filename="arvore.png",
        face_box=(360, 380, 145, 195),
        accent_color="#1B5E20",
    ),
)


def _build_all_templates() -> Tuple[DollTemplate, ...]:
    short_names = {
        "papai_noel": "Papai Noel",
        "duende": "Duende",
        "grinch": "Grinch",
        "arvore": "Árvore",
    }
    variants = list(BASE_TEMPLATES)
    for base in BASE_TEMPLATES:
        short = short_names[base.key]
        variants.append(
            DollTemplate(
                key=f"{base.key}_boas_festas",
                title=f"{short} — Boas festas !",
                filename=base.filename,
                face_box=base.face_box,
                accent_color=base.accent_color,
                face_text="Boas\nfestas !",
            )
        )
        variants.append(
            DollTemplate(
                key=f"{base.key}_feliz_natal",
                title=f"{short} — Feliz Natal !",
                filename=base.filename,
                face_box=base.face_box,
                accent_color=base.accent_color,
                face_text="Feliz\nNatal !",
            )
        )
    return tuple(variants)


TEMPLATES: Tuple[DollTemplate, ...] = _build_all_templates()
