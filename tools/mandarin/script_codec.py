IRError = ValueError

def _keystream_byte(key: int, position: int) -> int:
    key_bytes = (key & 0xFF, (key >> 8) & 0xFF, (key >> 16) & 0xFF)
    seed = (key >> 24) & 0xFF
    return (key_bytes[position % 3] + seed * (position // 3)) & 0xFF

def _read_xor_byte(data: bytes | bytearray, position: int, key: int) -> int:
    if position < 0 or position >= len(data):
        raise IRError(f"encrypted read out of range at {position}/{len(data)}")
    return data[position] ^ _keystream_byte(key, position)

def _read_xor_be(data: bytes | bytearray, position: int, size: int, key: int) -> int:
    value = 0
    for offset in range(size):
        value = (value << 8) | _read_xor_byte(data, position + offset, key)
    return value

def _ensure(buffer: bytearray, size: int) -> None:
    if len(buffer) < size:
        buffer.extend(b"\x00" * (size - len(buffer)))

def _write_xor_byte(buffer: bytearray, position: int, value: int, key: int) -> None:
    _ensure(buffer, position + 1)
    buffer[position] = (value & 0xFF) ^ _keystream_byte(key, position)

def _write_xor_be(buffer: bytearray, position: int, value: int, size: int, key: int) -> None:
    for offset in range(size):
        shift = 8 * (size - offset - 1)
        _write_xor_byte(buffer, position + offset, (value >> shift) & 0xFF, key)

def build_sdl2(value: dict) -> bytes:
    unknown = value["unknown"]
    dialogs = value["dialogs"]
    if len(unknown) > 0xFFFF or len(dialogs) > 0xFFFF:
        raise IRError("SDL2 cardinality exceeds UInt16")
    key = int(value["key"])
    output = bytearray()
    _ensure(output, 12)
    output[0:4] = b"SDL2"
    output[4:8] = key.to_bytes(4, "little")
    _write_xor_be(output, 8, len(unknown), 2, key)
    _write_xor_be(output, 10, len(dialogs), 2, key)
    section_a_length = len(unknown) * 4 + sum(len(row["values"]) * 8 for row in unknown)
    section_a_offset = 12 + len(unknown) * 8 + len(dialogs) * 4
    section_b_offset = section_a_offset + section_a_length
    dialogs_offset = section_b_offset + len(unknown) * 8
    for ordinal, row in enumerate(unknown):
        table_pos = 12 + ordinal * 8
        _write_xor_be(output, table_pos, section_b_offset, 4, key)
        _write_xor_be(output, table_pos + 4, section_a_offset, 4, key)
        _write_xor_be(output, section_a_offset, len(row["values"]), 4, key)
        section_a_offset += 4
        for pair in row["values"]:
            _write_xor_be(output, section_a_offset, int(pair["value0"]), 4, key)
            _write_xor_be(output, section_a_offset + 4, int(pair["value1"]), 4, key)
            section_a_offset += 8
        _write_xor_be(output, section_b_offset, int(row["value0"]), 4, key)
        _write_xor_be(output, section_b_offset + 4, int(row["value1"]), 4, key)
        section_b_offset += 8
    dialog_table_offset = 12 + len(unknown) * 8
    for ordinal, text in enumerate(dialogs):
        encoded = text.encode("utf-8")
        if len(encoded) > 0xFFFF:
            raise IRError(f"SDL2 Dialog UTF-8 length exceeds UInt16 at {ordinal}")
        _write_xor_be(output, dialog_table_offset + ordinal * 4, dialogs_offset, 4, key)
        _write_xor_be(output, dialogs_offset, len(encoded), 2, key)
        for index, byte in enumerate(encoded):
            _write_xor_byte(output, dialogs_offset + 2 + index, byte, key)
        dialogs_offset += 2 + len(encoded)
        while dialogs_offset & 3:
            _write_xor_byte(output, dialogs_offset, 0, key)
            dialogs_offset += 1
    _ensure(output, dialogs_offset)
    return bytes(output[:dialogs_offset])
def parse_sdl2(data: bytes, container_absolute_offset: int = 0) -> dict:
    if data[:4] != b"SDL2" or len(data) < 12:
        raise IRError("SDL2 signature/length invalid")
    key = int.from_bytes(data[4:8], "little")
    table_count = _read_xor_be(data, 8, 2, key)
    dialog_count = _read_xor_be(data, 10, 2, key)
    table_end = 12 + table_count * 8 + dialog_count * 4
    if table_end > len(data):
        raise IRError("SDL2 offset tables exceed buffer")
    unknown_rows: list[dict] = []
    for ordinal in range(table_count):
        table_pos = 12 + ordinal * 8
        section_b = _read_xor_be(data, table_pos, 4, key)
        section_a = _read_xor_be(data, table_pos + 4, 4, key)
        if section_a + 4 > len(data) or section_b + 8 > len(data):
            raise IRError("SDL2 section offset out of range")
        value_count = _read_xor_be(data, section_a, 4, key)
        if section_a + 4 + value_count * 8 > len(data):
            raise IRError("SDL2 SectionA values exceed buffer")
        values = []
        for value_ordinal in range(value_count):
            pos = section_a + 4 + value_ordinal * 8
            values.append(
                {
                    "value0": _read_xor_be(data, pos, 4, key),
                    "value1": _read_xor_be(data, pos + 4, 4, key),
                }
            )
        unknown_rows.append(
            {
                "value0": _read_xor_be(data, section_b, 4, key),
                "value1": _read_xor_be(data, section_b + 4, 4, key),
                "values": values,
            }
        )
    dialog_table_offset = 12 + table_count * 8
    dialogs: list[str] = []
    dialog_mappings: list[dict] = []
    previous_offset = -1
    for ordinal in range(dialog_count):
        table_pos = dialog_table_offset + ordinal * 4
        dialog_offset = _read_xor_be(data, table_pos, 4, key)
        if dialog_offset <= previous_offset or dialog_offset + 2 > len(data):
            raise IRError("SDL2 Dialog offsets are invalid or non-monotonic")
        previous_offset = dialog_offset
        byte_length = _read_xor_be(data, dialog_offset, 2, key)
        payload_offset = dialog_offset + 2
        payload_end = payload_offset + byte_length
        if payload_end > len(data):
            raise IRError("SDL2 Dialog payload exceeds buffer")
        payload = bytes(
            _read_xor_byte(data, payload_offset + index, key)
            for index in range(byte_length)
        )
        try:
            text = payload.decode("utf-8", errors="strict")
        except UnicodeDecodeError as error:
            raise IRError(f"SDL2 Dialog UTF-8 failure at ordinal {ordinal}") from error
        aligned_end = (payload_end + 3) & ~3
        if aligned_end > len(data):
            raise IRError("SDL2 Dialog alignment exceeds buffer")
        dialogs.append(text)
        dialog_mappings.append(
            {
                "dialog_ordinal": ordinal,
                "offset_table_local_byte_offset": table_pos,
                "offset_table_absolute_byte_offset": container_absolute_offset + table_pos,
                "string_length_local_byte_offset": dialog_offset,
                "string_length_absolute_byte_offset": container_absolute_offset + dialog_offset,
                "encrypted_payload_local_byte_offset": payload_offset,
                "encrypted_payload_absolute_byte_offset": container_absolute_offset + payload_offset,
                "encrypted_payload_byte_length": byte_length,
                "aligned_local_byte_end": aligned_end,
                "aligned_absolute_byte_end": container_absolute_offset + aligned_end,
            }
        )
    return {
        "key": key,
        "table0_count": table_count,
        "dialog_count": dialog_count,
        "unknown": unknown_rows,
        "dialogs": dialogs,
        "dialog_mappings": dialog_mappings,
        "byte_length": len(data),
    }

def parse_dbin2(data: bytes) -> dict:
    if data[:4] != b"DBN2" or len(data) < 16:
        raise IRError("DBN2 signature/length invalid")
    key = int.from_bytes(data[4:8], "little")
    entry_count = _read_xor_be(data, 8, 4, key)
    unknown = _read_xor_be(data, 12, 4, key)
    if 16 + entry_count * 16 > len(data):
        raise IRError("DBN2 entry table exceeds file")
    entries: list[dict] = []
    previous_offset = -1
    for ordinal in range(entry_count):
        table_pos = 16 + ordinal * 16
        unknown0 = _read_xor_be(data, table_pos, 4, key)
        unknown1 = _read_xor_be(data, table_pos + 4, 4, key)
        offset = _read_xor_be(data, table_pos + 8, 4, key)
        length = _read_xor_be(data, table_pos + 12, 4, key)
        if offset <= previous_offset or offset + length > len(data):
            raise IRError("DBN2 entry offset/length invalid")
        previous_offset = offset
        sdl2 = parse_sdl2(data[offset : offset + length], container_absolute_offset=offset)
        entries.append(
            {
                "entry_ordinal": ordinal,
                "unknown0": unknown0,
                "unknown1": unknown1,
                "container_entry_table_byte_offset": table_pos,
                "container_payload_byte_offset": offset,
                "container_payload_byte_length": length,
                "sdl2": sdl2,
            }
        )
    return {
        "key": key,
        "unknown": unknown,
        "entry_count": entry_count,
        "entries": entries,
        "byte_length": len(data),
    }

def build_dbin2(value: dict) -> bytes:
    entries = value["entries"]
    key = int(value["key"])
    output = bytearray()
    _ensure(output, 16)
    output[0:4] = b"DBN2"
    output[4:8] = key.to_bytes(4, "little")
    _write_xor_be(output, 8, len(entries), 4, key)
    _write_xor_be(output, 12, int(value["unknown"]), 4, key)
    data_offset = 16 + len(entries) * 16
    for ordinal, entry in enumerate(entries):
        table_pos = 16 + ordinal * 16
        inner = build_sdl2(entry["sdl2"])
        _write_xor_be(output, table_pos, int(entry["unknown0"]), 4, key)
        _write_xor_be(output, table_pos + 4, int(entry["unknown1"]), 4, key)
        _write_xor_be(output, table_pos + 8, data_offset, 4, key)
        _write_xor_be(output, table_pos + 12, len(inner), 4, key)
        _ensure(output, data_offset + len(inner))
        output[data_offset : data_offset + len(inner)] = inner
        data_offset += len(inner)
        while data_offset & 7:
            _write_xor_byte(output, data_offset, 0, key)
            data_offset += 1
    _ensure(output, data_offset)
    return bytes(output[:data_offset])
