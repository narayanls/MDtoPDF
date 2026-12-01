"""Adw.Application: ações globais, CSS, abertura de arquivos e reinício após atualizar."""

import os
import sys

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gdk, Gio, Gtk  # noqa: E402

from core import APP_ID, APP_NAME, APP_VERSION  # noqa: E402
from core import i18n  # noqa: E402
from core.debuglog import log  # noqa: E402

CSS = """
/* ---------------------------------------------------------------- superfície
   Cabeçalho, prévia e painel lateral ficam sobre uma única superfície; as
   páginas e o painel de opções "flutuam" sobre ela como cartões. Só cores do
   tema (@window_bg_color etc.), então o modo escuro funciona sozinho. */
.workspace { background-color: mix(@window_bg_color, @window_fg_color, 0.055); }
.workspace:backdrop { background-color: mix(@window_bg_color, @window_fg_color, 0.04); }
.preview-area { background: none; }

/* --------------------------------------------------------- cabeçalho */
.workspace headerbar button.pill-button,
.workspace headerbar splitbutton.pill-button { border-radius: 999px; }
.workspace headerbar button.pill-button { padding-left: 16px; padding-right: 16px; }
.workspace headerbar splitbutton.pill-button > button:dir(ltr),
.workspace headerbar splitbutton.pill-button > menubutton > button:dir(rtl) {
  border-radius: 999px 0 0 999px; padding-left: 14px;
}
.workspace headerbar splitbutton.pill-button > button:dir(rtl),
.workspace headerbar splitbutton.pill-button > menubutton > button:dir(ltr) {
  border-radius: 0 999px 999px 0; padding-right: 8px;
}
.workspace headerbar button.circular-flat,
.workspace headerbar menubutton.circular-flat > button { border-radius: 999px; }

/* ----------------------------------------------------- painel flutuante
   O Adw.OverlaySplitView continua cuidando da largura, da animação e do modo
   sobreposto; aqui só se tira o fundo/borda do painel padrão e se desenha o
   cartão arredondado. */
.floating-split > widget.sidebar-pane,            /* libadwaita >= 1.6 */
.floating-split > widget.background.end,           /* libadwaita 1.4/1.5 */
.floating-split > widget.background.start {
  background: none; box-shadow: none;
}
.floating-split > shadow { background: none; }
.floating-split > dimming { background-color: alpha(black, 0.18); }

.floating-panel {
  margin: 6px 12px 12px 0;
  border-radius: 18px;
  background-color: @window_bg_color;
  color: @window_fg_color;
  box-shadow: 0 0 0 1px alpha(@window_fg_color, 0.07),
              0 2px 6px alpha(black, 0.06),
              0 12px 32px alpha(black, 0.10);
}
.floating-split.collapsed .floating-panel { margin: 8px; }
/* Sobreposto: a margem em volta do cartão escurece junto com a prévia. */
.floating-split.collapsed > widget.sidebar-pane,
.floating-split.collapsed > widget.background.end,
.floating-split.collapsed > widget.background.start { background-color: alpha(black, 0.18); }
.floating-panel .panel-header { padding: 16px 18px 8px 18px; }
.floating-panel .panel-header .title { font-weight: 800; font-size: 1.08em; }
.floating-panel scrolledwindow > undershoot.top {
  background: linear-gradient(to bottom, alpha(@window_fg_color, 0.07), transparent 6px);
}
.floating-panel list.boxed-list { border-radius: 14px; }
.floating-panel list.boxed-list > row:first-child { border-top-left-radius: 14px; border-top-right-radius: 14px; }
.floating-panel list.boxed-list > row:last-child { border-bottom-left-radius: 14px; border-bottom-right-radius: 14px; }
.floating-panel entry { border-radius: 9px; }
.floating-panel colorbutton > button, .floating-panel button.color { border-radius: 9px; }

/* -------------------------------------------------------------- prévia */
.pdf-page {
  background-color: white;
  border-radius: 6px;
  box-shadow: 0 0 0 1px alpha(black, 0.05),
              0 1px 3px alpha(black, 0.10),
              0 8px 24px alpha(black, 0.08);
}
.zoom-bar {
  border-radius: 999px;
  padding: 4px;
  box-shadow: 0 4px 16px alpha(black, 0.22);
}
.zoom-bar button { border-radius: 999px; min-height: 30px; }
.zoom-bar .zoom-level { min-width: 64px; font-feature-settings: "tnum"; font-weight: 600; }

/* ------------------------------------------------------- tela inicial */
.drop-zone {
  margin: 18px;
  border-radius: 28px;
  border: 2px dashed alpha(@window_fg_color, 0.14);
  background-color: alpha(@window_bg_color, 0.55);
  transition: border-color 150ms ease-out, background-color 150ms ease-out;
}
.drop-zone.drop-active {
  border-color: alpha(@accent_color, 0.75);
  background-color: alpha(@accent_bg_color, 0.08);
}
.drop-zone statuspage { background: none; }
"""


