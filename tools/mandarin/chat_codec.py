import struct, zlib, dataclasses, sys
from dataclasses import replace
from typing import List, Optional
import script_codec as db
pak=sys.modules[__name__]
@dataclasses.dataclass(frozen=True)
class PackageHeader:
    magic: bytes
    cnt: int
    ptr_off: int
    str_table_off: int
    dec_data_off: int
    dec_len: int
    cmp_len: int
    pad_len: int

    @classmethod
    def from_bytes(cls, data: bytes) -> "PackageHeader":
        magic, cnt, ptr_off, str_table_off, dec_data_off, dec_len, cmp_len, pad_len = struct.unpack(
            "=6sH6I", data[:0x20]
        )
        return cls(
            magic=magic,
            cnt=cnt,
            ptr_off=ptr_off,
            str_table_off=str_table_off,
            dec_data_off=dec_data_off,
            dec_len=dec_len,
            cmp_len=cmp_len,
            pad_len=pad_len,
        )

    def to_bytes(self) -> bytes:
        return struct.pack(
            "=6sH6I",
            self.magic,
            self.cnt,
            self.ptr_off,
            self.str_table_off,
            self.dec_data_off,
            self.dec_len,
            self.cmp_len,
            self.pad_len,
        )

@dataclasses.dataclass
class PackageEntry:
    index: int
    name: str
    typ: bytes
    dec_len: int
    dec_off: int
    flags: int
    is_cmp: int
    cmp_len: int
    cmp_off: int
    payload: bytes

    def entry_table_bytes(self) -> bytes:
        return struct.pack(
            "=4s4x6I",
            self.typ,
            self.dec_len,
            self.dec_off,
            self.flags,
            self.is_cmp,
            self.cmp_len,
            self.cmp_off,
        )

@dataclasses.dataclass
class PackageContainer:
    header: PackageHeader
    entries: List[PackageEntry]
    str_table_raw: bytes
    slots: List[int]
    gap_prefix_raw: bytes = b""

    def get_entry(self, index: int) -> PackageEntry:
        return self.entries[index]

    def get_entry_by_name(self, name: str, typ: Optional[bytes] = None) -> Optional[PackageEntry]:
        for e in self.entries:
            if e.name == name:
                if typ is None or e.typ.strip() == typ.strip():
                    return e
        return None

    def serialize(self) -> bytes:
        """Serialize container back into bit-exact binary representation."""
        buf = bytearray(self.header.cmp_len)

        # 1. Header
        buf[:0x20] = self.header.to_bytes()

        # 2. Entry table
        for i, entry in enumerate(self.entries):
            off = 0x20 + i * 0x20
            buf[off : off + 0x20] = entry.entry_table_bytes()

        # 3. String table
        st_off = self.header.str_table_off
        buf[st_off : st_off + len(self.str_table_raw)] = self.str_table_raw

        # 4. Slot table
        p_off = self.header.ptr_off
        buf[p_off : p_off + self.header.cnt * 4] = struct.pack(
            f"={self.header.cnt}I", *self.slots
        )

        # 5. Gap bytes if present
        if self.gap_prefix_raw:
            gap_start = p_off + self.header.cnt * 4
            buf[gap_start : gap_start + len(self.gap_prefix_raw)] = self.gap_prefix_raw

        # 6. Entry payloads
        for entry in self.entries:
            target_off = entry.cmp_off if entry.is_cmp else entry.dec_off
            buf[target_off : target_off + len(entry.payload)] = entry.payload

        return bytes(buf)

