"""Read and write game text resources."""
from __future__ import annotations

import struct
from dataclasses import dataclass, field

SIGS = (b"STRI", b"CDEI", b"STRB", b"CDEB", b"CONF", b"INDX")
PAD_BYTE = 0xC9
NEWLINE_DISPLAY = "◙"  # ◙: how the IR / review tooling writes a stored newline


class TrbFormatError(ValueError):
    """The input does not hold the established TRB contract."""


class UnknownCharacter(ValueError):
    """A character has no entry in the lookup table (flag-0 encoding refused)."""

    def __init__(self, chars: str, ordinal: int | None = None):
        self.chars = chars
        self.ordinal = ordinal
        super().__init__(f"row {ordinal}: no lookup entry for {chars!r}")


class DanglingToken(ValueError):
    """A flag-0 payload references a lookup index that the table does not define."""


@dataclass(frozen=True)
class Row:
    ordinal: int
    offset: int
    declared: int
    flag: int


@dataclass
class Trb:
    raw: bytes
    payloads: dict[bytes, bytes]          # signature -> chunk payload (incl. pad)
    rows: list[Row]
    table: list[str]                      # CDEI-indexed lookup entries
    cdei_count_raw: int                   # u16 slots in CDEI (incl. pad slots)
    cdeb_indexed_end: int                 # end of the last CDEI-addressed string in CDEB
    cdeb_tail: list[str] = field(default_factory=list)   # CDEB strings after it with no CDEI entry
    payload_of: list[bytes] = field(default_factory=list)  # per-row STRB payload incl. terminator

    @property
    def strb(self) -> bytes:
        return self.payloads[b"STRB"]


def _pad4(n: int) -> int:
    return (-n) % 4


def flag0_span(blob: bytes, offset: int) -> int:
    """End (exclusive) of a flag-0 payload starting at offset, terminator included."""
    pos = offset
    n = len(blob)
    while pos < n:
        b = blob[pos]
        pos += 1
        if b == 0:
            return pos
        if b >= 0x80:
            if pos >= n:
                raise TrbFormatError(f"two-byte token cut by end of STRB at {offset}")
            pos += 1
    raise TrbFormatError(f"flag-0 payload at {offset} has no terminator")


def flag1_span(blob: bytes, offset: int) -> int:
    end = blob.find(b"\x00", offset)
    if end < 0:
        raise TrbFormatError(f"flag-1 payload at {offset} has no NUL")
    return end + 1


def tokens_of(payload: bytes) -> list[int]:
    """Lookup indices of a flag-0 payload (terminator excluded)."""
    out, i = [], 0
    body = payload[:-1] if payload.endswith(b"\x00") else payload
    while i < len(body):
        b = body[i]
        if b >= 0x80:
            out.append(((b - 0x80) << 8) | body[i + 1])
            i += 2
        else:
            out.append(b)
            i += 1
    return out


