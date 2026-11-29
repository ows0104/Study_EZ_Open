"""Look of the Study EZ desktop: white surface, quiet lines, one accent. No behaviour lives here."""
from __future__ import annotations

import tkinter as tk
from tkinter import font as tkfont
from tkinter import ttk

BG, RAIL, SOFT, LINE = '#ffffff', '#f6f7f9', '#f1f3f6', '#e6e8ec'
TEXT, SUB, MUTED, FAINT = '#111827', '#4b5563', '#8a94a6', '#b6bdc9'
ACCENT, ACCENT_DARK, ACCENT_SOFT = '#2563eb', '#1d4fd7', '#eaf1ff'
GREEN, GREEN_SOFT = '#15803d', '#e7f6ec'
AMBER, AMBER_SOFT = '#b45309', '#fdf1dc'
RED, RED_SOFT = '#c62828', '#fdeaea'
TONES = {'neutral': (SUB, SOFT), 'accent': (ACCENT, ACCENT_SOFT), 'green': (GREEN, GREEN_SOFT),
         'amber': (AMBER, AMBER_SOFT), 'red': (RED, RED_SOFT)}

FONT = '맑은 고딕'
SCALE = 1.0


def px(value: float) -> int:
    """Pixel sizes follow the display scale; point-sized fonts already do."""
    return round(value * SCALE)


def setup(root: tk.Misc) -> None:
    """Pick the font and scale once per process, then style the shared ttk widgets."""
    global FONT, SCALE
    try:
        SCALE = max(1.0, root.winfo_fpixels('1i') / 96)
        families = set(tkfont.families(root))
        FONT = next((name for name in ('Pretendard', 'Pretendard Variable', '맑은 고딕') if name in families), FONT)
    except tk.TclError:
        pass
    style = ttk.Style(root)
    style.theme_use('clam')
    style.configure('App.Treeview', background=BG, fieldbackground=BG, foreground=TEXT, font=(FONT, 10),
                    rowheight=px(34), borderwidth=0, relief='flat')
    style.layout('App.Treeview', [('Treeview.treearea', {'sticky': 'nswe'})])
    style.configure('App.Treeview.Heading', background=BG, foreground=MUTED, font=(FONT, 9), relief='flat',
                    borderwidth=0, padding=(px(8), px(8)))
    style.map('App.Treeview.Heading', background=[('active', BG)])
    style.map('App.Treeview', background=[('selected', ACCENT_SOFT)], foreground=[('selected', TEXT)])
    thumb = '#d5d9e0'
    style.layout('App.Vertical.TScrollbar', [('Vertical.Scrollbar.trough', {'sticky': 'ns', 'children': [
        ('Vertical.Scrollbar.thumb', {'expand': '1', 'sticky': 'nswe'})]})])
    style.configure('App.Vertical.TScrollbar', troughcolor=BG, background=thumb, bordercolor=BG,
                    lightcolor=thumb, darkcolor=thumb, gripcount=0, width=px(10), borderwidth=0)
    style.map('App.Vertical.TScrollbar', background=[('active', FAINT)])


def work_area(root: tk.Misc) -> tuple[int, int, int, int]:
    """Left, top, width, height of the screen without the taskbar."""
    try:
        import ctypes
        from ctypes import wintypes
        area = wintypes.RECT()
        if ctypes.windll.user32.SystemParametersInfoW(48, 0, ctypes.byref(area), 0):  # SPI_GETWORKAREA
            return area.left, area.top, area.right - area.left, area.bottom - area.top
    except (AttributeError, OSError, ImportError):
        pass
    return 0, 0, root.winfo_screenwidth(), root.winfo_screenheight()


def place(wanted: tuple[int, int], area: tuple[int, int, int, int], frame: tuple[int, int]) -> tuple[int, int, int, int]:
    """Client size and position that keep the whole window, title bar included, inside the area."""
    left, top, wide, tall = area
    width = max(min(wanted[0], wide - frame[0]), 1)
    height = max(min(wanted[1], tall - frame[1]), 1)
    return width, height, left + (wide - frame[0] - width) // 2, top + (tall - frame[1] - height) // 2


