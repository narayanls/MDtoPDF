"""Painel lateral de opções do PDF.

As preferências são gravadas diretamente nas chaves lidas por
converter.ExportOptions — a prévia e a exportação sempre usam exatamente o
que está aqui.
"""

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gdk, Gtk  # noqa: E402

from core.i18n import _  # noqa: E402


class OptionsPanel(Gtk.ScrolledWindow):
    def __init__(self, parent, on_changed):
        super().__init__(hscrollbar_policy=Gtk.PolicyType.NEVER, vexpand=True)
        self.parent = parent
        self.on_changed = on_changed
        self.settings = parent.settings
        self._syncing = False  # ignora o sinal ao ajustar valores programaticamente

        self.color_buttons = {}
        self.entries = {}
        self.spinners = {}
        self.toggles = {}
        self.combos = {}  # chave → (linha, [ids])

        # Margens pensadas para o cartão flutuante (o título fica logo acima).
        content = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=20,
                          margin_top=6, margin_bottom=16, margin_start=14, margin_end=14)
        self.set_child(content)

        # ------------------------------------------------------------- papel/layout
        group = self._group(content, _("Page"))
        self._combo(group, "page_size", _("Paper size"),
                    [(n, n) for n in ("A4", "A5", "Letter", "Legal")])
        self._combo(group, "landscape", _("Orientation"),
                    [("portrait", _("Portrait")), ("landscape", _("Landscape"))],
                    to_id=lambda v: "landscape" if v else "portrait",
                    from_id=lambda i: i == "landscape")
        self._combo(group, "margins", _("Margins"),
                    [("narrow", _("Narrow")), ("normal", _("Normal")), ("wide", _("Wide"))])

        # ------------------------------------------------------------ estilo/texto
        group = self._group(content, _("Style"))
        self._combo(group, "style", _("Theme"),
                    [("clean", _("Clean (sans-serif)")), ("classic", _("Classic (serif)"))])
        self._spin(group, "font_size", _("Font size"), 6.0, 24.0, 0.5, 1)
        self._spin(group, "line_height", _("Line spacing"), 1.0, 2.5, 0.05, 2)
        self._spin(group, "paragraph_spacing", _("Paragraph spacing"), 0.0, 2.0, 0.05, 2)
        self._spin(group, "corner_radius", _("Corner radius"), 0.0, 20.0, 1.0, 0)

        # ------------------------------------------------------------- conteúdo/pdf
        group = self._group(content, _("Content"))
        self._switch(group, "toc", _("Table of contents"))
        self._switch(group, "page_numbers", _("Page numbers"))
        self._switch(group, "highlight_code", _("Highlight code"))
        self._switch(group, "h1_page_break", _("New page before H1"))

        # --------------------------------------------------------------- aparência
        group = self._group(content, _("Appearance"))
        for key, label in (
            ("accent_color", _("Accent color")),           # links, caixas de tarefa, alertas
            ("text_color", _("Text color")),
            ("heading_color", _("Heading color")),
            ("background_color", _("Background color")),
            ("code_inline_bg", _("Inline code background")),
            ("code_block_bg", _("Code block background")),
            ("table_header_bg", _("Table header background")),
            ("table_zebra_bg", _("Alternating row background")),
            ("border_color", _("Border color")),
        ):
            self._color(group, key, label)

        reset = Gtk.Button(label=_("Reset to defaults"), halign=Gtk.Align.CENTER)
        reset.add_css_class("pill")
        reset.add_css_class("destructive-action")
        reset.connect("clicked", self._on_reset)
        content.append(reset)

    # ------------------------------------------------------------------ helpers
    def _group(self, box, title):
        group = Adw.PreferencesGroup(title=title)
        box.append(group)
        return group

    def _combo(self, group, key, title, items, to_id=None, from_id=None):
        to_id = to_id or (lambda v: v)
        from_id = from_id or (lambda i: i)
        ids = [i for i, _label in items]
        row = Adw.ComboRow(title=title, model=Gtk.StringList.new([lbl for _i, lbl in items]))
        current = to_id(self.settings.get(key))
        row.set_selected(ids.index(current) if current in ids else 0)
        row.connect("notify::selected",
                    lambda r, _p: self._emit(key, from_id(ids[r.get_selected()])))
        self.combos[key] = (row, ids, to_id)
        group.add(row)

    def _spin(self, group, key, title, low, high, step, digits):
        row = Adw.SpinRow.new_with_range(low, high, step)
        row.set_title(title)
        row.set_digits(digits)
        row.set_value(self.settings.get(key))
        row.connect("notify::value", lambda r, _p: self._emit(key, r.get_value()))
        self.spinners[key] = row
        group.add(row)

    def _switch(self, group, key, title):
        row = Adw.SwitchRow(title=title)
        row.set_active(bool(self.settings.get(key)))
        row.connect("notify::active", lambda r, _p: self._emit(key, r.get_active()))
        self.toggles[key] = row
        group.add(row)

    def _color(self, group, key, title):
        row = Adw.ActionRow(title=title)
        entry = Gtk.Entry(text=self.settings.get(key) or "", placeholder_text="#RRGGBB",
                          max_length=7, width_chars=8, max_width_chars=8,
                          valign=Gtk.Align.CENTER)
        entry.add_css_class("monospace")
        entry.connect("changed", self._on_color_entry, key)
        self.entries[key] = entry
        row.add_suffix(entry)
        # GTK4: ColorChooserButton não existe mais; usa-se ColorDialogButton (GTK >= 4.10)
        dialog = Gtk.ColorDialog(title=_("Pick a color"), with_alpha=False, modal=True)
        button = Gtk.ColorDialogButton(dialog=dialog, valign=Gtk.Align.CENTER)
        button.connect("notify::rgba", self._on_color_button, key)
        row.add_suffix(button)
        self.color_buttons[key] = button
        self._update_swatch(key)
        group.add(row)

    def _emit(self, key, value):
        if self._syncing:
            return
        self.settings.set(key, value)
        if self.on_changed:
            self.on_changed()

    def _set_entry_text(self, key, text):
        entry = self.entries.get(key)
        if entry is None:
            return
        previous, self._syncing = self._syncing, True
        if entry.get_text() != text:
            entry.set_text(text)
        self._syncing = previous

    def _update_swatch(self, key):
        """Reflete no botão a cor atual (sem abrir o diálogo)."""
        button = self.color_buttons.get(key)
        if button is None:
            return
        text = self.entries[key].get_text().strip()
        rgba = self._parse_color(text)
        if rgba is None:
            if text:
                return  # digitação incompleta: mantém a cor anterior
            rgba = Gdk.RGBA()  # vazio = padrão do tema → amostra transparente
            rgba.alpha = 0.0
        previous, self._syncing = self._syncing, True  # set_rgba emite notify::rgba
        try:
            button.set_rgba(rgba)
        except Exception:  # noqa: BLE001
            pass
        finally:
            self._syncing = previous

    @staticmethod
    def _parse_color(text):
        """Texto → Gdk.RGBA; aceita #rgb/#rrggbb/nome CSS/red, etc."""
        text = (text or "").strip()
        if not text:
            return None
        try:
            rgba = Gdk.RGBA()
            if rgba.parse(text):
                return rgba
        except Exception:  # noqa: BLE001
            pass
        return None

    # ----------------------------------------------------------- handlers cores
    def _on_color_entry(self, entry, key):
        text = entry.get_text().strip()
        rgba = self._parse_color(text)
        if rgba is None and text:
            # digitação incompleta (#1, #12…) — só guarda quando ficar válido
            return
        self._update_swatch(key)
        self._emit(key, text)

    def _on_color_button(self, button, _pspec, key):
        """Usuário escolheu uma cor no diálogo do botão."""
        if self._syncing:
            return
        rgba = button.get_rgba()
        hex_color = "#{:02x}{:02x}{:02x}".format(
            round(rgba.red * 255), round(rgba.green * 255), round(rgba.blue * 255))
        self._set_entry_text(key, hex_color)
        self._emit(key, hex_color)

    # ------------------------------------------------------------------- reset
    def _on_reset(self, _button):
        self.settings.reset_pdf_options()
        # Recarrega tudo na UI sem disparar a prévia várias vezes.
        self._syncing = True
        for key, (row, ids, to_id) in self.combos.items():
            value = to_id(self.settings.get(key))
            row.set_selected(ids.index(value) if value in ids else 0)
        for key, row in self.spinners.items():
            row.set_value(self.settings.get(key))
        for key, row in self.toggles.items():
            row.set_active(bool(self.settings.get(key)))
        for key, entry in self.entries.items():
            entry.set_text(self.settings.get(key) or "")
            self._update_swatch(key)
        self._syncing = False
        if self.on_changed:
            self.on_changed()