def log_versions(settings):
    log.debug("%s %s — Python %s, GTK %d.%d.%d, libadwaita %d.%d.%d", APP_NAME, APP_VERSION,
              sys.version.split()[0], Gtk.get_major_version(), Gtk.get_minor_version(),
              Gtk.get_micro_version(), Adw.get_major_version(), Adw.get_minor_version(),
              Adw.get_micro_version())
    log.debug("sessão: XDG_SESSION_TYPE=%s XDG_CURRENT_DESKTOP=%s idioma=%s config=%s",
              os.environ.get("XDG_SESSION_TYPE"), os.environ.get("XDG_CURRENT_DESKTOP"),
              i18n.current_language(), settings.path)


class MDtoPDFApp(Adw.Application):
    def __init__(self, settings):
        super().__init__(application_id=APP_ID, flags=Gio.ApplicationFlags.HANDLES_OPEN)
        self.settings = settings
        self.window = None

    def do_startup(self):
        Adw.Application.do_startup(self)
        Gtk.Window.set_default_icon_name(APP_ID)

        provider = Gtk.CssProvider()
        try:
            provider.load_from_string(CSS)  # GTK >= 4.12
        except AttributeError:
            provider.load_from_data(CSS, -1)
        Gtk.StyleContext.add_provider_for_display(
            Gdk.Display.get_default(), provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION
        )

        for name, callback, accels in (
            ("quit", lambda *_: self.quit(), ["<primary>q"]),
            ("preferences", self._on_preferences, ["<primary>comma"]),
            ("about", self._on_about, []),
            ("check-updates", self._on_check_updates, []),
        ):
            action = Gio.SimpleAction.new(name, None)
            action.connect("activate", callback)
            self.add_action(action)
            if accels:
                self.set_accels_for_action(f"app.{name}", accels)

        for action, accels in (
            ("win.open", ["<primary>o"]),
            ("win.export", ["<primary>e"]),
            ("win.paste", ["<primary>v"]),
            ("win.close-document", ["<primary>w"]),
            ("win.reload", ["<primary>r", "F5"]),
            ("win.toggle-sidebar", ["F9"]),
            ("win.zoom-in", ["<primary>plus", "<primary>equal", "<primary>KP_Add"]),
            ("win.zoom-out", ["<primary>minus", "<primary>KP_Subtract"]),
            ("win.zoom-fit", ["<primary>0", "<primary>KP_0"]),
        ):
            self.set_accels_for_action(action, accels)

    def _ensure_window(self):
        from ui.window import MainWindow

        if self.window is None:
            self.window = MainWindow(self, self.settings)
            if self.settings.get("check_updates"):
                self.window.updates.schedule_auto_check()
        return self.window

    def do_activate(self):
        self._ensure_window().present()

    def do_open(self, files, _n_files, _hint):
        win = self._ensure_window()
        win.present()
        paths = [f.get_path() for f in files if f.get_path()]
        if paths:
            win.open_file(paths[0])

    def do_shutdown(self):
        # Depois de "Reiniciar agora" no atualizador, abre a versão nova.
        if self.window is not None:
            current = self.window.path
            self.window.updates.relaunch_if_requested([str(current)] if current else [])
        Adw.Application.do_shutdown(self)

    def _on_check_updates(self, *_args):
        if self.window:
            self.window.updates.check(manual=True)

    def _on_preferences(self, *_args):
        from ui.dialogs import show_preferences

        if self.window:
            show_preferences(self.window)

    def _on_about(self, *_args):
        from ui.dialogs import show_about

        if self.window:
            show_about(self.window)
