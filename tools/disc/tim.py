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