def parse_package(data: bytes) -> PackageContainer:
    """Parse binary package into PackageContainer."""
    if len(data) < 0x20:
        raise ValueError(f"Data too short for package header: {len(data)} bytes")

    hdr = PackageHeader.from_bytes(data)
    str_data = data[hdr.str_table_off : hdr.ptr_off]
    slots = list(struct.unpack(f"={hdr.cnt}I", data[hdr.ptr_off : hdr.ptr_off + hdr.cnt * 4]))

    entries: List[PackageEntry] = []
    for i in range(hdr.cnt):
        e_bytes = data[0x20 + i * 0x20 : 0x40 + i * 0x20]
        typ, d_len, d_off, flags, is_cmp, c_len, c_off = struct.unpack("=4s4x6I", e_bytes)

        slot = slots[i]
        name_end = str_data.find(b"\x00", slot)
        name = str_data[slot:name_end].decode("latin1", errors="replace")

        payload_off = c_off if is_cmp else d_off
        payload_len = c_len if is_cmp else d_len
        payload = data[payload_off : payload_off + payload_len]

        entries.append(
            PackageEntry(
                index=i,
                name=name,
                typ=typ,
                dec_len=d_len,
                dec_off=d_off,
                flags=flags,
                is_cmp=is_cmp,
                cmp_len=c_len,
                cmp_off=c_off,
                payload=payload,
            )
        )

    # Check for gap between slots and first data block
    first_data_off = min(e.dec_off for e in entries)
    slots_end = hdr.ptr_off + hdr.cnt * 4
    gap_prefix = data[slots_end:first_data_off] if first_data_off > slots_end else b""

    return PackageContainer(
        header=hdr,
        entries=entries,
        str_table_raw=str_data,
        slots=slots,
        gap_prefix_raw=gap_prefix,
    )

def records(raw):
    count=struct.unpack_from('<I',raw)[0]
    assert len(raw)==4+88*count
    return {struct.unpack_from('<H',raw,k)[0]:bytearray(raw[k:k+88]) for k in range(4,len(raw),88)}

def unpack(entry):
    return zlib.decompress(entry.payload) if entry.is_cmp else entry.payload

def repack(original, updates):
    dec=cmp=original.header.dec_data_off
    parts=[]
    for i,part in enumerate(original.entries):
        raw=updates.get(i,unpack(part))
        if i not in updates:
            payload=part.payload
        else:
            payload=zlib.compress(raw,9) if part.is_cmp else raw
        parts.append(replace(part,payload=payload,cmp_len=len(payload),dec_len=len(raw),
                             dec_off=dec,cmp_off=cmp if part.cmp_off else 0))
        cmp=(cmp+len(payload)+15)&~15
        dec=(dec+len(raw)+15)&~15
    result=replace(original,entries=parts,header=replace(original.header,cmp_len=cmp,dec_len=dec)).serialize()
    copy=pak.parse_package(result)
    assert all(unpack(x)==updates.get(i,unpack(original.entries[i]))for i,x in enumerate(copy.entries))
    return result

def append_events(src, additions):
    # SBN2 and DBN2 have the same table. Scene keys are plain, offsets are XORed
    # at their table position, and the inner objects are independently encoded.
    key=int.from_bytes(src[4:8],'little')
    read=lambda pos:db._read_xor_be(src,pos,4,key)
    count=read(8)
    assert count==read(12) and read(24)==16+count*16
    end=16+count*16
    delta=16*len(additions)
    out=bytearray(src[:end]+bytes(delta)+src[end:])
    write=lambda pos,val:db._write_xor_be(out,pos,val,4,key)
    write(8,count+len(additions))
    write(12,count+len(additions))
    for pos in range(24,end,16):
        write(pos,read(pos)+delta)
    for i,(event,obj) in enumerate(additions):
        pos=end+i*16
        assert out[pos-16:pos-8]<event
        out[pos:pos+8]=event
        write(pos+8,len(out))
        write(pos+12,len(obj))
        out.extend(obj)
        while len(out)%8:
            db._write_xor_byte(out,len(out),0,key)
    return out

def talk_only(script):
    key=int.from_bytes(script[4:8],'little')
    start=db._read_xor_be(script,24,4,key)
    sob=bytearray(script[start:start+72])
    k=int.from_bytes(sob[4:8],'little')
    assert sob[:4]==b'SOB2' and db._read_xor_be(sob,68,4,k)==72
    # TALK 0, end statement, return. No flag, face or night-scene instructions.
    for op in bytes.fromhex('83010000 3000 1300 00'):
        db._write_xor_byte(sob,len(sob),op,k)
    return bytes(sob)
