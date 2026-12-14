"""Modern, DPI-aware ttk theming with several switchable colour themes.

Standard library only (``tkinter`` / ``ttk``). A :class:`ThemeManager` restyles a
whole Tk application to a named palette and can switch at runtime; it also scales
fonts and row heights to the monitor's DPI so the UI looks right on high-DPI
displays. Plain ``tk`` widgets (``Text``, ``Canvas``, ``Listbox``, ``Toplevel``)
are recoloured too, not just ``ttk`` ones.
"""

from __future__ import annotations

import tkinter as tk
from collections.abc import Callable
from tkinter import font as tkfont
from tkinter import ttk

# --- palettes --------------------------------------------------------------
# Each theme is a flat dict of colour roles. Keep the keys in sync across all
# themes so switching never leaves a widget unstyled.
THEMES: dict[str, dict[str, str]] = {
    "Light": {
        "bg": "#f4f5f7", "surface": "#e9ebef", "fg": "#1f2430", "muted": "#5c6472",
        "border": "#cdd2db", "field": "#ffffff", "field_fg": "#1f2430",
        "accent": "#2f6feb", "accent_fg": "#ffffff", "accent_hover": "#2559c9",
        "hover": "#dde1e8", "active": "#cfd4dd",
        "selection": "#2f6feb", "selection_fg": "#ffffff",
    },
    "Dark": {
        "bg": "#1e2128", "surface": "#272b34", "fg": "#e6e9ef", "muted": "#9aa3b2",
        "border": "#3a3f4b", "field": "#2b303a", "field_fg": "#e6e9ef",
        "accent": "#4c8dff", "accent_fg": "#0b1020", "accent_hover": "#6aa0ff",
        "hover": "#323843", "active": "#3b424f",
        "selection": "#4c8dff", "selection_fg": "#0b1020",
    },
    "Nord": {
        "bg": "#2e3440", "surface": "#3b4252", "fg": "#eceff4", "muted": "#9aa4b8",
        "border": "#434c5e", "field": "#3b4252", "field_fg": "#eceff4",
        "accent": "#88c0d0", "accent_fg": "#2e3440", "accent_hover": "#8fbcbb",
        "hover": "#434c5e", "active": "#4c566a",
        "selection": "#5e81ac", "selection_fg": "#eceff4",
    },
    "Solarized": {
        "bg": "#fdf6e3", "surface": "#eee8d5", "fg": "#073642", "muted": "#657b83",
        "border": "#d9d2bf", "field": "#ffffff", "field_fg": "#073642",
        "accent": "#268bd2", "accent_fg": "#ffffff", "accent_hover": "#1f6fa8",
        "hover": "#e4ddc8", "active": "#d9d2bf",
        "selection": "#268bd2", "selection_fg": "#ffffff",
    },
    "High Contrast": {
        "bg": "#000000", "surface": "#0f0f0f", "fg": "#ffffff", "muted": "#d0d0d0",
        "border": "#ffffff", "field": "#000000", "field_fg": "#ffffff",
        "accent": "#ffd400", "accent_fg": "#000000", "accent_hover": "#ffe033",
        "hover": "#1f1f1f", "active": "#2a2a2a",
        "selection": "#ffd400", "selection_fg": "#000000",
    },
}

#: Theme names in display order; the first is the default.
THEME_NAMES: list[str] = list(THEMES)
DEFAULT_THEME = THEME_NAMES[0]


def enable_hidpi() -> None:
    """Make the process DPI-aware on Windows so Tk is crisp, not blurry.

    No-op on other platforms or if the call is unavailable. Must run before the
    Tk root is created to take full effect.
    """
    try:
        import ctypes

        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(2)  # per-monitor v2
        except Exception:
            ctypes.windll.user32.SetProcessDPIAware()
    except Exception:
        pass