def fit(root: tk.Misc, width: int, height: int) -> tuple[int, int, int, int]:
    # Title bar and borders are not part of a Tk geometry; leave room for them.
    return place((px(width), px(height)), work_area(root), (px(16), px(40)))


def label(parent, text='', size=10, color=TEXT, bold=False, **options) -> tk.Label:
    return tk.Label(parent, text=text, bg=parent.cget('bg'), fg=color,
                    font=(FONT, size, 'bold') if bold else (FONT, size), anchor='w', justify='left', **options)


class Button(tk.Button):
    """Flat button in one of four roles. A disabled one keeps its place and goes quiet."""

    def __init__(self, parent, text, command, kind='tonal', **options):
        self.role(kind, parent)
        back, fore, hover = self.colors
        options.setdefault('padx', px(14))
        options.setdefault('pady', px(5))
        super().__init__(parent, text=text, command=command, bg=back, fg=fore, activebackground=hover,
                         activeforeground=fore, disabledforeground=FAINT, relief='flat', borderwidth=0,
                         font=(FONT, 10), cursor='hand2', **options)
        self.bind('<Enter>', lambda _: self.paint(True))
        self.bind('<Leave>', lambda _: self.paint(False))

    def role(self, kind, parent=None):
        base = (parent or self.master).cget('bg')
        self.kind = kind
        self.colors = {'primary': (ACCENT, '#ffffff', ACCENT_DARK), 'tonal': (SOFT, TEXT, '#e3e7ed'),
                       'ghost': (base, SUB, SOFT), 'danger': (base, RED, RED_SOFT)}[kind]
        self.quiet = (SOFT if kind == 'primary' else self.colors[0], FAINT)
        if parent is None:
            self.configure(fg=self.colors[1], activebackground=self.colors[2], activeforeground=self.colors[1])
            self.paint()

    def paint(self, hover=False):
        if str(self.cget('state')) == 'disabled':
            self.configure(bg=self.quiet[0], cursor='arrow')
        else:
            self.configure(bg=self.colors[2] if hover else self.colors[0], cursor='hand2')

    def able(self, enabled: bool):
        state = 'normal' if enabled else 'disabled'
        if str(self.cget('state')) != state:
            self.configure(state=state)
            self.paint()


def card(parent, **options) -> tk.Frame:
    return tk.Frame(parent, bg=BG, highlightthickness=1, highlightbackground=LINE, highlightcolor=LINE, **options)


def pill(parent, text='', tone='neutral') -> tk.Label:
    fore, back = TONES[tone]
    return tk.Label(parent, text=text, bg=back, fg=fore, font=(FONT, 9), padx=px(8), pady=px(1))


def tone(widget: tk.Label, text: str, name: str):
    fore, back = TONES[name]
    widget.configure(text=text, fg=fore, bg=back)


class Bar(tk.Canvas):
    """Thin rounded progress line. No value, no bar."""

    def __init__(self, parent):
        super().__init__(parent, height=px(6), bg=parent.cget('bg'), highlightthickness=0, borderwidth=0)
        self.value, self.color = None, ACCENT
        self.bind('<Configure>', lambda _: self.draw())

    def set(self, value, color=ACCENT):
        if (value, color) != (self.value, self.color):
            self.value, self.color = value, color
            self.draw()

    def draw(self):
        self.delete('all')
        if self.value is None:
            return
        width, thick = max(self.winfo_width(), 2 * px(6)), px(6)
        middle, edge = thick / 2, thick / 2
        self.create_line(edge, middle, width - edge, middle, fill=LINE, width=thick, capstyle='round')
        end = edge + (width - 2 * edge) * max(0.0, min(1.0, self.value))
        self.create_line(edge, middle, max(end, edge + 1), middle, fill=self.color, width=thick, capstyle='round')


