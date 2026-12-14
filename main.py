"""Desktop application for placing collaborator photos into 4 Christmas doll templates."""

from __future__ import annotations

import ctypes
import io
import os
import tkinter as tk
from tkinter import filedialog, messagebox
from typing import List, Optional

import customtkinter as ctk
from PIL import Image, ImageTk
from tkinterdnd2 import DND_FILES, TkinterDnD

from birthday_composer import CARD_H, CARD_W, BirthdayComposer, BirthdayState
from image_composer import DollComposer, PhotoTransform
from pdf_exporter import export_birthday_pdf, export_birthday_png, export_dolls_pdf
from templates_config import BASE_TEMPLATES, TEMPLATES, DollTemplate, resource_path

SUPPORTED_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".tiff"}


def _copy_pil_image_to_clipboard(img: Image.Image) -> None:
    """Copy a PIL Image to the Windows clipboard as CF_DIB (pasteable via Ctrl+V)."""
    buf = io.BytesIO()
    img.convert("RGB").save(buf, format="BMP")
    dib_data = buf.getvalue()[14:]  # Strip 14-byte BMP header -> raw CF_DIB

    CF_DIB = 8
    GMEM_MOVEABLE = 0x0002

    kernel32 = ctypes.windll.kernel32
    user32 = ctypes.windll.user32

    kernel32.GlobalAlloc.argtypes = [ctypes.c_uint, ctypes.c_size_t]
    kernel32.GlobalAlloc.restype = ctypes.c_void_p
    kernel32.GlobalLock.argtypes = [ctypes.c_void_p]
    kernel32.GlobalLock.restype = ctypes.c_void_p
    kernel32.GlobalUnlock.argtypes = [ctypes.c_void_p]
    kernel32.GlobalUnlock.restype = ctypes.c_int
    kernel32.GlobalFree.argtypes = [ctypes.c_void_p]
    kernel32.GlobalFree.restype = ctypes.c_void_p

    user32.OpenClipboard.argtypes = [ctypes.c_void_p]
    user32.OpenClipboard.restype = ctypes.c_int
    user32.EmptyClipboard.argtypes = []
    user32.EmptyClipboard.restype = ctypes.c_int
    user32.SetClipboardData.argtypes = [ctypes.c_uint, ctypes.c_void_p]
    user32.SetClipboardData.restype = ctypes.c_void_p
    user32.CloseClipboard.argtypes = []
    user32.CloseClipboard.restype = ctypes.c_int

    hglobal = kernel32.GlobalAlloc(GMEM_MOVEABLE, len(dib_data))
    if not hglobal:
        raise RuntimeError("Falha ao alocar memória para a área de transferência.")

    ptr = kernel32.GlobalLock(hglobal)
    if not ptr:
        kernel32.GlobalFree(hglobal)
        raise RuntimeError("Falha ao bloquear memória da área de transferência.")
    try:
        ctypes.memmove(ptr, dib_data, len(dib_data))
    finally:
        kernel32.GlobalUnlock(hglobal)

    if not user32.OpenClipboard(None):
        kernel32.GlobalFree(hglobal)
        raise RuntimeError("Não foi possível abrir a área de transferência do Windows.")
    try:
        user32.EmptyClipboard()
        if not user32.SetClipboardData(CF_DIB, hglobal):
            kernel32.GlobalFree(hglobal)
            raise RuntimeError("Não foi possível copiar a imagem para a área de transferência.")
    finally:
        user32.CloseClipboard()


def _format_date_mask(raw: str) -> str:
    """Format raw user input into DD/MM/AA..AAAA (flexible 2 to 4 digit year)."""
    digits = "".join(ch for ch in raw if ch.isdigit())[:8]
    if len(digits) <= 2:
        return digits
    if len(digits) <= 4:
        return f"{digits[:2]}/{digits[2:]}"
    return f"{digits[:2]}/{digits[2:4]}/{digits[4:]}"


def _format_date_with_cursor(raw: str, cursor_pos: int) -> tuple[str, int]:
    """Return (formatted_date, new_cursor_pos) preserving cursor right after typed digit."""
    digits_before = sum(1 for ch in raw[:cursor_pos] if ch.isdigit())
    digits_before = min(digits_before, 8)
    formatted = _format_date_mask(raw)
    if digits_before == 0:
        return formatted, 0
    seen = 0
    for idx, ch in enumerate(formatted):
        if ch.isdigit():
            seen += 1
            if seen == digits_before:
                return formatted, idx + 1
    return formatted, len(formatted)

ctk.set_appearance_mode("dark")
ctk.set_default_color_theme("green")