class ThemeManager:
    """Applies and switches named themes on a Tk root, scaled to the DPI."""

    def __init__(
        self,
        root: tk.Misc,
        initial: str | None = None,
        base_point_size: int = 10,
        on_change: Callable[[str], None] | None = None,
    ) -> None:
        self.root = root
        self.on_change = on_change
        self.style = ttk.Style(root)
        try:
            self.style.theme_use("clam")  # the most restyleable built-in base
        except tk.TclError:  # pragma: no cover - platform dependent
            pass
        self._scale()
        self._init_fonts(base_point_size)
        self.current = initial if initial in THEMES else DEFAULT_THEME
        self.apply(self.current)

    # -- setup --------------------------------------------------------------
    def _scale(self) -> None:
        """Match Tk's scaling to the monitor DPI (points -> pixels)."""
        try:
            dpi = self.root.winfo_fpixels("1i")  # pixels per inch
            if dpi and dpi > 0:
                self.root.tk.call("tk", "scaling", dpi / 72.0)
                self._dpi = dpi
                return
        except tk.TclError:  # pragma: no cover
            pass
        self._dpi = 96.0

    def _init_fonts(self, size: int) -> None:
        """Create named fonts the whole app shares, so theme/size changes ripple."""
        self.fonts: dict[str, tkfont.Font] = {}
        base = ("Segoe UI", size)
        specs = {
            "AppFont": {"family": base[0], "size": size},
            "AppBold": {"family": base[0], "size": size, "weight": "bold"},
            "AppHeading": {"family": base[0], "size": size + 4, "weight": "bold"},
            "AppMono": {"family": "Consolas", "size": size},
        }
        for name, opts in specs.items():
            try:
                self.fonts[name] = tkfont.Font(name=name, exists=False, **opts)
            except tk.TclError:  # font already exists (second root): reuse it
                self.fonts[name] = tkfont.nametofont(name)
                self.fonts[name].configure(**opts)
        self._row_height = self.fonts["AppFont"].metrics("linespace") + 10

    # -- theming ------------------------------------------------------------
    def names(self) -> list[str]:
        """Return the available theme names, in display order."""
        return THEME_NAMES

    def palette(self) -> dict[str, str]:
        """Return the current theme's colour dict."""
        return THEMES[self.current]

    def apply(self, name: str) -> None:
        """Restyle the whole application to the theme ``name``."""
        if name not in THEMES:
            return
        self.current = name
        p = THEMES[name]
        s = self.style

        try:
            self.root.configure(bg=p["bg"])
        except tk.TclError:
            pass

        s.configure(".", background=p["bg"], foreground=p["fg"],
                    fieldbackground=p["field"], bordercolor=p["border"],
                    font="AppFont")
        s.configure("TFrame", background=p["bg"])
        s.configure("TLabel", background=p["bg"], foreground=p["fg"])
        s.configure("Muted.TLabel", background=p["bg"], foreground=p["muted"])
        s.configure("Heading.TLabel", background=p["bg"], foreground=p["fg"],
                    font="AppHeading")
        s.configure("Status.TLabel", background=p["surface"], foreground=p["muted"])
        s.configure("TLabelframe", background=p["bg"], bordercolor=p["border"],
                    relief="solid", borderwidth=1)
        s.configure("TLabelframe.Label", background=p["bg"], foreground=p["muted"],
                    font="AppBold")

        s.configure("TButton", background=p["surface"], foreground=p["fg"],
                    bordercolor=p["border"], focuscolor=p["accent"],
                    focusthickness=1, padding=(12, 7), relief="flat")
        s.map("TButton",
              background=[("pressed", p["active"]), ("active", p["hover"])],
              foreground=[("disabled", p["muted"])])
        s.configure("Accent.TButton", background=p["accent"],
                    foreground=p["accent_fg"])
        s.map("Accent.TButton",
              background=[("pressed", p["accent_hover"]), ("active", p["accent_hover"])],
              foreground=[("disabled", p["muted"])])

        for field_style in ("TEntry", "TCombobox", "TSpinbox"):
            s.configure(field_style, fieldbackground=p["field"],
                        foreground=p["field_fg"], bordercolor=p["border"],
                        insertcolor=p["fg"], arrowcolor=p["fg"], padding=4)
        s.map("TCombobox",
              fieldbackground=[("readonly", p["field"]), ("disabled", p["surface"])],
              foreground=[("readonly", p["field_fg"]), ("disabled", p["muted"])],
              arrowcolor=[("disabled", p["muted"])])

        s.configure("TCheckbutton", background=p["bg"], foreground=p["fg"],
                    focuscolor=p["accent"])
        s.map("TCheckbutton", background=[("active", p["bg"])],
              foreground=[("disabled", p["muted"])])
        s.configure("TRadiobutton", background=p["bg"], foreground=p["fg"])
        s.map("TRadiobutton", background=[("active", p["bg"])])

        s.configure("TNotebook", background=p["bg"], bordercolor=p["border"],
                    tabmargins=(2, 4, 2, 0))
        s.configure("TNotebook.Tab", background=p["surface"], foreground=p["muted"],
                    padding=(16, 8), font="AppFont")
        s.map("TNotebook.Tab",
              background=[("selected", p["bg"]), ("active", p["hover"])],
              foreground=[("selected", p["fg"])])

        s.configure("Treeview", background=p["field"], fieldbackground=p["field"],
                    foreground=p["field_fg"], bordercolor=p["border"],
                    rowheight=self._row_height, relief="flat")
        s.map("Treeview",
              background=[("selected", p["selection"])],
              foreground=[("selected", p["selection_fg"])])
        s.configure("Treeview.Heading", background=p["surface"], foreground=p["fg"],
                    font="AppBold", relief="flat", padding=(8, 6))
        s.map("Treeview.Heading", background=[("active", p["hover"])])

        s.configure("TScrollbar", background=p["surface"], troughcolor=p["bg"],
                    bordercolor=p["border"], arrowcolor=p["fg"])
        s.map("TScrollbar", background=[("active", p["hover"])])
        s.configure("TProgressbar", background=p["accent"], troughcolor=p["surface"],
                    bordercolor=p["border"])
        s.configure("TSeparator", background=p["border"])

        self._recolor_tk(self.root, p)
        if self.on_change:
            self.on_change(name)

    def _recolor_tk(self, widget: tk.Misc, p: dict[str, str]) -> None:
        """Recolour plain (non-ttk) tk widgets, which ignore ttk styles."""
        for child in widget.winfo_children():
            cls = child.winfo_class()
            try:
                if cls == "Text":
                    child.configure(background=p["field"], foreground=p["field_fg"],
                                    insertbackground=p["fg"], relief="flat",
                                    highlightthickness=1,
                                    highlightbackground=p["border"],
                                    highlightcolor=p["accent"])
                elif cls == "Canvas":
                    child.configure(background=p["bg"], highlightthickness=0)
                elif cls == "Listbox":
                    child.configure(background=p["field"], foreground=p["field_fg"],
                                    selectbackground=p["selection"],
                                    selectforeground=p["selection_fg"],
                                    relief="flat", highlightthickness=1,
                                    highlightbackground=p["border"])
                elif cls in ("Toplevel", "Tk"):
                    child.configure(background=p["bg"])
            except tk.TclError:
                pass
            self._recolor_tk(child, p)
