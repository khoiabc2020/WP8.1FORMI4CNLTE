# mkflash.py: flash/wp81mi4.img (sparse) + flash/rawprogram0.xml. Writes only GPT, UEFI_*_NV, EFIESP, MainOS and Data.
import struct,uuid,zlib,os,sys,importlib.util
def L(n):
    sp=importlib.util.spec_from_file_location(n,os.path.join(os.path.dirname(os.path.abspath(__file__)),n+'.py')); m=importlib.util.module_from_spec(sp); sp.loader.exec_module(m); return m
R=L('rntfs')
D=30777344; SS=512; MAIN=524288; EFI=154624; EL=65536
class Raw:
    def __init__(s,p): s.f=open(p,'rb')
    def read(s,o,n): s.f.seek(o); return s.f.read(n)
def partition_table(disk):
    header = disk.read(SS, SS)
    lba, count, entry_size = struct.unpack_from('<QII', header, 72)
    if header[:8] != b'EFI PART' or (lba, count, entry_size) != (2, 128, 128):
        raise SystemExit('Unexpected GPT format')
    table = bytearray(disk.read(lba * SS, count * entry_size))
    entries = {}
    for offset in range(0, len(table), entry_size):
        if any(table[offset:offset + 16]):
            name = table[offset + 56:offset + 128].decode('utf-16le').rstrip('\0')
            entries[name] = offset
    return header, table, entries

def bounds(table, offset):
    return struct.unpack_from('<QQ', table, offset + 32)

def partition_id(table, offset):
    return table[offset + 16:offset + 32]

def plan_layout(mi4, lumia):
    header, table, entries = partition_table(mi4)
    source_header, source, source_entries = partition_table(lumia)
    if header[56:72] != source_header[56:72]:
        raise SystemExit('Disk GUID differs between ROMs')
    for name in ('MainOS', 'EFIESP'):
        if partition_id(table, entries[name]) != partition_id(source, source_entries[name]):
            raise SystemExit(f'{name} GUID differs between ROMs')
    if (bounds(table, entries['EFIESP']) != (EFI, EFI + EL - 1)
            or bounds(table, entries['MainOS'])[0] != MAIN):
        raise SystemExit('Unexpected Mi 4 partition offsets')
    for name, expected in (('UEFI_BS_NV', (2048, 2559)), ('UEFI_RT_NV', (3072, 3583))):
        if bounds(table, entries[name]) != expected:
            raise SystemExit(f'Unexpected Mi 4 {name} offset')
    sizes = {}
    for name in ('EFIESP', 'MainOS', 'Data'):
        start, end = bounds(source, source_entries[name])
        if end < start:
            raise SystemExit(f'Invalid Lumia {name} bounds')
        sizes[name] = end - start + 1
    if sizes['EFIESP'] != EL:
        raise SystemExit('Unexpected Lumia EFIESP size')
    data_start = MAIN + sizes['MainOS']
    for name, start in (('MainOS', MAIN), ('Data', data_start)):
        struct.pack_into('<QQ', table, entries[name] + 32, start, start + sizes[name] - 1)
    for name in ('Data', 'DPP'):
        offset = entries[name]
        table[offset + 16:offset + 32] = partition_id(source, source_entries[name])
    ranges = sorted(bounds(table, offset) for offset in entries.values())
    if (ranges[0][0] < 34 or ranges[-1][1] > D - 34
            or any(start > end for start, end in ranges)
            or any(a[1] >= b[0] for a, b in zip(ranges, ranges[1:]))):
        raise SystemExit('Resulting GPT has overlapping or out-of-range partitions')
    return header, table, sizes['MainOS'], data_start, sizes['Data']

def open_ffu(path):
    return R.FFU(R.Src(path))

def ntfs_boot_sectors(disk, start, length, name):
    primary = disk.read(start * SS, SS)
    backup = disk.read((start + length - 1) * SS, SS)
    if (primary[3:11] != b'NTFS    ' or primary[510:512] != b'\x55\xaa'
            or struct.unpack_from('<H', primary, 11)[0] != SS
            or struct.unpack_from('<Q', primary, 40)[0] != length - 1):
        raise SystemExit(f'Invalid {name} NTFS boot sector or volume size')
    if backup == bytes(SS):
        # Some FFUs omit the duplicate boot sector from their sparse image.
        backup = primary
    elif backup[3:11] != b'NTFS    ' or backup[510:512] != b'\x55\xaa':
        raise SystemExit(f'Invalid {name} NTFS backup boot sector')
    return bytearray(primary), bytearray(backup)