class DollSlotCard(ctk.CTkFrame):
    """Interactive card for one doll template with drag-and-drop and face positioning."""

    PREVIEW_W = 240
    PREVIEW_H = 320

    def __init__(
        self,
        master: tk.Misc,
        template: DollTemplate,
        composer: DollComposer,
        on_change_callback,
    ) -> None:
        super().__init__(master, corner_radius=12, border_width=1, border_color="#333842")
        self.template = template
        self.composer = composer
        self.on_change_callback = on_change_callback
        self.transform = PhotoTransform()
        self.show_back = False
        self.edit_mode = "Foto"  # "Foto" or "Molde"

        self._photo_image: Optional[ImageTk.PhotoImage] = None
        self._drag_start: Optional[tuple[int, int]] = None
        self._drag_origin_offset: tuple[float, float] = (0.0, 0.0)
        self._tmpl_size = self.composer.get_template(self.template).size

        self._build_ui()
        self._bind_dnd()
        self.refresh_preview()

    def _build_ui(self) -> None:
        # Header
        header = ctk.CTkFrame(self, fg_color="transparent")
        header.pack(fill="x", padx=10, pady=(8, 4))

        self.template_var = ctk.StringVar(value=self.template.title)
        self.template_menu = ctk.CTkOptionMenu(
            header,
            values=[t.title for t in TEMPLATES],
            variable=self.template_var,
            command=self._on_template_change,
            fg_color=self.template.accent_color,
            button_color=self.template.accent_color,
            button_hover_color="#3A3F4B",
            font=ctk.CTkFont(size=13, weight="bold"),
            height=28,
            width=225,
        )
        self.template_menu.pack(side="left")

        self.status_label = ctk.CTkLabel(
            header,
            text="Sem foto",
            font=ctk.CTkFont(size=12),
            text_color="#9AA0A6",
        )
        self.status_label.pack(side="right")

        # Main body: Canvas on the left, controls on the right
        body = ctk.CTkFrame(self, fg_color="transparent")
        body.pack(fill="both", expand=True, padx=10, pady=(2, 10))

        self.canvas = tk.Canvas(
            body,
            width=self.PREVIEW_W,
            height=self.PREVIEW_H,
            bg="#FFFFFF",
            highlightthickness=2,
            highlightbackground="#444B58",
            cursor="hand2",
        )
        self.canvas.pack(side="left", padx=(0, 10))

        self.canvas.bind("<ButtonPress-1>", self._on_mouse_down)
        self.canvas.bind("<B1-Motion>", self._on_mouse_drag)
        self.canvas.bind("<ButtonRelease-1>", self._on_mouse_up)
        self.canvas.bind("<MouseWheel>", self._on_mouse_wheel)

        controls = ctk.CTkFrame(body, fg_color="transparent")
        controls.pack(side="left", fill="both", expand=True)

        self.btn_choose = ctk.CTkButton(
            controls,
            text="Escolher Foto",
            command=self.choose_photo,
            height=30,
        )
        self.btn_choose.pack(fill="x", pady=(2, 6))

        self.mode_var = ctk.StringVar(value="Foto")
        self.mode_switch = ctk.CTkSegmentedButton(
            controls,
            values=["Foto", "Molde"],
            variable=self.mode_var,
            command=self._on_edit_mode_change,
            height=28,
        )
        self.mode_switch.pack(fill="x", pady=(0, 6))

        self.hint_label = ctk.CTkLabel(
            controls,
            text="Arraste a foto para mover ou\nuse o scroll para dar zoom.",
            font=ctk.CTkFont(size=11),
            text_color="#9AA0A6",
            justify="left",
        )
        self.hint_label.pack(anchor="w", pady=(0, 6))

        # Slider 1: Zoom (Foto) or Largura (Molde)
        self.slider1_label = ctk.CTkLabel(
            controls, text="Zoom do Rosto", font=ctk.CTkFont(size=12)
        )
        self.slider1_label.pack(anchor="w")
        self.zoom_slider = ctk.CTkSlider(
            controls,
            from_=0.4,
            to=2.5,
            number_of_steps=84,
            command=self._on_slider1,
        )
        self.zoom_slider.set(1.0)
        self.zoom_slider.pack(fill="x", pady=(2, 6))

        # Slider 2: Girar (Foto) or Altura (Molde)
        self.slider2_label = ctk.CTkLabel(
            controls, text="Girar (°)", font=ctk.CTkFont(size=12)
        )
        self.slider2_label.pack(anchor="w")
        self.rot_slider = ctk.CTkSlider(
            controls,
            from_=-30.0,
            to=30.0,
            number_of_steps=60,
            command=self._on_slider2,
        )
        self.rot_slider.set(0.0)
        self.rot_slider.pack(fill="x", pady=(2, 8))

        # Utility buttons
        row_btns = ctk.CTkFrame(controls, fg_color="transparent")
        row_btns.pack(fill="x", pady=(2, 6))

        self.btn_flip = ctk.CTkButton(
            row_btns,
            text="Espelhar",
            width=75,
            height=28,
            fg_color="#3A3F4B",
            hover_color="#4B5262",
            command=self._toggle_flip,
        )
        self.btn_flip.pack(side="left", expand=True, fill="x", padx=(0, 4))

        self.btn_center = ctk.CTkButton(
            row_btns,
            text="Centralizar",
            width=75,
            height=28,
            fg_color="#3A3F4B",
            hover_color="#4B5262",
            command=self._reset_position,
        )
        self.btn_center.pack(side="left", expand=True, fill="x", padx=(4, 0))

        self.btn_clear = ctk.CTkButton(
            controls,
            text="Remover Foto",
            height=28,
            fg_color="#5A2A2A",
            hover_color="#7A3636",
            command=self.clear_photo,
        )
        self.btn_clear.pack(fill="x", pady=(4, 0))

    def _bind_dnd(self) -> None:
        for widget in (self, self.canvas):
            widget.drop_target_register(DND_FILES)
            widget.dnd_bind("<<Drop>>", self._on_drop_files)

    def _on_drop_files(self, event) -> None:
        try:
            paths = list(self.tk.splitlist(event.data))
        except tk.TclError:
            paths = [event.data]

        for path in paths:
            ext = os.path.splitext(path)[1].lower()
            if ext in SUPPORTED_EXTENSIONS and os.path.isfile(path):
                self.set_photo(path)
                break

    def choose_photo(self) -> None:
        path = filedialog.askopenfilename(
            title=f"Selecionar foto para {self.template.title}",
            filetypes=[
                ("Imagens", "*.png *.jpg *.jpeg *.webp *.bmp *.tiff"),
                ("Todos os arquivos", "*.*"),
            ],
        )
        if path:
            self.set_photo(path)

    def set_photo(self, path: str) -> None:
        self.transform.photo_path = path
        self.transform.reset_adjustments()
        if self.edit_mode == "Foto":
            self.zoom_slider.set(1.0)
            self.rot_slider.set(0.0)
        filename = os.path.basename(path)
        short_name = filename if len(filename) <= 22 else filename[:19] + "..."
        self.status_label.configure(text=short_name, text_color="#66BB6A")
        self.refresh_preview()
        self.on_change_callback()

    def clear_photo(self) -> None:
        if self.transform.photo_path:
            self.composer.clear_photo_cache(self.transform.photo_path)
        self.transform.photo_path = None
        self.transform.reset_adjustments()
        if self.edit_mode == "Foto":
            self.zoom_slider.set(1.0)
            self.rot_slider.set(0.0)
        self.status_label.configure(text="Sem foto", text_color="#9AA0A6")
        self.refresh_preview()
        self.on_change_callback()

    def set_preview_back(self, show_back: bool) -> None:
        self.show_back = show_back
        self.refresh_preview()

    def _on_template_change(self, selected_title: str) -> None:
        for tmpl in TEMPLATES:
            if tmpl.title == selected_title:
                self.template = tmpl
                self._tmpl_size = self.composer.get_template(tmpl).size
                self.template_menu.configure(
                    fg_color=tmpl.accent_color,
                    button_color=tmpl.accent_color,
                )
                self.transform.reset_mask()
                if self.edit_mode == "Molde":
                    self.zoom_slider.set(1.0)
                    self.rot_slider.set(1.0)
                self.refresh_preview()
                break

    def _on_edit_mode_change(self, mode: str) -> None:
        self.edit_mode = mode
        if mode == "Molde":
            self.hint_label.configure(
                text="Arraste o molde para mover ou\najuste largura/altura abaixo."
            )
            self.slider1_label.configure(text="Largura do Molde")
            self.zoom_slider.configure(from_=0.5, to=1.8, number_of_steps=65)
            self.zoom_slider.set(self.transform.mask_scale_x)

            self.slider2_label.configure(text="Altura do Molde")
            self.rot_slider.configure(from_=0.5, to=1.8, number_of_steps=65)
            self.rot_slider.set(self.transform.mask_scale_y)
        else:
            self.hint_label.configure(
                text="Arraste a foto para mover ou\nuse o scroll para dar zoom."
            )
            self.slider1_label.configure(text="Zoom do Rosto")
            self.zoom_slider.configure(from_=0.4, to=2.5, number_of_steps=84)
            self.zoom_slider.set(self.transform.zoom)

            self.slider2_label.configure(text="Girar (°)")
            self.rot_slider.configure(from_=-30.0, to=30.0, number_of_steps=60)
            self.rot_slider.set(self.transform.rotation)
        self.refresh_preview()

    def _on_slider1(self, value: float) -> None:
        if self.edit_mode == "Molde":
            self.transform.mask_scale_x = float(value)
            self.refresh_preview()
        else:
            self.transform.zoom = float(value)
            if self.transform.photo_path:
                self.refresh_preview()

    def _on_slider2(self, value: float) -> None:
        if self.edit_mode == "Molde":
            self.transform.mask_scale_y = float(value)
            self.refresh_preview()
        else:
            self.transform.rotation = float(value)
            if self.transform.photo_path:
                self.refresh_preview()

    def _toggle_flip(self) -> None:
        if not self.transform.photo_path:
            return
        self.transform.flip_h = not self.transform.flip_h
        self.refresh_preview()

    def _reset_position(self) -> None:
        if self.edit_mode == "Molde":
            self.transform.reset_mask()
            self.zoom_slider.set(1.0)
            self.rot_slider.set(1.0)
            self.refresh_preview()
            return
        if not self.transform.photo_path:
            return
        self.transform.reset_adjustments()
        self.zoom_slider.set(1.0)
        self.rot_slider.set(0.0)
        self.refresh_preview()

    def _on_mouse_down(self, event) -> None:
        if self.edit_mode == "Molde":
            self._drag_start = (event.x, event.y)
            self._drag_origin_offset = (
                self.transform.mask_offset_x,
                self.transform.mask_offset_y,
            )
            return
        if not self.transform.photo_path:
            self.choose_photo()
            return
        self._drag_start = (event.x, event.y)
        self._drag_origin_offset = (self.transform.offset_x, self.transform.offset_y)

    def _on_mouse_drag(self, event) -> None:
        if self._drag_start is None:
            return
        if self.edit_mode == "Foto" and not self.transform.photo_path:
            return
        dx = event.x - self._drag_start[0]
        dy = event.y - self._drag_start[1]

        # Convert canvas pixels to template pixels
        tw, th = self._tmpl_size
        scale = min(self.PREVIEW_W / tw, self.PREVIEW_H / th)
        step_x = (-dx if self.show_back else dx) / scale
        step_y = dy / scale

        if self.edit_mode == "Molde":
            self.transform.mask_offset_x = self._drag_origin_offset[0] + step_x
            self.transform.mask_offset_y = self._drag_origin_offset[1] + step_y
        else:
            self.transform.offset_x = self._drag_origin_offset[0] + step_x
            self.transform.offset_y = self._drag_origin_offset[1] + step_y
        self.refresh_preview()

    def _on_mouse_up(self, _event) -> None:
        self._drag_start = None

    def _on_mouse_wheel(self, event) -> None:
        delta = 0.06 if event.delta > 0 else -0.06
        if self.edit_mode == "Molde":
            nx = min(1.8, max(0.5, self.transform.mask_scale_x + delta))
            ny = min(1.8, max(0.5, self.transform.mask_scale_y + delta))
            self.transform.mask_scale_x = nx
            self.transform.mask_scale_y = ny
            self.zoom_slider.set(nx)
            self.rot_slider.set(ny)
            self.refresh_preview()
            return
        if not self.transform.photo_path:
            return
        new_zoom = min(2.5, max(0.4, self.transform.zoom + delta))
        self.transform.zoom = new_zoom
        self.zoom_slider.set(new_zoom)
        self.refresh_preview()

    def refresh_preview(self) -> None:
        tw, th = self._tmpl_size
        scale = min(self.PREVIEW_W / tw, self.PREVIEW_H / th)
        disp_w = max(1, int(round(tw * scale)))
        disp_h = max(1, int(round(th * scale)))

        rendered = self.composer.render_doll(
            self.template,
            self.transform,
            mirrored_back=self.show_back,
            target_size=(disp_w, disp_h),
        )

        # Composite on white paper background for preview
        paper = Image.new("RGB", (self.PREVIEW_W, self.PREVIEW_H), (255, 255, 255))
        px = (self.PREVIEW_W - disp_w) // 2
        py = (self.PREVIEW_H - disp_h) // 2
        paper.paste(rendered, (px, py), rendered)

        self._photo_image = ImageTk.PhotoImage(paper)
        self.canvas.delete("all")
        self.canvas.create_image(0, 0, anchor="nw", image=self._photo_image)

        cx, cy, rx, ry = self.template.face_box
        mcx = cx + self.transform.mask_offset_x
        if self.show_back:
            mcx = tw - mcx
        mcy = cy + self.transform.mask_offset_y
        mrx = rx * self.transform.mask_scale_x
        mry = ry * self.transform.mask_scale_y

        dcx = px + mcx * scale
        dcy = py + mcy * scale

        if self.edit_mode == "Molde":
            drx = mrx * scale
            dry = mry * scale
            self.canvas.create_oval(
                dcx - drx,
                dcy - dry,
                dcx + drx,
                dcy + dry,
                outline="#00A86B",
                width=2,
                dash=(4, 3),
            )

        if not self.transform.photo_path and not self.template.face_text:
            self.canvas.create_text(
                dcx,
                dcy,
                text="Arraste\na foto aqui",
                fill="#5F6368",
                font=("Segoe UI", 10, "bold"),
                justify="center",
            )