def parse(data: bytes) -> Trb:
    pos, payloads = 0, {}
    for sig in SIGS:
        if data[pos : pos + 4] != sig:
            raise TrbFormatError(f"expected {sig!r} at {pos}, found {data[pos:pos + 4]!r}")
        size = struct.unpack_from("<I", data, pos + 4)[0]
        payloads[sig] = data[pos + 8 : pos + 8 + size]
        if len(payloads[sig]) != size:
            raise TrbFormatError(f"{sig!r} runs past the file")
        pos += 8 + size
    if data[pos:] != b"\x00" * 8:
        raise TrbFormatError(f"terminator is not 8 zero bytes ({len(data) - pos} bytes after INDX)")
    # Chunk payloads are NOT required to be 4-byte multiples: the original 2.1.x file has a
    # 10,334-byte CDEI (5,166 entries + one 0xC9C9 slot), which shifts every later chunk by 2.

    stri = payloads[b"STRI"]
    rows = [Row(i, *struct.unpack_from("<IHH", stri, i * 8)) for i in range(len(stri) // 8)]

    cdei, cdeb = payloads[b"CDEI"], payloads[b"CDEB"]
    slots = list(struct.unpack_from("<%dH" % (len(cdei) // 2), cdei))
    offs = list(slots)
    while offs and offs[-1] == PAD_BYTE * 0x101:
        offs.pop()
    table, cursor = [], 0
    for i, o in enumerate(offs):
        if o != cursor:
            raise TrbFormatError(f"CDEI entry {i} at {o}, expected contiguous {cursor}")
        end = cdeb.index(b"\x00", o)
        table.append(cdeb[o:end].decode("utf-8"))
        cursor = end + 1
    cdeb_indexed_end = cursor
    tail_bytes = cdeb[cursor:].rstrip(bytes([PAD_BYTE]))
    tail = [t.decode("utf-8") for t in tail_bytes.split(b"\x00")[:-1]] if tail_bytes else []
    if tail_bytes and not tail_bytes.endswith(b"\x00"):
        raise TrbFormatError("CDEB tail is not NUL-terminated")

    blob = payloads[b"STRB"]
    payload_of, cursor = [], 0
    for r in rows:
        if r.offset != cursor:
            raise TrbFormatError(f"row {r.ordinal} offset {r.offset} != packed cursor {cursor}")
        if r.flag == 2:
            if r.declared != 0:
                raise TrbFormatError(f"flag-2 row {r.ordinal} declares {r.declared}")
            payload_of.append(b"")
            continue
        if r.flag == 1:
            end = flag1_span(blob, r.offset)
        elif r.flag == 0:
            end = flag0_span(blob, r.offset)
        else:
            raise TrbFormatError(f"row {r.ordinal} has unknown flag {r.flag}")
        payload_of.append(blob[r.offset : end])
        cursor = end
    if blob[cursor:] != bytes([PAD_BYTE]) * (len(blob) - cursor) or len(blob) - cursor != _pad4(cursor):
        raise TrbFormatError(f"STRB tail after the last row is not the 0xC9 alignment pad")
    return Trb(data, payloads, rows, table, len(slots), cdeb_indexed_end, tail, payload_of)


def decode_payload(trb: Trb, row: Row, payload: bytes, *, table: list[str] | None = None) -> str | None:
    """Decoded text with real newlines; raises DanglingToken for indices the table lacks."""
    if row.flag == 2:
        return None
    if row.flag == 1:
        return payload[:-1].decode("utf-8")
    table = trb.table if table is None else table
    out = []
    for t in tokens_of(payload):
        if t <= 0 or t >= len(table):
            raise DanglingToken(f"row {row.ordinal}: lookup index {t} not in table of {len(table)}")
        out.append(table[t])
    return "".join(out)


def decode_row(trb: Trb, ordinal: int) -> str | None:
    return decode_payload(trb, trb.rows[ordinal], trb.payload_of[ordinal])


def to_storage_text(display_text: str) -> str:
    """IR/review text writes a stored newline as ◙; the TRB stores a real newline."""
    return display_text.replace(NEWLINE_DISPLAY, "\n")


def encode_flag1(text: str) -> bytes:
    raw = text.encode("utf-8")
    if b"\x00" in raw:
        raise TrbFormatError("text contains NUL")
    return raw + b"\x00"


def encode_flag0(text: str, index_of: dict[str, int], ordinal: int | None = None) -> bytes:
    missing = "".join(sorted({c for c in text if c not in index_of}))
    if missing:
        raise UnknownCharacter(missing, ordinal)
    out = bytearray()
    for c in text:
        i = index_of[c]
        if i <= 0:
            raise TrbFormatError(f"character {c!r} maps to the terminator index")
        if i < 0x80:
            out.append(i)
        elif i <= 0x7FFF:
            out += bytes((0x80 | (i >> 8), i & 0xFF))
        else:
            raise TrbFormatError(f"lookup index {i} exceeds the two-byte token range")
    return bytes(out) + b"\x00"


def index_of_table(table: list[str]) -> dict[str, int]:
    idx: dict[str, int] = {}
    for i, t in enumerate(table):
        if i == 0:
            continue
        if len(t) != 1:
            raise TrbFormatError(f"lookup entry {i} is {t!r}, not one character")
        if t in idx:
            raise TrbFormatError(f"lookup entry {t!r} duplicated at {idx[t]} and {i}")
        idx[t] = i
    return idx


def _chunk(sig: bytes, payload: bytes) -> bytes:
    payload = payload + bytes([PAD_BYTE]) * _pad4(len(payload))
    return sig + struct.pack("<I", len(payload)) + payload


def _table_chunks(trb: Trb, table: list[str] | None) -> tuple[bytes, bytes]:
    if table is None:
        return trb.payloads[b"CDEI"], trb.payloads[b"CDEB"]
    if table[: len(trb.table)] != trb.table:
        raise TrbFormatError("lookup extension must keep every existing entry at its index")
    cdeb = bytearray()
    offs = []
    for t in table:
        offs.append(len(cdeb))
        cdeb += t.encode("utf-8") + b"\x00"
    if len(cdeb) > 0xFFFF:
        raise TrbFormatError("CDEB exceeds the u16 offset range")
    old_cdeb = trb.payloads[b"CDEB"]
    if bytes(cdeb[: trb.cdeb_indexed_end]) != old_cdeb[: trb.cdeb_indexed_end]:
        raise TrbFormatError("extension moved existing CDEB strings")
    return struct.pack("<%dH" % len(offs), *offs) + bytes([PAD_BYTE, PAD_BYTE]), bytes(cdeb)


def serialize(trb: Trb, replacements: dict[int, bytes] | None = None, table: list[str] | None = None,
              declared: dict[int, int] | None = None) -> bytes:
    """Rebuild the file. ``replacements`` maps row ordinal -> new payload (terminator included);
    ``declared`` maps the same ordinals -> their u16 declared value; ``table`` optionally extends
    the lookup table (append-only). Everything else is carried over byte-for-byte."""
    replacements = replacements or {}
    declared = declared or {}
    if set(replacements) != set(declared):
        raise TrbFormatError("every replaced row needs its declared value")
    stri, strb = bytearray(), bytearray()
    for r in trb.rows:
        if r.ordinal in replacements:
            if r.flag == 2:
                raise TrbFormatError(f"row {r.ordinal} is a flag-2 non-text row; refusing to write text")
            payload = replacements[r.ordinal]
            d = declared[r.ordinal]
            if not payload.endswith(b"\x00"):
                raise TrbFormatError(f"row {r.ordinal} payload lacks its terminator")
            if r.flag == 1 and b"\x00" in payload[:-1]:
                raise TrbFormatError(f"row {r.ordinal} flag-1 payload has an inner NUL")
            if r.flag == 0 and flag0_span(payload, 0) != len(payload):
                raise TrbFormatError(f"row {r.ordinal} flag-0 payload ends before its last byte")
            if not 0 <= d <= 0xFFFF:
                raise TrbFormatError(f"row {r.ordinal} declared {d} outside u16")
        else:
            payload, d = trb.payload_of[r.ordinal], r.declared
        stri += struct.pack("<IHH", len(strb), d, r.flag)
        strb += payload
    if len(strb) > 0xFFFFFFFF:
        raise TrbFormatError("STRB exceeds the u32 offset range")
    cdei, cdeb = _table_chunks(trb, table)
    out = b"".join([
        _chunk(b"STRI", bytes(stri)),
        b"CDEI" + struct.pack("<I", len(cdei)) + cdei,
        _chunk(b"STRB", bytes(strb)),
        _chunk(b"CDEB", cdeb) if table is not None else b"CDEB" + struct.pack("<I", len(cdeb)) + cdeb,
        b"CONF" + struct.pack("<I", len(trb.payloads[b"CONF"])) + trb.payloads[b"CONF"],
        b"INDX" + struct.pack("<I", len(trb.payloads[b"INDX"])) + trb.payloads[b"INDX"],
        b"\x00" * 8,
    ])
    return out


def indx_refs(trb: Trb) -> list[tuple[int, int, int, int]]:
    """All INDX references as (category, sub, item, row_ordinal); raises on any malformed pointer."""
    p = trb.payloads[b"INDX"]
    top = struct.unpack_from("<256I", p, 0)
    refs = []
    for cat, off in enumerate(top):
        if not off:
            continue
        if off + 4 > len(p):
            raise TrbFormatError(f"INDX category {cat} points past the chunk")
        n = struct.unpack_from("<I", p, off)[0]
        subs = struct.unpack_from("<%dI" % n, p, off + 4)
        for si, so in enumerate(subs):
            if not so:
                continue
            lo = off + so
            m = struct.unpack_from("<I", p, lo)[0]
            if lo + 4 + 2 * m > len(p):
                raise TrbFormatError(f"INDX leaf {cat}/{si} runs past the chunk")
            for k, v in enumerate(struct.unpack_from("<%dH" % m, p, lo + 4)):
                refs.append((cat, si, k, v))
    return refs
