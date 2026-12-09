"""Desktop application for placing collaborator photos into 4 Christmas doll templates."""

from __future__ import annotations

import os
import tkinter as tk
from tkinter import filedialog, messagebox
from typing import List, Optional

import customtkinter as ctk
from PIL import Image, ImageTk
from tkinterdnd2 import DND_FILES, TkinterDnD

from image_composer import DollComposer, PhotoTransform
from pdf_exporter import export_dolls_pdf
from templates_config import BASE_TEMPLATES, TEMPLATES, DollTemplate

SUPPORTED_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".tiff"}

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


class NatalBonecosApp(ctk.CTk, TkinterDnD.DnDWrapper):
    """Main window combining CustomTkinter UI with native Windows Drag & Drop."""

    def __init__(self) -> None:
        super().__init__()
        self.TkdndVersion = TkinterDnD._require(self)

        self.title("Bonecos de Natal — Montador Frente e Verso")
        self.geometry("1120x820")
        self.minsize(980, 740)

        self.composer = DollComposer()
        self.cards: List[DollSlotCard] = []

        self._build_header()
        self._build_grid()
        self._build_footer()

    def _build_header(self) -> None:
        top = ctk.CTkFrame(self, corner_radius=0, fg_color="#1E222A")
        top.pack(fill="x", padx=0, pady=0)

        title_row = ctk.CTkFrame(top, fg_color="transparent")
        title_row.pack(fill="x", padx=16, pady=(12, 8))

        ctk.CTkLabel(
            title_row,
            text="Bonecos de Natal — Frente & Verso",
            font=ctk.CTkFont(size=20, weight="bold"),
        ).pack(side="left")

        ctk.CTkLabel(
            title_row,
            text="Arraste 4 fotos nos bonecos, ajuste o rosto com o mouse e exporte o PDF pronto para impressão.",
            font=ctk.CTkFont(size=12),
            text_color="#B0B7C3",
        ).pack(side="left", padx=(16, 0))

        toolbar = ctk.CTkFrame(top, fg_color="transparent")
        toolbar.pack(fill="x", padx=16, pady=(0, 12))

        ctk.CTkButton(
            toolbar,
            text="Selecionar 4 Fotos...",
            command=self._load_multiple_photos,
            height=34,
        ).pack(side="left", padx=(0, 8))

        self.side_var = ctk.StringVar(value="Frente")
        self.side_switch = ctk.CTkSegmentedButton(
            toolbar,
            values=["Frente", "Verso (Espelhado)"],
            variable=self.side_var,
            command=self._on_toggle_side,
            height=34,
        )
        self.side_switch.pack(side="left", padx=(0, 12))

        self.layout_var = ctk.StringVar(value="A4 - 4 por folha (Frente & Verso)")
        self.layout_menu = ctk.CTkOptionMenu(
            toolbar,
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
            toolbar,
            text="Guias de corte",
            variable=self.guides_var,
        ).pack(side="left", padx=(0, 12))

        ctk.CTkButton(
            toolbar,
            text="Limpar Tudo",
            command=self._clear_all,
            fg_color="#4A4E58",
            hover_color="#5C616E",
            width=110,
            height=34,
        ).pack(side="left")

        self.btn_export = ctk.CTkButton(
            toolbar,
            text="Exportar PDF para Impressão",
            command=self._export_pdf,
            fg_color="#2E7D32",
            hover_color="#1B5E20",
            font=ctk.CTkFont(size=14, weight="bold"),
            height=36,
            width=230,
        )
        self.btn_export.pack(side="right")

    def _build_grid(self) -> None:
        grid = ctk.CTkFrame(self, fg_color="transparent")
        grid.pack(fill="both", expand=True, padx=14, pady=12)
        grid.grid_columnconfigure(0, weight=1)
        grid.grid_columnconfigure(1, weight=1)
        grid.grid_rowconfigure(0, weight=1)
        grid.grid_rowconfigure(1, weight=1)

        for idx, tmpl in enumerate(BASE_TEMPLATES):
            card = DollSlotCard(grid, tmpl, self.composer, self._update_status)
            card.grid(row=idx // 2, column=idx % 2, padx=8, pady=8, sticky="nsew")
            self.cards.append(card)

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

    def _update_status(self) -> None:
        loaded = sum(1 for c in self.cards if c.transform.photo_path is not None)
        self.footer_label.configure(text=f"{loaded} de 4 fotos carregadas")

    def _on_toggle_side(self, choice: str) -> None:
        show_back = choice.startswith("Verso")
        for card in self.cards:
            card.set_preview_back(show_back)

    def _load_multiple_photos(self) -> None:
        paths = filedialog.askopenfilenames(
            title="Selecione até 4 fotos de colaboradores",
            filetypes=[
                ("Imagens", "*.png *.jpg *.jpeg *.webp *.bmp *.tiff"),
                ("Todos os arquivos", "*.*"),
            ],
        )
        if not paths:
            return
        for card, path in zip(self.cards, paths[:4]):
            card.set_photo(path)

    def _clear_all(self) -> None:
        for card in self.cards:
            card.clear_photo()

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