class BirthdayModuleView(ctk.CTkFrame):
    """Interactive view for the Birthday card module with live preview and editable fields."""

    PREVIEW_W = 324
    PREVIEW_H = 580

    def __init__(
        self,
        master: tk.Misc,
        composer: BirthdayComposer,
        on_change_callback,
    ) -> None:
        super().__init__(master, fg_color="transparent")
        self.composer = composer
        self.on_change_callback = on_change_callback
        self.state = BirthdayState()

        self._photo_image: Optional[ImageTk.PhotoImage] = None
        self._canvas_img_id: Optional[int] = None
        self._canvas_hint_id: Optional[int] = None
        self._drag_start: Optional[tuple[int, int]] = None
        self._drag_origin_offset: tuple[float, float] = (0.0, 0.0)
        self._text_after_id: Optional[str] = None
        self._preview_after_id: Optional[str] = None
        self._refine_after_id: Optional[str] = None
        self._preview_fast_pending: bool = False

        self._build_ui()
        self._bind_dnd()
        self.refresh_preview()

    def _build_ui(self) -> None:
        wrapper = ctk.CTkFrame(
            self,
            corner_radius=12,
            border_width=1,
            border_color="#333842",
        )
        wrapper.pack(fill="both", expand=True, padx=8, pady=8)

        # Left column: live 9:16 card preview
        left = ctk.CTkFrame(wrapper, fg_color="transparent")
        left.pack(side="left", fill="y", padx=(18, 12), pady=14)

        self.canvas = tk.Canvas(
            left,
            width=self.PREVIEW_W,
            height=self.PREVIEW_H,
            bg="#1E222A",
            highlightthickness=2,
            highlightbackground="#444B58",
            cursor="hand2",
        )
        self.canvas.pack(anchor="center")

        self.canvas.bind("<ButtonPress-1>", self._on_mouse_down)
        self.canvas.bind("<B1-Motion>", self._on_mouse_drag)
        self.canvas.bind("<ButtonRelease-1>", self._on_mouse_up)
        self.canvas.bind("<MouseWheel>", self._on_mouse_wheel)

        # Right column: editable text fields and photo controls
        right = ctk.CTkFrame(wrapper, fg_color="transparent")
        right.pack(side="left", fill="both", expand=True, padx=(12, 20), pady=14)

        # Header + status
        hdr = ctk.CTkFrame(right, fg_color="transparent")
        hdr.pack(fill="x", pady=(0, 10))

        ctk.CTkLabel(
            hdr,
            text="Cartão de Aniversário — IZIEdit",
            font=ctk.CTkFont(size=16, weight="bold"),
        ).pack(side="left")

        self.status_label = ctk.CTkLabel(
            hdr,
            text="Sem foto",
            font=ctk.CTkFont(size=12),
            text_color="#9AA0A6",
        )
        self.status_label.pack(side="right")

        # Editable text fields card
        text_box = ctk.CTkFrame(right, corner_radius=10, fg_color="#232730")
        text_box.pack(fill="x", pady=(0, 12))

        ctk.CTkLabel(
            text_box,
            text="Nome do Aniversariante",
            font=ctk.CTkFont(size=12, weight="bold"),
        ).pack(anchor="w", padx=12, pady=(10, 2))

        self.name_var = ctk.StringVar(value=self.state.person_name)
        self.name_var.trace_add("write", self._on_text_changed)
        self.name_entry = ctk.CTkEntry(
            text_box,
            textvariable=self.name_var,
            placeholder_text="Ex: Sérgio Henrique",
            height=34,
        )
        self.name_entry.pack(fill="x", padx=12, pady=(0, 8))

        ctk.CTkLabel(
            text_box,
            text="Data do Aniversário",
            font=ctk.CTkFont(size=12, weight="bold"),
        ).pack(anchor="w", padx=12, pady=(2, 2))

        self.date_entry = ctk.CTkEntry(
            text_box,
            placeholder_text="DD/MM/AAAA",
            height=34,
        )
        self.date_entry.insert(0, self.state.birth_date)
        self.date_entry.pack(fill="x", padx=12, pady=(0, 12))
        self.date_entry._entry.bind("<KeyRelease>", self._on_date_key_release)
        self.date_entry._entry.bind("<<Paste>>", self._on_date_paste)

        # Photo controls card
        photo_box = ctk.CTkFrame(right, corner_radius=10, fg_color="#232730")
        photo_box.pack(fill="x", pady=(0, 12))

        self.btn_choose = ctk.CTkButton(
            photo_box,
            text="Escolher Foto",
            command=self.choose_photo,
            height=34,
        )
        self.btn_choose.pack(fill="x", padx=12, pady=(12, 6))

        ctk.CTkLabel(
            photo_box,
            text="Arraste a foto no cartão para mover ou use o scroll para dar zoom.",
            font=ctk.CTkFont(size=11),
            text_color="#9AA0A6",
            justify="left",
        ).pack(anchor="w", padx=12, pady=(0, 8))

        ctk.CTkLabel(
            photo_box, text="Zoom da Foto", font=ctk.CTkFont(size=12)
        ).pack(anchor="w", padx=12)
        self.zoom_slider = ctk.CTkSlider(
            photo_box,
            from_=0.4,
            to=2.5,
            number_of_steps=84,
            command=self._on_zoom_slider,
        )
        self.zoom_slider.set(1.0)
        self.zoom_slider.pack(fill="x", padx=12, pady=(2, 8))

        ctk.CTkLabel(
            photo_box, text="Girar (°)", font=ctk.CTkFont(size=12)
        ).pack(anchor="w", padx=12)
        self.rot_slider = ctk.CTkSlider(
            photo_box,
            from_=-30.0,
            to=30.0,
            number_of_steps=60,
            command=self._on_rot_slider,
        )
        self.rot_slider.set(0.0)
        self.rot_slider.pack(fill="x", padx=12, pady=(2, 10))

        row_btns = ctk.CTkFrame(photo_box, fg_color="transparent")
        row_btns.pack(fill="x", padx=12, pady=(0, 8))

        ctk.CTkButton(
            row_btns,
            text="Espelhar",
            height=30,
            fg_color="#3A3F4B",
            hover_color="#4B5262",
            command=self._toggle_flip,
        ).pack(side="left", expand=True, fill="x", padx=(0, 4))

        ctk.CTkButton(
            row_btns,
            text="Centralizar",
            height=30,
            fg_color="#3A3F4B",
            hover_color="#4B5262",
            command=self._reset_position,
        ).pack(side="left", expand=True, fill="x", padx=(4, 0))

        ctk.CTkButton(
            photo_box,
            text="Remover Foto",
            height=30,
            fg_color="#5A2A2A",
            hover_color="#7A3636",
            command=self.clear_photo,
        ).pack(fill="x", padx=12, pady=(0, 12))

    def _bind_dnd(self) -> None:
        for widget in (self, self.canvas):
            widget.drop_target_register(DND_FILES)
            widget.dnd_bind("<<Drop>>", self._on_drop_files)

    def _on_drop_files(self, event) -> None:
        try:
            paths = list(self.tk.splitlist(event.data))
        except tk.TclError:
            paths = [event.data]

        for path in paths:
            ext = os.path.splitext(path)[1].lower()
            if ext in SUPPORTED_EXTENSIONS and os.path.isfile(path):
                self.set_photo(path)
                break

    def choose_photo(self) -> None:
        path = filedialog.askopenfilename(
            title="Selecionar foto do aniversariante",
            filetypes=[
                ("Imagens", "*.png *.jpg *.jpeg *.webp *.bmp *.tiff"),
                ("Todos os arquivos", "*.*"),
            ],
        )
        if path:
            self.set_photo(path)

    def set_photo(self, path: str) -> None:
        self.state.photo_path = path
        self.state.reset_photo_adjustments()
        self.zoom_slider.set(1.0)
        self.rot_slider.set(0.0)
        filename = os.path.basename(path)
        short_name = filename if len(filename) <= 28 else filename[:25] + "..."
        self.status_label.configure(text=short_name, text_color="#66BB6A")
        self.refresh_preview()
        self.on_change_callback()

    def clear_photo(self) -> None:
        if self.state.photo_path:
            self.composer.clear_photo_cache(self.state.photo_path)
        self.state.photo_path = None
        self.state.reset_photo_adjustments()
        self.zoom_slider.set(1.0)
        self.rot_slider.set(0.0)
        self.status_label.configure(text="Sem foto", text_color="#9AA0A6")
        self.refresh_preview()
        self.on_change_callback()

    def clear_all(self) -> None:
        self.clear_photo()
        self.name_var.set("")

    def _apply_date_mask(self) -> None:
        inner = self.date_entry._entry
        raw = inner.get()
        cursor_pos = inner.index("insert")
        formatted, new_pos = _format_date_with_cursor(raw, cursor_pos)
        if formatted != raw:
            inner.delete(0, "end")
            inner.insert(0, formatted)
            inner.icursor(new_pos)
        if self.state.birth_date != formatted:
            self.state.birth_date = formatted
            self._schedule_text_preview()

    def _on_date_key_release(self, _event=None) -> None:
        self._apply_date_mask()

    def _on_date_paste(self, _event=None) -> None:
        self.after_idle(self._apply_date_mask)

    def _on_text_changed(self, *_args) -> None:
        self.state.person_name = self.name_var.get()
        self._schedule_text_preview()

    def _schedule_text_preview(self) -> None:
        if self._text_after_id is not None:
            self.after_cancel(self._text_after_id)
        self._text_after_id = self.after(120, self._flush_text_preview)

    def _flush_text_preview(self) -> None:
        self._text_after_id = None
        self.refresh_preview()

    def _schedule_preview_refresh(
        self,
        fast: bool = True,
        schedule_refine: bool = False,
    ) -> None:
        """Coalesce rapid drag/wheel/slider events so only the latest state is rendered."""
        if self._refine_after_id is not None:
            self.after_cancel(self._refine_after_id)
            self._refine_after_id = None

        self._preview_fast_pending = fast
        if self._preview_after_id is None:
            self._preview_after_id = self.after_idle(self._flush_preview_refresh)

        if schedule_refine:
            self._refine_after_id = self.after(120, self._flush_refine_preview)

    def _flush_preview_refresh(self) -> None:
        self._preview_after_id = None
        self.refresh_preview(fast=self._preview_fast_pending)

    def _flush_refine_preview(self) -> None:
        self._refine_after_id = None
        self.refresh_preview(fast=False)

    def _on_zoom_slider(self, value: float) -> None:
        self.state.zoom = float(value)
        if self.state.photo_path:
            self._schedule_preview_refresh(fast=True, schedule_refine=True)

    def _on_rot_slider(self, value: float) -> None:
        self.state.rotation = float(value)
        if self.state.photo_path:
            self._schedule_preview_refresh(fast=True, schedule_refine=True)

    def _toggle_flip(self) -> None:
        if not self.state.photo_path:
            return
        self.state.flip_h = not self.state.flip_h
        self.refresh_preview(fast=False)

    def _reset_position(self) -> None:
        if not self.state.photo_path:
            return
        self.state.reset_photo_adjustments()
        self.zoom_slider.set(1.0)
        self.rot_slider.set(0.0)
        self.refresh_preview(fast=False)

    def _on_mouse_down(self, event) -> None:
        if not self.state.photo_path:
            self.choose_photo()
            return
        self._drag_start = (event.x, event.y)
        self._drag_origin_offset = (self.state.offset_x, self.state.offset_y)

    def _on_mouse_drag(self, event) -> None:
        if self._drag_start is None or not self.state.photo_path:
            return
        dx = event.x - self._drag_start[0]
        dy = event.y - self._drag_start[1]
        scale = min(self.PREVIEW_W / CARD_W, self.PREVIEW_H / CARD_H)
        self.state.offset_x = self._drag_origin_offset[0] + dx / scale
        self.state.offset_y = self._drag_origin_offset[1] + dy / scale
        self._schedule_preview_refresh(fast=True, schedule_refine=False)

    def _on_mouse_up(self, _event) -> None:
        was_dragging = self._drag_start is not None
        self._drag_start = None
        if was_dragging and self.state.photo_path:
            if self._preview_after_id is not None:
                self.after_cancel(self._preview_after_id)
                self._preview_after_id = None
            self.refresh_preview(fast=False)

    def _on_mouse_wheel(self, event) -> None:
        if not self.state.photo_path:
            return
        delta = 0.06 if event.delta > 0 else -0.06
        new_zoom = min(2.5, max(0.4, self.state.zoom + delta))
        self.state.zoom = new_zoom
        self.zoom_slider.set(new_zoom)
        self._schedule_preview_refresh(fast=True, schedule_refine=True)

    def refresh_preview(self, fast: bool = False) -> None:
        scale = min(self.PREVIEW_W / CARD_W, self.PREVIEW_H / CARD_H)
        disp_w = max(1, int(round(CARD_W * scale)))
        disp_h = max(1, int(round(CARD_H * scale)))

        rendered = self.composer.render_preview(
            self.state,
            target_size=(disp_w, disp_h),
            fast=fast,
        )
        self._photo_image = ImageTk.PhotoImage(rendered)
        px = (self.PREVIEW_W - disp_w) // 2
        py = (self.PREVIEW_H - disp_h) // 2
        if self._canvas_img_id is None:
            self._canvas_img_id = self.canvas.create_image(
                px, py, anchor="nw", image=self._photo_image
            )
        else:
            self.canvas.coords(self._canvas_img_id, px, py)
            self.canvas.itemconfigure(self._canvas_img_id, image=self._photo_image)

        if not self.state.photo_path:
            cx = px + (CARD_W / 2.0) * scale
            cy = py + (855 + 1120 / 2.0) * scale
            if self._canvas_hint_id is None:
                self._canvas_hint_id = self.canvas.create_text(
                    cx,
                    cy,
                    text="Arraste a foto aqui\nou clique para escolher",
                    fill="#8A5A2B",
                    font=("Segoe UI", 11, "bold"),
                    justify="center",
                )
            else:
                self.canvas.coords(self._canvas_hint_id, cx, cy)
                self.canvas.tag_raise(self._canvas_hint_id)
        elif self._canvas_hint_id is not None:
            self.canvas.delete(self._canvas_hint_id)
            self._canvas_hint_id = None


