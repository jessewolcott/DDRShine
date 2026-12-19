"""PlayStation TIM image (4/8/16 bpp) to a PIL image."""
import struct
from PIL import Image
def tim_to_image(d):
    magic,flags=struct.unpack_from('<II',d,0); assert magic==0x10
    bpp=flags&3; o=8; pal=None
    if flags&8:
        blen,cx,cy,cw,ch=struct.unpack_from('<IHHHH',d,o)
        cl=struct.unpack_from(f'<{cw*ch}H',d,o+12); o+=blen
        pal=[((c&31)*255//31,((c>>5)&31)*255//31,((c>>10)&31)*255//31,0 if c==0 else 255) for c in cl]
    blen,x,y,w,h=struct.unpack_from('<IHHHH',d,o); px=d[o+12:o+blen]
    if bpp==0: W=w*4; idx=[(b>>s)&15 for b in px for s in (0,4)]
    elif bpp==1: W=w*2; idx=list(px)
    else:
        W=w; im=Image.new('RGBA',(W,h))
        im.putdata([((c&31)*8,((c>>5)&31)*8,((c>>10)&31)*8,255) for c in struct.unpack_from(f'<{w*h}H',px)]); return im,bpp
    im=Image.new('RGBA',(W,h)); im.putdata([pal[i] for i in idx[:W*h]]); return im,bpp


def _to15(r, g, b, a):
    if a < 128:
        return 0x0000  # transparent on the PlayStation
    c = (r >> 3) | ((g >> 3) << 5) | ((b >> 3) << 10)
    return c if c else 0x8000  # opaque black needs the STP bit so it is not transparent


def png_to_tim(img, template: bytes) -> bytes:
    """Encode an edited image as a TIM shaped like `template` (same size, bpp, VRAM position).

    Keeps the template palette if every pixel's color is already in it; otherwise builds a
    new palette (index 0 reserved for transparency when the image has transparent pixels).
    """
    magic, flags = struct.unpack_from('<II', template, 0)
    bpp = flags & 3
    o = 8
    clut_hdr = None
    old_pal = None
    if flags & 8:
        blen, cx, cy, cw, ch = struct.unpack_from('<IHHHH', template, o)
        clut_hdr = (cx, cy, cw, ch)
        old_pal = list(struct.unpack_from(f'<{cw * ch}H', template, o + 12))
        o += blen
    blen, x, y, w, h = struct.unpack_from('<IHHHH', template, o)
    W = {0: w * 4, 1: w * 2, 2: w}[bpp]
    img = img.convert('RGBA')
    if img.size != (W, h):
        raise ValueError(f'image must be {W}x{h} to replace this TIM, got {img.size[0]}x{img.size[1]}')
    px = [_to15(*p) for p in img.getdata()]

    if bpp == 2:
        body = struct.pack(f'<{len(px)}H', *px)
        return struct.pack('<II', 0x10, flags) + struct.pack('<IHHHH', 12 + len(body), x, y, w, h) + body

    ncolors = 16 if bpp == 0 else 256
    used = sorted(set(px))
    if old_pal is not None and set(used) <= set(old_pal[:ncolors]):
        pal = old_pal[:ncolors]
        index = {c: pal.index(c) for c in used}
    else:
        if len(used) > ncolors:
            from PIL import Image
            q = img.convert('RGB').quantize(colors=ncolors - (1 if 0 in used else 0), method=Image.Quantize.MEDIANCUT)
            qp = q.getpalette()
            alpha = [p[3] for p in img.getdata()]
            px = [0 if a < 128 else _to15(qp[i * 3], qp[i * 3 + 1], qp[i * 3 + 2], 255)
                  for i, a in zip(q.getdata(), alpha)]
            used = sorted(set(px))
        pal = ([0] if 0 in used else []) + [c for c in used if c != 0]
        pal += [0] * (ncolors - len(pal))
        index = {}
        for i, c in enumerate(pal):
            index.setdefault(c, i)
    idx = [index[c] for c in px]
    if bpp == 0:
        body = bytes(idx[i] | (idx[i + 1] << 4) for i in range(0, len(idx), 2))
    else:
        body = bytes(idx)
    cx, cy, cw, ch = clut_hdr
    clut = struct.pack(f'<{cw * ch}H', *(pal + old_pal[ncolors:])[:cw * ch]) if cw * ch > ncolors else struct.pack(f'<{ncolors}H', *pal)
    out = struct.pack('<II', 0x10, flags)
    out += struct.pack('<IHHHH', 12 + len(clut), cx, cy, cw, ch) + clut
    out += struct.pack('<IHHHH', 12 + len(body), x, y, w, h) + body
    return out