class Scrolled(tk.Frame):
    """A page taller than the window scrolls; a shorter one shows no bar."""

    def __init__(self, parent):
        super().__init__(parent, bg=BG)
        self.canvas = tk.Canvas(self, bg=BG, highlightthickness=0, borderwidth=0)
        self.bar = ttk.Scrollbar(self, orient='vertical', command=self.canvas.yview, style='App.Vertical.TScrollbar')
        self.canvas.configure(yscrollcommand=self.bar.set)
        self.canvas.pack(side='left', fill='both', expand=True)
        self.body = tk.Frame(self.canvas, bg=BG)
        self.item = self.canvas.create_window((0, 0), window=self.body, anchor='nw')
        self.shown = False
        self.body.bind('<Configure>', self.fit)
        self.canvas.bind('<Configure>', self.widen)

    def fit(self, _event=None):
        # Measure what the content asks for: bbox('all') lags one step behind a shrinking page.
        height = max(self.body.winfo_reqheight(), 1)
        self.canvas.configure(scrollregion=(0, 0, max(self.canvas.winfo_width(), 1), height))
        visible = self.canvas.winfo_height()
        if visible <= 1:
            visible = self.canvas.winfo_reqheight()
        needed = height > visible
        if needed and not self.shown:
            self.bar.pack(side='right', fill='y')
            self.shown = True
        elif not needed and self.shown:
            self.bar.pack_forget()
            self.shown = False
            self.canvas.yview_moveto(0)

    def widen(self, event):
        self.canvas.itemconfigure(self.item, width=event.width)
        self.fit()

    def wheel(self, delta: int):
        if self.shown:
            self.canvas.yview_scroll(-1 if delta > 0 else 1, 'units')


def table(parent, columns, *, height=8, tree=False) -> tuple[tk.Frame, ttk.Treeview]:
    """Borderless list. `columns` = (name, caption, width, stretch)."""
    holder = tk.Frame(parent, bg=BG)
    view = ttk.Treeview(holder, columns=[c[0] for c in columns], show='tree headings' if tree else 'headings',
                        height=height, selectmode='browse', style='App.Treeview')
    for name, caption, width, stretch in columns:
        view.heading(name, text=caption, anchor='w')
        view.column(name, width=px(width), minwidth=px(40), stretch=stretch, anchor='w')
    scroll = ttk.Scrollbar(holder, command=view.yview, style='App.Vertical.TScrollbar')
    view.configure(yscrollcommand=scroll.set)
    scroll.pack(side='right', fill='y')
    view.pack(side='left', fill='both', expand=True)
    for name, color in (('red', RED), ('amber', AMBER), ('green', GREEN), ('muted', MUTED), ('accent', ACCENT)):
        view.tag_configure(name, foreground=color)
    view.tag_configure('group', font=(FONT, 10, 'bold'))
    return holder, view


def text_box(parent, height=8) -> tk.Text:
    return tk.Text(parent, bg=RAIL, fg=SUB, relief='flat', borderwidth=0, font=(FONT, 9), wrap='word',
                   height=height, state='disabled', padx=px(12), pady=px(10), cursor='arrow',
                   highlightthickness=0, spacing1=px(2))


def set_text(widget: tk.Text, content: str):
    if widget.get('1.0', 'end-1c') != content:
        position = widget.yview()[0]
        widget.configure(state='normal')
        widget.delete('1.0', 'end')
        widget.insert('1.0', content)
        widget.yview_moveto(position)
        widget.configure(state='disabled')


def icon(root: tk.Misc) -> tk.PhotoImage:
    """Window icon drawn here: no image file to ship or lose."""
    size = 32
    image = tk.PhotoImage(master=root, width=size, height=size)
    rows = []
    for y in range(size):
        row = []
        for x in range(size):
            corner = min(x, size - 1 - x) + min(y, size - 1 - y) < 5 and \
                (min(x, size - 1 - x) - 5) ** 2 + (min(y, size - 1 - y) - 5) ** 2 > 30
            play = 12 <= x <= 22 and abs(y - 15.5) <= (22 - x) * 0.75 + 0.5
            row.append(BG if corner else '#ffffff' if play else ACCENT)
        rows.append('{' + ' '.join(row) + '}')
    image.put(' '.join(rows))
    return image
