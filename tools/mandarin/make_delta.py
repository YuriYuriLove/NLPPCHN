import struct
from voice import apply_delta

def delta(old, new):
    # Match across displaced table entries and text of variable byte lengths.
    lookup = {old[i:i+16]:i for i in range(0,len(old)-15,16)}
    data = bytearray()
    start = pos = 0
    def literal(end):
        if end>start:
            data.extend(struct.pack('<iI',-1,end-start))
            data.extend(new[start:end])
    while pos<=len(new)-16:
        p = lookup.get(new[pos:pos+16])
        if p is None:
            pos+=1
            continue
        while pos>start and p and old[p-1]==new[pos-1]:
            p-=1
            pos-=1
        literal(pos)
        n=16
        while pos+n+64<=len(new) and old[p+n:p+n+64]==new[pos+n:pos+n+64]:
            n+=64
        while pos+n<len(new) and p+n<len(old) and old[p+n]==new[pos+n]:
            n+=1
        data+=struct.pack('<iI',p,n)
        pos+=n
        start=pos
    literal(len(new))
    assert apply_delta(old,data)==new
    return data
