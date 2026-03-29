"""Module to extract RPF archives (Activision resource pack format)

RPF is a simple resource archive used by Activision compilations (e.g.,
Activision Anthology for PS2) to bundle ROM files, cover art, manuals,
and screenshots.

File layout::

    [64-byte file header]
    [directory: entry_count * 84-byte entry descriptors]
    [data section: entry contents with optional 64-byte-aligned padding]

File header (64 bytes)::

    Offset  Size  Field
    0x00    4     file_size             Total file size in bytes
    0x04    4     entry_count           Number of entries in the directory
    0x08    4     total_content_size    Sum of all entry content sizes
    0x0C    4     total_content_size    (duplicate of 0x08)
    0x10    12    (reserved)            Zeros
    0x1C    4     header_size           Always 64 (0x40)
    0x20    4     data_section_size     Content + alignment padding
    0x24    28    (reserved)            Zeros

    Invariant: header_size + entry_count * 84 + data_section_size == file_size

Directory entry (84 bytes)::

    Offset  Size  Field
    0x00    4     content_size      Size of this entry's content in bytes
    0x04    4     logical_offset    Cumulative content offset (see below)
    0x08    4     content_size      (duplicate of 0x00)
    0x0C    4     (reserved)        Zero
    0x10    4     (reserved)        Zero
    0x14    64    filename          Null-terminated ASCII, padded with 0xCD

    The logical_offset field stores cumulative content sizes, NOT
    physical file positions.  It does not account for alignment
    padding between entries.  Use the walk algorithm below instead.

Data section walk algorithm::

    Entries are packed sequentially starting at offset 0 within the data
    section.  After each entry's content, an alignment check determines
    whether padding separates it from the next entry:

    1. Read 4 bytes.  If they are 0xFDFDFDFD, skip them and advance
       to the next 64-byte boundary within the data section.
    2. Else if content_size % 64 != 0 and the byte is 0xFD, advance
       to the next 64-byte boundary.
    3. Otherwise the next entry follows immediately (no padding).

    The 0xFD bytes are likely MSVC debug-heap guard markers ("no man's
    land") left by the original Windows build tool.

Confirmed against an independent QuickBMS implementation by Edness:
https://github.com/EdnessP/scripts/blob/main/other/activisionRPF.bms
"""

import logging
import struct

logger = logging.getLogger("gextoolbox")

HEADER_SIZE = 64
DIR_ENTRY_SIZE = 84
FILENAME_FIELD_SIZE = 64
ALIGNMENT = 64


def _align(x, boundary=ALIGNMENT):
    """Round *x* up to the next multiple of *boundary*."""
    return (x + boundary - 1) & ~(boundary - 1)


def _parse_header(data):
    """Parse the 64-byte RPF file header.

    Returns (entry_count, data_section_size).
    Logs header fields and validates structural invariants.
    """
    file_size = struct.unpack_from("<I", data, 0x00)[0]
    entry_count = struct.unpack_from("<I", data, 0x04)[0]
    total_content_size = struct.unpack_from("<I", data, 0x08)[0]
    header_size = struct.unpack_from("<I", data, 0x1C)[0]
    data_section_size = struct.unpack_from("<I", data, 0x20)[0]

    logger.debug(f"RPF file size: {file_size}")
    logger.debug(f"RPF entry count: {entry_count}")
    logger.debug(f"RPF total content size: {total_content_size}")
    logger.debug(f"RPF data section size: {data_section_size}")
    logger.debug(
        f"RPF alignment overhead: {data_section_size - total_content_size} bytes"
    )

    if file_size != len(data):
        logger.warning(f"Header file_size ({file_size}) != actual size ({len(data)})")
    expected = header_size + entry_count * DIR_ENTRY_SIZE + data_section_size
    if expected != file_size:
        logger.warning(
            f"Structural invariant failed: "
            f"header + directory + data = {expected}, file_size = {file_size}"
        )

    return entry_count, data_section_size


def _parse_directory(data, entry_count):
    """Parse the directory into a list of (filename, content_size) tuples."""
    entries = []
    for i in range(entry_count):
        base = HEADER_SIZE + i * DIR_ENTRY_SIZE
        content_size = struct.unpack_from("<I", data, base + 0x00)[0]
        # logical_offset at base + 0x04 is not used for extraction
        name_raw = data[base + 0x14 : base + 0x14 + FILENAME_FIELD_SIZE]
        name = name_raw.split(b"\x00")[0].decode("ascii", errors="replace")
        entries.append((name, content_size))
        logger.debug(f"  entry {i}: {name} ({content_size} bytes)")
    return entries


def extract(bytes_obj):
    """Extract all entries from an RPF archive.

    Returns a dict keyed by filename::

        {filename: {"contents": bytes, "size": int, "entry": int}}
    """
    data = bytes(bytes_obj)
    entry_count, data_section_size = _parse_header(data)
    entries = _parse_directory(data, entry_count)
    data_start = HEADER_SIZE + entry_count * DIR_ENTRY_SIZE
    data_section = data[data_start : data_start + data_section_size]

    pos = 0
    files = {}

    for i, (name, content_size) in enumerate(entries):
        contents = data_section[pos : pos + content_size]
        files[name] = {
            "contents": contents,
            "size": content_size,
            "entry": i,
        }
        logger.debug(
            f"  extracted {name}: {content_size} bytes "
            f"at data-section offset 0x{pos:x} (file offset 0x{data_start + pos:x})"
        )

        pos += content_size

        # Alignment padding check: if an 0xFD marker is present after
        # this entry's content, advance to the next 64-byte boundary
        # before starting the next entry.
        if i < entry_count - 1 and pos + 4 <= len(data_section):
            marker = struct.unpack_from("<I", data_section, pos)[0]
            if marker == 0xFDFDFDFD:
                pos = _align(pos + 4)
            elif content_size % ALIGNMENT != 0 and data_section[pos] == 0xFD:
                pos = _align(pos)

    return files
