from __future__ import annotations

import sys
import tkinter as tk
import tkinter.font as tkfont

from .. import dpi
from ..manga import INK, PAPER
from ..manga.kit import GREY, KITS, RULE
from ..paths import FONTS_DIR
from ..screen import work_area
from . import ink

TITLE_BAR = 40  # px kept for the title bar and border of a window
BUNDLED_FONT = "Pretendard"  # shipped in assets/fonts, like the headline font (both OFL 1.1)


def _register_bundled_font() -> bool:
    """Make the bundled TTFs usable by name for this process only (nothing is installed).

    Windows: AddFontResourceEx with FR_PRIVATE, before any Tk font is created. Elsewhere Tk
    finds the font only if it is installed; fontconfig substitutes a similar one otherwise.
    """

    files = sorted(FONTS_DIR.glob("*.ttf"))
    if not files:
        return False
    if sys.platform != "win32":
        return True
    try:
        import ctypes

        add = ctypes.windll.gdi32.AddFontResourceExW
        return sum(add(str(path), 0x10, 0) for path in files) > 0  # 0x10 = FR_PRIVATE
    except (AttributeError, OSError):
        return False


FONT = BUNDLED_FONT if _register_bundled_font() else ("Malgun Gothic" if sys.platform == "win32" else "TkDefaultFont")


HEAD = "Black Han Sans" if FONT == BUNDLED_FONT else FONT  # window titles, dates, prices; one weight only


def apply_default_fonts(root: tk.Misc) -> None:
    """Point Tk's named fonts at FONT so menus, dialogs and ttk widgets match the canvas text."""

    dpi.pin_scaling(root)  # sharp display: before any font size is turned into pixels

    for name in ("TkDefaultFont", "TkTextFont", "TkMenuFont", "TkHeadingFont", "TkCaptionFont", "TkSmallCaptionFont", "TkTooltipFont"):
        try:
            tkfont.nametofont(name, root=root).configure(family=FONT)
        except tk.TclError:
            pass


# Ink on paper and one colour per assistant (manga/kit.py). Coloured surfaces carry ink text.
BG = CARD = PAPER
CARD_LINE = TEXT = ACCENT = INK
ACCENT_DARK = "#3a353c"
SUBTLE = GREY
LINE = RULE
TODAY = "#1e7a56"  # "it works" in the set-up windows
DANGER = "#b3261e"  # error messages; overdue items use an inked panel instead
SOFT = "#e6e5e7"
SOFT_HOVER = "#d6d4d8"
_spot = KITS["nuri"].spot


def spot() -> str:
    """Colour of the assistant on duty."""

    return _spot


def set_spot(color: str) -> None:
    global _spot
    _spot = color


def draw_pill(
    canvas: tk.Canvas, x1: int, y1: int, x2: int, y2: int,
    fill: str, outline: str = "", width: int = 1, *, tags: str | tuple[str, ...],
) -> None:
    """Fully rounded rectangle; fill parts and outline parts are separate items."""

    r = (y2 - y1) // 2
    for x, start in ((x1, 90), (x2 - 2 * r, 270)):
        canvas.create_arc(x, y1, x + 2 * r, y2, start=start, extent=180, style="pieslice", fill=fill, outline="", tags=tags)
    canvas.create_rectangle(x1 + r, y1, x2 - r, y2, fill=fill, outline="", tags=tags)
    if not outline:
        return
    for x, start in ((x1, 90), (x2 - 2 * r, 270)):
        canvas.create_arc(x, y1, x + 2 * r, y2, start=start, extent=180, style="arc", outline=outline, width=width, tags=tags)
    for y in (y1, y2):
        canvas.create_line(x1 + r, y, x2 - r, y, fill=outline, width=width, tags=tags)


def fit(text: str, font: tuple, max_width: int) -> str:
    """Cut text to one line with an ellipsis so it never runs into the line below."""

    measure = tkfont.Font(font=font).measure
    if measure(text) <= max_width:
        return text
    while text and measure(text + "…") > max_width:
        text = text[:-1]
    return text.rstrip() + "…"


def fit_height(window: tk.Misc, height: int) -> int:
    """``height``, or less on a low screen, so that the bottom buttons stay above the taskbar."""

    area = work_area(window.winfo_screenwidth(), window.winfo_screenheight())
    return min(height, area.bottom - area.top - TITLE_BAR)


def entry(parent: tk.Misc, width: int = 20, show: str = "") -> tk.Entry:
    """Paper input with an ink border that thickens on focus."""

    return tk.Entry(
        parent, width=width, show=show, relief="flat", bd=4, font=(FONT, 10), bg=CARD, fg=TEXT,
        insertbackground=ACCENT_DARK, highlightthickness=2, highlightbackground=GREY, highlightcolor=INK,
    )


def checkbox(parent: tk.Misc, text: str, variable: tk.BooleanVar, bold: bool = False, **options: object) -> tk.Checkbutton:
    return tk.Checkbutton(
        parent, text=text, variable=variable, font=(FONT, 10, "bold") if bold else (FONT, 10), bg=BG, fg=TEXT,
        activebackground=BG, selectcolor=CARD, highlightthickness=0, bd=0, anchor="w", **options,
    )


class SlantButton(tk.Canvas):
    """Leaning box with an ink outline: the assistant's colour for the main action, paper otherwise."""

    HEIGHT = 32

    def __init__(self, parent: tk.Misc, text: str, command, primary: bool = True) -> None:
        font = (FONT, 10, "bold")
        width = tkfont.Font(root=parent, font=font).measure(text) + 38
        super().__init__(parent, width=width, height=self.HEIGHT, bg=parent.cget("bg"), highlightthickness=0, bd=0,
                         cursor="hand2", takefocus=1)
        self._size, self._primary, self._images = (width, self.HEIGHT), primary, {}
        self._shape = None
        self._label = self.create_text(width // 2, self.HEIGHT // 2, text=text, font=font, fill=INK)
        self._paint("normal")
        self.bind("<Button-1>", lambda _event: command())
        for key in ("<Return>", "<space>"):
            self.bind(key, lambda _event: command())
        for event, look in (("<Enter>", "hover"), ("<FocusIn>", "hover"), ("<Leave>", "normal"), ("<FocusOut>", "normal")):
            self.bind(event, lambda _event, look=look: self._paint(look))

    def _paint(self, look: str) -> None:
        fill = INK if look == "hover" else spot() if self._primary else PAPER
        if self._shape is not None:
            self.delete(self._shape)
        if ink.available():
            if look not in self._images:
                self._images[look] = ink.slanted_box(self, *self._size, fill)
            self._shape = self.create_image(0, 0, image=self._images[look], anchor="nw")
        else:
            points = ink.flat(ink.box_points(1, 1, self._size[0] - 2, self._size[1] - 2))
            self._shape = self.create_polygon(*points, fill=fill, outline=INK, width=2)
        self.itemconfigure(self._label, fill=PAPER if look == "hover" else INK)
        self.tag_lower(self._shape)


def button(parent: tk.Misc, text: str, command, primary: bool = True) -> SlantButton:
    return SlantButton(parent, text, command, primary)
