"""Compare vendor drivers in a Mi 4 FFU with a staged WP8.1 device readback."""

import argparse
from bisect import bisect_right
from collections import Counter, defaultdict
from contextlib import ExitStack
import hashlib
import json
from pathlib import Path
import re
import struct

import pefile

from catalog import ah
from extract import R, vol
from hv import Hive
from tree import walk


class SegmentDisk:
    def __init__(self, directory, stack):
        plan = json.loads((directory / "segments.json").read_text(encoding="ascii"))
        self.segments = []
        for row in sorted(plan, key=lambda row: row["start"]):
            start = row["start"] * 512
            length = row["sectors"] * 512
            path = directory / ("verify-" + row["file"])
            if path.stat().st_size != length:
                raise ValueError(f"Wrong readback size for {path.name}")
            self.segments.append((start, start + length, stack.enter_context(path.open("rb"))))
        self.starts = [start for start, _, _ in self.segments]

    def read(self, offset, size):
        data = bytearray(size)
        index = max(0, bisect_right(self.starts, offset) - 1)
        for start, end, stream in self.segments[index:]:
            if start >= offset + size:
                break
            first, last = max(start, offset), min(end, offset + size)
            if first < last:
                stream.seek(first - start)
                chunk = stream.read(last - first)
                if len(chunk) != last - first:
                    raise OSError("Truncated readback segment")
                data[first - offset:last - offset] = chunk
        return bytes(data)


def read_file(volume, index, path):
    ref = index.get(path)
    return volume.file(ref) if ref is not None else None


def service_table(volume, index):
    hive = Hive.__new__(Hive)
    hive.b = read_file(volume, index, "/windows/system32/config/system")
    hive.root = struct.unpack_from("<I", hive.b, 36)[0]
    result = defaultdict(list)
    for path, _, values in hive.walk():
        if not re.fullmatch(r"\\ControlSet001\\Services\\[^\\]+", path, re.I):
            continue
        values = {key.lower(): value for key, value in values.items()}
        image = values.get("imagepath", (0, b""))[1].decode("utf-16le").rstrip("\0")
        match = re.search(r"([^\\/ ]+\.sys)\b", image, re.I)
        start = values.get("start", (0, b""))[1]
        if match:
            mode = int.from_bytes(start, "little") if len(start) == 4 else None
            result[match[1].lower()].append((path.split("\\")[-1], mode))
    return result


def vendor_files(volume, index):
    digests = defaultdict(set)
    for path, ref in index.items():
        if not path.startswith("/windows/system32/catroot/") or not path.endswith(".cat"):
            continue
        package = path.rsplit("/", 1)[-1].split("~", 1)[0]
        if package.startswith("microsoft"):
            continue
        binary = volume.file(ref)
        for prefix, size in ((b"\x04\x20", 32), (b"\x04\x14", 20)):
            for match in re.finditer(re.escape(prefix), binary):
                digests[binary[match.end():match.end() + size]].add(package)

    for path, ref in sorted(index.items()):
        if not path.startswith("/windows/system32/drivers/") or not path.endswith(".sys"):
            continue
        data = volume.file(ref)
        keys = [fn(data).digest() for fn in (hashlib.sha256, hashlib.sha1)]
        if data.startswith(b"MZ"):
            keys += [ah(data, fn)[0] for fn in (hashlib.sha256, hashlib.sha1)]
        packages = set().union(*(digests.get(key, set()) for key in keys))
        if packages:
            yield path, data, sorted(packages)


def exports(volume, index, module):
    for folder in ("/windows/system32/", "/windows/system32/drivers/"):
        data = read_file(volume, index, folder + module)
        if data is None:
            continue
        image = pefile.PE(data=data, fast_load=True)
        image.parse_data_directories(directories=[0])
        symbols = getattr(image, "DIRECTORY_ENTRY_EXPORT", None)
        if symbols is None:
            return set()
        return {item.ordinal for item in symbols.symbols} | {item.name for item in symbols.symbols}
    return None


def missing_imports(image, resolve):
    image.parse_data_directories(directories=[1, 13])
    missing = []
    imports = getattr(image, "DIRECTORY_ENTRY_IMPORT", []) + getattr(image, "DIRECTORY_ENTRY_DELAY_IMPORT", [])
    for dll in imports:
        module = dll.dll.decode("ascii").lower()
        symbols = resolve(module)
        if symbols is None:
            missing.append(module + " (module)")
            continue
        for item in dll.imports:
            if (item.name or item.ordinal) not in symbols:
                name = item.name.decode("ascii") if item.name else f"ordinal {item.ordinal}"
                missing.append(f"{module}!{name}")
    return missing


def audit(stock, hybrid):
    index_stock = {path: ref for ref, path in walk(stock)[0]}
    index_hybrid = {path: ref for ref, path in walk(hybrid)[0]}
    services_stock = service_table(stock, index_stock)
    services_hybrid = service_table(hybrid, index_hybrid)
    cache_stock, cache_hybrid = {}, {}

    def resolve(volume, index, cache, module):
        if module not in cache:
            cache[module] = exports(volume, index, module)
        return cache[module]

    drivers = []
    for path, data, packages in vendor_files(stock, index_stock):
        name = path.rsplit("/", 1)[-1]
        installed = read_file(hybrid, index_hybrid, path)
        image = pefile.PE(data=installed if installed is not None else data, fast_load=True)
        stock_image = pefile.PE(data=data, fast_load=True)
        drivers.append({
            "name": name,
            "packages": packages,
            "file": "same" if installed == data else "absent" if installed is None else "different",
            "stock_services": services_stock[name],
            "hybrid_services": services_hybrid[name],
            "stock_unresolved_imports": missing_imports(stock_image, lambda module: resolve(stock, index_stock, cache_stock, module)),
            "hybrid_unresolved_imports": missing_imports(image, lambda module: resolve(hybrid, index_hybrid, cache_hybrid, module)),
        })
    return drivers


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mi4_ffu", type=Path)
    parser.add_argument("readback_directory", type=Path)
    parser.add_argument("output_json", type=Path)
    args = parser.parse_args()
    with ExitStack() as stack:
        disk = SegmentDisk(args.readback_directory, stack)
        start, _ = R.gpt(disk)["MainOS"]
        drivers = audit(vol(str(args.mi4_ffu)), R.NTFS(disk, start * 512))
    args.output_json.write_text(json.dumps(drivers, indent=2) + "\n", encoding="utf-8")
    print("Vendor driver files:", dict(Counter(row["file"] for row in drivers)))
    for row in drivers:
        added = sorted(set(row["hybrid_unresolved_imports"]) - set(row["stock_unresolved_imports"]))
        if row["file"] != "same" or row["stock_services"] != row["hybrid_services"] or added:
            print(row["name"], row["file"], "services:", row["stock_services"], "->",
                  row["hybrid_services"], "new unresolved imports:", added)


if __name__ == "__main__":
    main()
