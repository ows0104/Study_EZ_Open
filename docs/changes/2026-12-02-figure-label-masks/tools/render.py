import sys, pathlib
import pymupdf
import specs
ROOT = pathlib.Path('C:/Users/ows01/Documents/Python Scripts/Study_EZ_Open/runs/_root-generation')
OUT = pathlib.Path('C:/sez/figq/plain'); ZOOM = 3
OUT.mkdir(exist_ok=True)
def render(name):
    f = specs.FIGS[name]
    doc = pymupdf.open(str(ROOT / specs.G[f['run']] / 'front/material/S1.pdf'))
    page = doc[f['page'] - 1].get_pixmap(matrix=pymupdf.Matrix(ZOOM, ZOOM), alpha=False)
    w, h = page.width, page.height
    l, t, r, b = f['crop']; x0, y0 = int(l * w), int(t * h)
    box = pymupdf.IRect(x0, y0, min(w, int(r * w)), min(h, int(b * h)))
    cut = pymupdf.Pixmap(page.colorspace, box, False); cut.copy(page, box); cut.set_origin(0, 0)
    cut.save(str(OUT / f'{name}.png')); print(name, cut.width, cut.height)
for n in sys.argv[1:] or list(specs.FIGS): render(n)
