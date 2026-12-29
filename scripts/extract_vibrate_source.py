"""Extract the original, cataloged Mi 4 vibration service from the Windows backup."""

import argparse
import ctypes
import hashlib
from pathlib import Path
import struct

from catalog import ah
from extract import R, Raw

EXE = "/windows/system32/vibratekeyservice.exe"
CAT = ("/windows/system32/catroot/{f750e6c3-38ee-11d1-85e5-00c04fc295ee}/"
       "oem.service.vibratekeyservice~628844477771337a~arm~~3114.1.0.0.cat")
EXPECTED_SHA256 = "1a2ab9408d82713790fc013cf858a1f7b1036c513dc24cfe69ec3650280ced24"


def read_xpress4k(volume, ref):
    attrs = volume.attrs(volume.rec(ref), ref)
    if (0x80, "WofCompressedData") not in attrs:
        return volume.file(ref)
    reparse = volume.val(attrs[0xc0, ""])
    if struct.unpack("<IHHIIII", reparse) != (0x80000017, 16, 0, 1, 2, 1, 0):
        raise ValueError("Expected a WOF XPRESS4K file")
    size = attrs[0x80, ""][2]
    payload = volume.val(attrs[0x80, "WofCompressedData"])
    count = (size + 4095) // 4096
    table_size = 4 * (count - 1)
    offsets = [0, *struct.unpack_from(f"<{count - 1}I", payload), len(payload) - table_size]

    ntdll = ctypes.WinDLL("ntdll")
    ulong, ptr = ctypes.c_ulong, ctypes.c_void_p
    ntdll.RtlGetCompressionWorkSpaceSize.argtypes = [ctypes.c_ushort, ctypes.POINTER(ulong), ctypes.POINTER(ulong)]
    ntdll.RtlDecompressBufferEx.argtypes = [ctypes.c_ushort, ptr, ulong, ptr, ulong, ctypes.POINTER(ulong), ptr]
    workspace_sizes = ulong(), ulong()
    if ntdll.RtlGetCompressionWorkSpaceSize(4, *(ctypes.byref(n) for n in workspace_sizes)):
        raise ValueError("XPRESS workspace query failed")
    workspace = ctypes.create_string_buffer(workspace_sizes[1].value)

    parts = []
    for index, (start, end) in enumerate(zip(offsets, offsets[1:])):
        expected = min(4096, size - index * 4096)
        if not 0 <= start < end <= len(payload) - table_size or end - start > expected:
            raise ValueError("Invalid WOF chunk bounds")
        compressed = payload[table_size + start:table_size + end]
        if len(compressed) == expected:
            parts.append(compressed)
            continue
        result = ctypes.create_string_buffer(expected)
        final_size = ulong()
        status = ntdll.RtlDecompressBufferEx(4, result, expected,
                                            ctypes.create_string_buffer(compressed), len(compressed),
                                            ctypes.byref(final_size), workspace)
        if status or final_size.value != expected:
            raise ValueError(f"XPRESS chunk {index} failed to decompress")
        parts.append(result.raw)
    return b"".join(parts)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stock_emmc", type=Path)
    parser.add_argument("output_dir", type=Path)
    args = parser.parse_args()
    disk = Raw(args.stock_emmc)
    start, _ = R.gpt(disk)["MainOS"]
    volume = R.NTFS(disk, start * 512)
    exe = read_xpress4k(volume, volume.path(EXE))
    catalog = volume.file(volume.path(CAT))
    if (hashlib.sha256(exe).hexdigest() != EXPECTED_SHA256
            or ah(exe, hashlib.sha256)[0] not in catalog):
        raise ValueError("Vibration service does not match the expected original catalog")
    args.output_dir.mkdir()
    (args.output_dir / Path(EXE).name).write_bytes(exe)
    (args.output_dir / Path(CAT).name).write_bytes(catalog)
    print("Extracted the original vibration service and matching catalog.")


if __name__ == "__main__":
    main()
