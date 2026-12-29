"""Reset the unsupported NTFS 2.0 journal on a checked MainOS build copy."""

import importlib.util
import os
import struct
import sys

spec = importlib.util.spec_from_file_location(
    'rntfs', os.path.join(os.path.dirname(__file__), 'rntfs.py'))
R = importlib.util.module_from_spec(spec)
spec.loader.exec_module(R)


def prepare(path):
    with open(path, 'r+b') as image:
        class Disk:
            def read(self, offset, size):
                image.seek(offset)
                return image.read(size)

        disk = Disk()
        volume = R.NTFS(disk, 0)
        _, runs, size, flags = volume.attrs(volume.rec(2), 2)[0x80, '']
        if (not runs or flags or not size
                or size != sum(count * volume.cl for count, _ in runs)):
            raise SystemExit('Unexpected NTFS journal allocation')

        header = volume.rd(runs, 0, 32)
        if header == b'\xff' * len(header):
            return
        if header[:4] != b'RSTR':
            raise SystemExit('Invalid NTFS journal header')
        page_size = struct.unpack_from('<I', header, 16)[0]
        if page_size not in (4096, 8192) or size < 2 * page_size:
            raise SystemExit('Unexpected NTFS journal restart page size')
        backup = volume.rd(runs, page_size, 32)
        for page in (header, backup):
            if (page[:4] != b'RSTR'
                    or struct.unpack_from('<I', page, 16)[0] != page_size
                    or struct.unpack_from('<HH', page, 26) != (0, 2)):
                raise SystemExit('Unexpected NTFS journal restart page')

        image_size = os.fstat(image.fileno()).st_size
        for count, cluster in runs:
            if (cluster is None or cluster <= 0 or count <= 0
                    or (cluster + count) * volume.cl > image_size):
                raise SystemExit('NTFS journal extent outside the image')
        empty = b'\xff' * (1024 * 1024)
        for count, cluster in runs:
            image.seek(cluster * volume.cl)
            remaining = count * volume.cl
            while remaining:
                amount = min(remaining, len(empty))
                image.write(empty[:amount])
                remaining -= amount
        print('Reset NTFS 2.0 journal on the checked MainOS build copy')


if __name__ == '__main__':
    prepare(sys.argv[1])