if len(sys.argv) == 4 and sys.argv[1] == '--check-layout':
    lumia = open_ffu(sys.argv[3])
    _, _, main_sectors, data_start, data_sectors = plan_layout(
        open_ffu(sys.argv[2]), lumia)
    partitions = R.gpt(lumia)
    for name in ('MainOS', 'Data'):
        start, end = partitions[name]
        ntfs_boot_sectors(lumia, start, end - start + 1, name)
    print(f'GPT layout OK: MainOS {main_sectors} sectors, Data {data_sectors} sectors at {data_start}')
    sys.exit(0)

w=Raw('win10.img')
h,T,ML,DATA,DL=plan_layout(w,open_ffu('wp81.ffu'))
def hdr(my,alt,el):
    x=bytearray(h[:92]); struct.pack_into('<I',x,16,0); struct.pack_into('<QQQQ',x,24,my,alt,34,D-34); struct.pack_into('<Q',x,72,el); struct.pack_into('<I',x,88,zlib.crc32(T)); struct.pack_into('<I',x,16,zlib.crc32(bytes(x))); return bytes(x)+bytes(420)
mbr=bytearray(w.read(0,512)); struct.pack_into('<I',mbr,446+12,D-1)
f=open('flash/wp81mi4.img','wb'); f.truncate(D*SS); C=[]
def put(sec,b): f.seek(sec*SS); f.write(b)
put(0,bytes(mbr)+hdr(1,D-1,2)+bytes(T)); C.append((0,34))
put(D-33,bytes(T)+hdr(D-1,1,D-33)); C.append((D-33,33))
C+=[(2048,512),(3072,512)]                      # UEFI_BS_NV, UEFI_RT_NV = 0
e=bytearray(open('hybrid/efiesp.fat','rb').read()); assert len(e)==EL*SS; struct.pack_into('<I',e,28,EFI); put(EFI,e); C.append((EFI,EL))
def ntfs(p,base,ln):
    v=R.NTFS(Raw(p),0); assert os.path.getsize(p)==ln*SS
    primary,backup=ntfs_boot_sectors(v.d,0,ln,p); tot=ln-1; sc=v.cl//SS
    bm=v.val(v.attrs(v.rec(6),6)[0x80,'']); c=0; N=tot//sc; r=[]
    while c<N:
        if bm[c>>3]>>(c&7)&1:
            s=c
            while c<N and bm[c>>3]>>(c&7)&1: c+=1
            r.append([s*sc,(c-s)*sc])
        else: c+=1
    m=[r[0]]
    for a,b in r[1:]:
        if a-(m[-1][0]+m[-1][1])<=2048: m[-1][1]=a+b-m[-1][0]
        else: m.append([a,b])
    for a,b in m:
        k=0
        while k<b: x=v.d.read((a+k)*SS,min(2048,b-k)*SS); (x.count(0)!=len(x)) and put(base+a+k,x); k+=2048
        C.append((base+a,b))
    struct.pack_into('<I',primary,28,base); put(base,primary)
    struct.pack_into('<I',backup,28,base); put(base+ln-1,backup); C.append((base+ln-1,1))
ntfs('hybrid/main.ntfs',MAIN,ML); ntfs('data81.ntfs',DATA,DL); f.close()
C.sort(key=lambda x:(x[0]==0,x[0]))              # primary GPT is written last
A=[(0,34),(2048,512),(3072,512),(EFI,EL),(MAIN,ML),(DATA,DL),(D-33,33)]
assert all(any(a<=s and s+k<=a+b for a,b in A) for s,k in C)
with open('flash/rawprogram0.xml','w') as x:
    x.write('<?xml version="1.0" ?>\n<data>\n')
    for i,(s,k) in enumerate(C): x.write(f'<program SECTOR_SIZE_IN_BYTES="512" file_sector_offset="{s}" filename="wp81mi4.img" label="wp81_{i}" num_partition_sectors="{k}" physical_partition_number="0" size_in_KB="{k/2}" sparse="false" start_byte_hex="{hex(s*512)}" start_sector="{s}"/>\n')
    x.write('</data>\n')
print('segments',len(C),'MB to write',sum(k for _,k in C)//2048)
