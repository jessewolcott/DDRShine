"""Generate an obvious test theme from the stock export (own art only: text, inversions, hue shifts)."""
import json, os, shutil, sys, colorsys
from PIL import Image, ImageDraw, ImageFont
src, dst = sys.argv[1], sys.argv[2]
if os.path.exists(dst): shutil.rmtree(dst)
shutil.copytree(src, dst)
meta = json.load(open(os.path.join(dst, 'theme.json')))['textures']
P = lambda n: os.path.join(dst, meta[n]['file'])

def remap(name, fn):
    im = Image.open(P(name)).convert('RGBA')
    im.putdata([p if p[3] == 0 else fn(p) for p in im.getdata()]); im.save(P(name))
inv = lambda p: (255 - p[0] & 0xF8, 255 - p[1] & 0xF8, 255 - p[2] & 0xF8, p[3])
def hue(p, d=0.5):
    h, s, v = colorsys.rgb_to_hsv(*(c / 255 for c in p[:3]))
    r, g, b = colorsys.hsv_to_rgb((h + d) % 1, s, v)
    return (int(r * 255) & 0xF8, int(g * 255) & 0xF8, int(b * 255) & 0xF8, p[3])

# 1. title logo: a generated card
im = Image.new('RGBA', (640, 480), (16, 16, 48, 255)); d = ImageDraw.Draw(im)
for i in range(0, 480, 16): d.rectangle((0, i, 640, i + 7), fill=(24, 24, 80, 255))
try: f = ImageFont.truetype('arialbd.ttf', 96); g = ImageFont.truetype('arialbd.ttf', 40)
except OSError: f = g = ImageFont.load_default()
d.text((320, 200), 'DDR SHINE', font=f, fill=(255, 216, 0, 255), anchor='mm')
d.text((320, 300), 'RESKIN TEST', font=g, fill=(0, 248, 248, 255), anchor='mm')
im.save(P('lang/japa/title_25'))
os.system(f'python "{sys.argv[3]}" fit "{P("lang/japa/title_25")}" --like lang/japa/title_25')
# 2-5. recolours
remap('gpct/select/selob_25', inv)
remap('gpct/select/mslwi_16', hue)
remap('gpct/dance/gread_25', lambda p: hue(p, 0.33))
remap('gpct/result/rslob_25', inv)
# 6. font palettes: every row magenta-ish
sw = os.path.join(dst, 'tim/wfont/rexx16.palettes.png')
im = Image.open(sw).convert('RGBA')
im.putdata([p if p[3] == 0 else (248, int(p[1] * 0.2) & 0xF8, 248, p[3]) for p in im.getdata()]); im.save(sw)
print('test theme in', dst)
