"""Inventory for a MAX2 song-cap patch (docs/mix-max2.md, "Going past 119 songs"): every
slti / sltiu / addiu / ori immediate in a set of values, grouped by the Ghidra function it sits in.

    python tools/patch/max2_idscan.py PROGRAM.bin PSEUDOCODE.c 0x77,0x78,0x79,0x7a,0x7b

PROGRAM.bin is IN/7G bytes 0x80800.. (t_size 0xd5800, loads at 0x80010000); PSEUDOCODE.c is the
Ghidra dump from tools/ghidra (pc0 0x80017aa8). Not every hit is a song id: 0x78 is also a
screen coordinate and a struct offset. Classify each before patching.
"""
import struct, sys, collections
B=0x80010000
d=open(sys.argv[1],'rb').read(); W=struct.unpack_from(f'<{len(d)//4}I',d)
fn=sys.argv[2]
funcs=sorted(int(l.split('FUN_')[1].split()[0],16) for l in open(fn,encoding='utf-8',errors='replace') if l.startswith('// ==== FUN_'))
import bisect
def owner(a):
    i=bisect.bisect_right(funcs,a)-1; return funcs[i] if i>=0 else 0
ops={0x0a:'slti',0x0b:'sltiu',0x09:'addiu',0x0d:'ori',0x04:'beq',0x05:'bne'}
vals=[int(x,16) for x in sys.argv[3].split(',')]
c=collections.Counter(); per=collections.defaultdict(list)
for i,w in enumerate(W):
    op=w>>26; imm=w&0xffff
    if op in (0x0a,0x0b,0x09,0x0d) and imm in vals:
        rs=(w>>21)&31
        if op==0x09 and rs==29: continue
        c[(ops[op],hex(imm))]+=1; per[owner(B+4*i)].append((hex(B+4*i),ops[op],hex(imm)))
for k,v in sorted(c.items()): print(k,v)
print(len(per),'functions')
for f,l in sorted(per.items()): print(hex(f),len(l),l[:4])