class HomeModuleView(ctk.CTkFrame):
    """Home screen showing clickable module preview thumbnails with nomenclature below."""

    THUMB_W = 240
    THUMB_H = 330

    def __init__(
        self,
        master: tk.Misc,
        doll_composer: DollComposer,
        birthday_composer: BirthdayComposer,
        on_select_module,
    ) -> None:
        super().__init__(master, fg_color="transparent")
        self.doll_composer = doll_composer
        self.birthday_composer = birthday_composer
        self.on_select_module = on_select_module
        self._ctk_images: List[ctk.CTkImage] = []

        self._build_ui()

    def _make_natal_thumbnail(self) -> Image.Image:
        """Build a clean 2x2 collage thumbnail of the 4 Christmas dolls."""
        w, h = self.THUMB_W, self.THUMB_H
        bg = Image.new("RGB", (w, h), (255, 255, 255))
        pad = 10
        gap = 8
        cell_w = (w - 2 * pad - gap) // 2
        cell_h = (h - 2 * pad - gap) // 2

        for idx, tmpl in enumerate(BASE_TEMPLATES):
            img = self.doll_composer.get_template(tmpl)
            scale = min(cell_w / img.width, cell_h / img.height)
            rw = max(1, int(round(img.width * scale)))
            rh = max(1, int(round(img.height * scale)))
            resized = img.resize((rw, rh), Image.Resampling.LANCZOS)
            col = idx % 2
            row = idx // 2
            cx = pad + col * (cell_w + gap) + (cell_w - rw) // 2
            cy = pad + row * (cell_h + gap) + (cell_h - rh) // 2
            bg.paste(resized, (cx, cy), resized)
        return bg

    def _make_birthday_thumbnail(self) -> Image.Image:
        """Build a crisp miniature preview of the IZIEdit Birthday card."""
        w, h = self.THUMB_W, self.THUMB_H
        sample = BirthdayState(person_name="NOME AQUI", birth_date="07/07/2027")
        scale = min(w / CARD_W, h / CARD_H)
        rw = max(1, int(round(CARD_W * scale)))
        rh = max(1, int(round(CARD_H * scale)))
        rendered = self.birthday_composer.render_card(sample, target_size=(rw, rh))
        canvas_img = Image.new("RGB", (w, h), (30, 34, 42))
        canvas_img.paste(rendered, ((w - rw) // 2, (h - rh) // 2))
        return canvas_img

    def _add_module_card(
        self,
        parent: tk.Misc,
        module_name: str,
        thumb_img: Image.Image,
    ) -> None:
        card = ctk.CTkFrame(
            parent,
            corner_radius=14,
            border_width=2,
            border_color="#333842",
            fg_color="#232730",
            cursor="hand2",
        )
        card.pack(side="left", padx=18, pady=16)

        ctk_img = ctk.CTkImage(
            light_image=thumb_img,
            dark_image=thumb_img,
            size=(self.THUMB_W, self.THUMB_H),
        )
        self._ctk_images.append(ctk_img)

        img_label = ctk.CTkLabel(card, image=ctk_img, text="", cursor="hand2")
        img_label.pack(padx=14, pady=(14, 10))

        title_label = ctk.CTkLabel(
            card,
            text=module_name,
            font=ctk.CTkFont(size=16, weight="bold"),
            cursor="hand2",
        )
        title_label.pack(padx=14, pady=(0, 14))

        def _open(_event=None) -> None:
            self.on_select_module(module_name)

        def _on_enter(_event=None) -> None:
            card.configure(border_color="#2E7D32", fg_color="#2A303C")

        def _on_leave(_event=None) -> None:
            card.configure(border_color="#333842", fg_color="#232730")

        for widget in (card, img_label, title_label):
            widget.bind("<Button-1>", _open)
            widget.bind("<Enter>", _on_enter)
            widget.bind("<Leave>", _on_leave)

    def _build_ui(self) -> None:
        center_wrap = ctk.CTkFrame(self, fg_color="transparent")
        center_wrap.place(relx=0.5, rely=0.5, anchor="center")

        self._add_module_card(
            center_wrap,
            NatalBonecosApp.MODULE_NATAL,
            self._make_natal_thumbnail(),
        )
        self._add_module_card(
            center_wrap,
            NatalBonecosApp.MODULE_ANIVERSARIO,
            self._make_birthday_thumbnail(),
        )


class NatalBonecosApp(ctk.CTk, TkinterDnD.DnDWrapper):
    """Main window combining CustomTkinter UI with native Windows Drag & Drop."""

    MODULE_HOME = "Home"
    MODULE_NATAL = "Bonecos de Natal"
    MODULE_ANIVERSARIO = "Aniversário"

    def __init__(self) -> None:
        super().__init__()
        self.TkdndVersion = TkinterDnD._require(self)

        self.title("IZIEdit")
        self.geometry("1120x820")
        self.minsize(980, 740)
        icon_file = resource_path(os.path.join("assets", "iziedit.ico"))
        if os.path.isfile(icon_file):
            try:
                self.iconbitmap(icon_file)
            except tk.TclError:
                pass

        self.composer = DollComposer()
        self.birthday_composer = BirthdayComposer()
        self.cards: List[DollSlotCard] = []
        self.current_module = self.MODULE_HOME

        self._build_header()
        self._build_content()
        self._build_footer()
        self._apply_module_view(self.MODULE_HOME)

    def _build_header(self) -> None:
        top = ctk.CTkFrame(self, corner_radius=0, fg_color="#1E222A")
        top.pack(fill="x", padx=0, pady=0)

        title_row = ctk.CTkFrame(top, fg_color="transparent")
        title_row.pack(fill="x", padx=16, pady=(12, 8))

        self.header_title = ctk.CTkLabel(
            title_row,
            text="Bonecos de Natal — Frente & Verso",
            font=ctk.CTkFont(size=20, weight="bold"),
        )
        self.header_title.pack(side="left")

        self.header_subtitle = ctk.CTkLabel(
            title_row,
            text="Arraste 4 fotos nos bonecos, ajuste o rosto com o mouse e exporte o PDF pronto para impressão.",
            font=ctk.CTkFont(size=12),
            text_color="#B0B7C3",
        )
        self.header_subtitle.pack(side="left", padx=(16, 0))

        toolbar = ctk.CTkFrame(top, fg_color="transparent")
        toolbar.pack(fill="x", padx=16, pady=(0, 12))

        self.module_var = ctk.StringVar(value=self.MODULE_HOME)
        self.module_menu = ctk.CTkOptionMenu(
            toolbar,
            values=[self.MODULE_HOME, self.MODULE_NATAL, self.MODULE_ANIVERSARIO],
            variable=self.module_var,
            command=self._on_module_change,
            width=165,
            height=34,
            font=ctk.CTkFont(size=13, weight="bold"),
        )
        self.module_menu.pack(side="left", padx=(0, 8))

        # --- Natal module toolbar controls (unchanged visual elements) ---
        self.natal_toolbar = ctk.CTkFrame(toolbar, fg_color="transparent")
        self.natal_toolbar.pack(side="left", fill="x", expand=True)

        self.side_var = ctk.StringVar(value="Frente")
        self.side_switch = ctk.CTkSegmentedButton(
            self.natal_toolbar,
            values=["Frente", "Verso (Espelhado)"],
            variable=self.side_var,
            command=self._on_toggle_side,
            height=34,
        )
        self.side_switch.pack(side="left", padx=(0, 12))

        self.layout_var = ctk.StringVar(value="A4 - 4 por folha (Frente & Verso)")
        self.layout_menu = ctk.CTkOptionMenu(
            self.natal_toolbar,
            values=[
                "A4 - 4 por folha (Frente & Verso)",
                "A4 - 1 por folha (Frente & Verso)",
            ],
            variable=self.layout_var,
            width=250,
            height=34,
        )
        self.layout_menu.pack(side="left", padx=(0, 12))

        self.guides_var = ctk.BooleanVar(value=True)
        ctk.CTkCheckBox(
            self.natal_toolbar,
            text="Guias de corte",
            variable=self.guides_var,
        ).pack(side="left", padx=(0, 12))

        ctk.CTkButton(
            self.natal_toolbar,
            text="Limpar Tudo",
            command=self._clear_all,
            fg_color="#4A4E58",
            hover_color="#5C616E",
            width=110,
            height=34,
        ).pack(side="left")

        self.btn_export = ctk.CTkButton(
            self.natal_toolbar,
            text="Exportar PDF para Impressão",
            command=self._export_pdf,
            fg_color="#2E7D32",
            hover_color="#1B5E20",
            font=ctk.CTkFont(size=14, weight="bold"),
            height=36,
            width=230,
        )
        self.btn_export.pack(side="right")

        # --- Birthday module toolbar controls ---
        self.birthday_toolbar = ctk.CTkFrame(toolbar, fg_color="transparent")

        ctk.CTkButton(
            self.birthday_toolbar,
            text="Limpar Tudo",
            command=self._clear_birthday,
            fg_color="#4A4E58",
            hover_color="#5C616E",
            width=110,
            height=34,
        ).pack(side="left")

        ctk.CTkButton(
            self.birthday_toolbar,
            text="Exportar PDF",
            command=self._export_birthday_pdf,
            fg_color="#2E7D32",
            hover_color="#1B5E20",
            font=ctk.CTkFont(size=14, weight="bold"),
            height=36,
            width=140,
        ).pack(side="right")

        ctk.CTkButton(
            self.birthday_toolbar,
            text="Exportar PNG",
            command=self._export_birthday_png,
            fg_color="#D97706",
            hover_color="#B45309",
            font=ctk.CTkFont(size=14, weight="bold"),
            height=36,
            width=140,
        ).pack(side="right", padx=(0, 8))

        self.btn_copy_bday = ctk.CTkButton(
            self.birthday_toolbar,
            text="Copiar Imagem",
            command=self._copy_birthday_to_clipboard,
            fg_color="#1565C0",
            hover_color="#0D47A1",
            font=ctk.CTkFont(size=14, weight="bold"),
            height=36,
            width=155,
        )
        self.btn_copy_bday.pack(side="right", padx=(0, 8))

    def _build_content(self) -> None:
        self.content_area = ctk.CTkFrame(self, fg_color="transparent")
        self.content_area.pack(fill="both", expand=True, padx=14, pady=12)

        # Home gallery view
        self.home_view = HomeModuleView(
            self.content_area,
            self.composer,
            self.birthday_composer,
            self._select_module_from_home,
        )

        # Natal 2x2 grid
        self.natal_grid = ctk.CTkFrame(self.content_area, fg_color="transparent")
        self.natal_grid.grid_columnconfigure(0, weight=1)
        self.natal_grid.grid_columnconfigure(1, weight=1)
        self.natal_grid.grid_rowconfigure(0, weight=1)
        self.natal_grid.grid_rowconfigure(1, weight=1)

        for idx, tmpl in enumerate(BASE_TEMPLATES):
            card = DollSlotCard(self.natal_grid, tmpl, self.composer, self._update_status)
            card.grid(row=idx // 2, column=idx % 2, padx=8, pady=8, sticky="nsew")
            self.cards.append(card)

        # Birthday module view
        self.birthday_view = BirthdayModuleView(
            self.content_area,
            self.birthday_composer,
            self._update_status,
        )

    def _build_footer(self) -> None:
        footer = ctk.CTkFrame(self, height=28, corner_radius=0, fg_color="#181B20")
        footer.pack(fill="x", side="bottom")
        self.footer_label = ctk.CTkLabel(
            footer,
            text="0 de 4 fotos carregadas",
            font=ctk.CTkFont(size=12),
            text_color="#9AA0A6",
        )
        self.footer_label.pack(side="left", padx=16, pady=4)

    def _select_module_from_home(self, module_name: str) -> None:
        self.module_var.set(module_name)
        self._apply_module_view(module_name)

    def _on_module_change(self, selected: str) -> None:
        if selected == self.current_module:
            return
        self._apply_module_view(selected)

    def _apply_module_view(self, selected: str) -> None:
        self.current_module = selected

        self.natal_toolbar.pack_forget()
        self.birthday_toolbar.pack_forget()
        self.home_view.pack_forget()
        self.natal_grid.pack_forget()
        self.birthday_view.pack_forget()

        if selected == self.MODULE_HOME:
            self.title("IZIEdit — Home")
            self.header_title.configure(text="Home")
            self.header_subtitle.configure(
                text="Selecione um módulo abaixo ou pelo menu acima."
            )
            self.home_view.pack(fill="both", expand=True)
        elif selected == self.MODULE_ANIVERSARIO:
            self.title("IZIEdit — Aniversário")
            self.header_title.configure(text="Aniversário — Cartão Personalizado")
            self.header_subtitle.configure(
                text="Arraste ou selecione a foto, edite o nome e a data e exporte em PNG ou PDF."
            )
            self.birthday_toolbar.pack(side="left", fill="x", expand=True)
            self.birthday_view.pack(fill="both", expand=True)
        else:
            self.title("IZIEdit — Bonecos de Natal")
            self.header_title.configure(text="Bonecos de Natal — Frente & Verso")
            self.header_subtitle.configure(
                text="Arraste 4 fotos nos bonecos, ajuste o rosto com o mouse e exporte o PDF pronto para impressão."
            )
            self.natal_toolbar.pack(side="left", fill="x", expand=True)
            self.natal_grid.pack(fill="both", expand=True)

        self._update_status()

    def _update_status(self) -> None:
        if self.current_module == self.MODULE_HOME:
            self.footer_label.configure(text="2 módulos disponíveis")
            return
        if self.current_module == self.MODULE_ANIVERSARIO:
            if self.birthday_view.state.photo_path:
                fname = os.path.basename(self.birthday_view.state.photo_path)
                self.footer_label.configure(text=f"Foto carregada: {fname}")
            else:
                self.footer_label.configure(text="Nenhuma foto carregada")
            return

        loaded = sum(1 for c in self.cards if c.transform.photo_path is not None)
        self.footer_label.configure(text=f"{loaded} de 4 fotos carregadas")

    def _on_toggle_side(self, choice: str) -> None:
        show_back = choice.startswith("Verso")
        for card in self.cards:
            card.set_preview_back(show_back)

    def _clear_all(self) -> None:
        for card in self.cards:
            card.clear_photo()

    def _clear_birthday(self) -> None:
        self.birthday_view.clear_all()

    def _default_birthday_filename(self, ext: str) -> str:
        name = self.birthday_view.state.person_name.strip()
        if name:
            safe = "".join(c if c.isalnum() or c in (" ", "_", "-") else "_" for c in name)
            safe = "_".join(safe.split())
            return f"Aniversario_{safe}.{ext}"
        return f"Cartao_Aniversario.{ext}"

    def _copy_birthday_to_clipboard(self) -> None:
        try:
            card = self.birthday_composer.render_card(self.birthday_view.state)
            _copy_pil_image_to_clipboard(card)
        except Exception as exc:
            messagebox.showerror(
                "Erro ao copiar imagem",
                f"Não foi possível copiar para a área de transferência:\n{exc}",
            )
            return

        self.btn_copy_bday.configure(text="Copiado! (Ctrl+V)", fg_color="#2E7D32")
        self.footer_label.configure(
            text="Cartão copiado! Use Ctrl+V no WhatsApp, Teams ou e-mail."
        )
        self.after(
            2200,
            lambda: (
                self.btn_copy_bday.configure(text="Copiar Imagem", fg_color="#1565C0"),
                self._update_status(),
            ),
        )

    def _export_birthday_png(self) -> None:
        output_path = filedialog.asksaveasfilename(
            title="Salvar Cartão de Aniversário (PNG)",
            defaultextension=".png",
            initialfile=self._default_birthday_filename("png"),
            filetypes=[("Imagem PNG", "*.png")],
        )
        if not output_path:
            return
        try:
            export_birthday_png(
                output_path=output_path,
                state=self.birthday_view.state,
                composer=self.birthday_composer,
            )
        except Exception as exc:
            messagebox.showerror("Erro ao exportar PNG", f"Não foi possível gerar o PNG:\n{exc}")
            return

        open_now = messagebox.askyesno(
            "PNG gerado com sucesso!",
            f"Arquivo salvo em:\n{output_path}\n\nDeseja abrir a imagem agora?",
        )
        if open_now:
            os.startfile(output_path)

    def _export_birthday_pdf(self) -> None:
        output_path = filedialog.asksaveasfilename(
            title="Salvar Cartão de Aniversário (PDF)",
            defaultextension=".pdf",
            initialfile=self._default_birthday_filename("pdf"),
            filetypes=[("Documento PDF", "*.pdf")],
        )
        if not output_path:
            return
        try:
            export_birthday_pdf(
                output_path=output_path,
                state=self.birthday_view.state,
                composer=self.birthday_composer,
            )
        except Exception as exc:
            messagebox.showerror("Erro ao exportar PDF", f"Não foi possível gerar o PDF:\n{exc}")
            return

        open_now = messagebox.askyesno(
            "PDF gerado com sucesso!",
            f"Arquivo salvo em:\n{output_path}\n\nDeseja abrir o PDF agora?",
        )
        if open_now:
            os.startfile(output_path)

    def _export_pdf(self) -> None:
        output_path = filedialog.asksaveasfilename(
            title="Salvar PDF para Impressão",
            defaultextension=".pdf",
            initialfile="Bonecos_de_Natal_Frente_Verso.pdf",
            filetypes=[("Documento PDF", "*.pdf")],
        )
        if not output_path:
            return

        layout_mode = (
            "a4_1up"
            if self.layout_var.get().startswith("A4 - 1 por folha")
            else "a4_4up"
        )

        try:
            export_dolls_pdf(
                output_path=output_path,
                templates=[c.template for c in self.cards],
                transforms=[c.transform for c in self.cards],
                composer=self.composer,
                layout_mode=layout_mode,
                show_cut_guides=self.guides_var.get(),
            )
        except Exception as exc:
            messagebox.showerror("Erro ao exportar PDF", f"Não foi possível gerar o PDF:\n{exc}")
            return

        open_now = messagebox.askyesno(
            "PDF gerado com sucesso!",
            f"Arquivo salvo em:\n{output_path}\n\nDeseja abrir o PDF agora?",
        )
        if open_now:
            os.startfile(output_path)


def main() -> None:
    app = NatalBonecosApp()
    app.mainloop()


if __name__ == "__main__":
    main()
