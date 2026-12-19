#!/usr/bin/env python3
"""p3ntax_vcard.py — M19: the host-side virtual SD card.

The firmware's storage stack (file-system object 0x106c0ddc, FAT volume 0x106be640, FAT library 0x106dxxxx with
per-drive disk callbacks 0x106be4d6/0x106be580) runs unchanged; the host stands in for the physical card at the
MEDIA-SERVICE boundary (registry id 0xb0: the object the card-mount module registers once the SD host controller
has identified a card).  The firmware reads sectors through that object's interface at +4:
    +0x58 ready(name)            -> nonzero           (0x106c2a48 / 0x106bf290 / 0x106bf49c)
    +0x18 present()              -> nonzero           (FS mount 0x106c1938, volume mount 0x106bf2ee, read retry)
    +0x48 read(lba, count, buf)  -> nonzero = ok      (volume probe 0x106bf31e, FAT disk read 0x106bf222)
    +0x78 error_code()           -> 5/9/other         (only when present() fails)
    +0x14 (field) media class    -> < 0x04040000 selects the FAT volume driver (fs+0xc) in 0x106c195e
Every other slot of the object traps (the run stops and names the slot).  The card content is a FAT16 image
built on the host from a directory of files; sector reads are served from that image, writes are refused.
"""
import os, struct, functools, time

SECTOR = 512
TRAP_BASE = 0x0ffe0000        # non-ROM, non-RAM addresses; calls to them are intercepted by cpu.stubs


def to_83(name):
    base, _, ext = name.upper().partition('.')
    return base[:8].ljust(8).encode('ascii') + ext[:3].ljust(3).encode('ascii')


def build_fat16_image(files, total_sectors=16384, sectors_per_cluster=1, reserved=1, root_entries=512,
                      label=b"P3NTAX     ", date=(2026, 10, 26)):
    """A superfloppy (boot sector at LBA 0) FAT16 volume holding `files` ({name: bytes}) in the root directory."""
    nfats = 2; root_sectors = root_entries * 32 // SECTOR
    clusters_max = (total_sectors - reserved - root_sectors) // sectors_per_cluster
    fat_sectors = ((clusters_max + 2) * 2 + SECTOR - 1) // SECTOR
    data_start = reserved + nfats * fat_sectors + root_sectors
    n_clusters = (total_sectors - data_start) // sectors_per_cluster
    assert 4085 <= n_clusters < 65525, n_clusters
    img = bytearray(total_sectors * SECTOR)
    bs = bytearray(SECTOR)
    bs[0:3] = b'\xEB\x3C\x90'; bs[3:11] = b'MSDOS5.0'
    struct.pack_into('<HBHBHHBHHHII', bs, 11, SECTOR, sectors_per_cluster, reserved, nfats, root_entries,
                     total_sectors if total_sectors < 65536 else 0, 0xF8, fat_sectors, 63, 255, 0,
                     0 if total_sectors < 65536 else total_sectors)
    bs[36] = 0x80; bs[37] = 0; bs[38] = 0x29; struct.pack_into('<I', bs, 39, 0x50334e54); bs[43:54] = label; bs[54:62] = b'FAT16   '
    bs[510] = 0x55; bs[511] = 0xAA
    img[0:SECTOR] = bs
    fat = bytearray(fat_sectors * SECTOR); fat[0:4] = b'\xF8\xFF\xFF\xFF'
    root = bytearray(root_entries * 32)
    root[0:11] = label; root[11] = 0x08
    y, m, d = date; fdate = ((y - 1980) << 9) | (m << 5) | d; ftime = 12 << 11
    cluster_bytes = SECTOR * sectors_per_cluster
    next_cluster, ent, layout = 2, 1, {}
    for name, data in files.items():
        nclus = (len(data) + cluster_bytes - 1) // cluster_bytes
        first = next_cluster if nclus else 0
        for k in range(nclus):
            c = next_cluster + k
            struct.pack_into('<H', fat, c * 2, c + 1 if k < nclus - 1 else 0xFFFF)
            off = (data_start + (c - 2) * sectors_per_cluster) * SECTOR
            chunk = data[k * cluster_bytes:(k + 1) * cluster_bytes]
            img[off:off + len(chunk)] = chunk
        next_cluster += nclus
        e = ent * 32; ent += 1
        root[e:e + 11] = to_83(name); root[e + 11] = 0x20
        struct.pack_into('<HHHHHHHI', root, e + 14, ftime, fdate, fdate, 0, ftime, fdate, first, len(data))
        layout[name] = {'first_cluster': first, 'clusters': nclus, 'size': len(data),
                        'lba': data_start + (first - 2) * sectors_per_cluster if nclus else None}
    for k in range(nfats):
        o = (reserved + k * fat_sectors) * SECTOR; img[o:o + len(fat)] = fat
    o = (reserved + nfats * fat_sectors) * SECTOR; img[o:o + len(root)] = root
    geometry = {'total_sectors': total_sectors, 'sectors_per_cluster': sectors_per_cluster, 'reserved': reserved,
                'fat_sectors': fat_sectors, 'root_entries': root_entries, 'root_lba': reserved + nfats * fat_sectors,
                'data_start_lba': data_start, 'clusters': n_clusters, 'files': layout}
    return bytes(img), geometry


class CardTrap(Exception):
    def __init__(self, iface, off, regs):
        super().__init__(f"virtual card: unimplemented slot iface{iface}+{off:#x} r4..r7={[hex(x) for x in regs[4:8]]}")
        self.iface, self.off, self.regs = iface, off, regs


class VirtualCard:
    """The media-service object (id 0xb0) backed by a FAT16 image built from `root` (a host directory).
    Three interface pointers (+0,+4,+8), each a vtable of NSLOT {adjustor 0, fn=trap} entries."""
    NSLOT = 48
    def __init__(self, h, root, ifaces=3, readonly=True):
        self.h, self.root, self.calls, self.impl, self.readonly = h, root, [], {}, readonly
        files = {n: open(os.path.join(root, n), 'rb').read() for n in sorted(os.listdir(root)) if os.path.isfile(os.path.join(root, n))}
        self.image, self.geometry = build_fat16_image(files)
        self.reads, self.writes_refused = [], []
        self.obj = self._alloc(0x40)
        self.vts = []
        for i in range(ifaces):
            vt = self._alloc(8 * self.NSLOT)
            for s in range(self.NSLOT):
                trap = TRAP_BASE + 0x1000 * i + 8 * s
                h.wr(vt + 8 * s, 2, 0); h.wr(vt + 8 * s + 4, 4, trap)
                h.cpu.stubs[trap] = functools.partial(self._trap, i, 8 * s)
            h.wr(self.obj + 4 * i, 4, vt); self.vts.append(vt)
        h.wr(self.obj + 0x14, 4, 0)                 # media class word read by the FS mount (0x106c1956)
        self.impl[(1, 0x58)] = self._ready
        self.impl[(1, 0x18)] = self._present
        self.impl[(1, 0x48)] = self._read
        self.impl[(1, 0x78)] = self._error_code
        self.impl[(2, 0x18)] = self._attach
    def _alloc(self, n):
        p = self.h.heap[0]; self.h.heap[0] += (n + 0xf) & ~0xf
        for k in range(n): self.h.cpu.mem.ov[p + k] = 0
        return p
    def _trap(self, iface, off, cpu):
        regs = [cpu.r[k] for k in range(16)]
        f = self.impl.get((iface, off))
        rec = {'iface': iface, 'slot': off, 'args': regs[4:8], 'caller': cpu.rp, 'impl': f.__name__ if f else None}
        self.calls.append(rec)
        if f is None: raise CardTrap(iface, off, regs)
        rec['ret'] = f(cpu, regs); return rec['ret']
    # ---- slot implementations ----
    def _attach(self, cpu, regs): return 1          # storage init 0x106c1dd0: iface+8 slot 0x18(drive table, 0); result unused
    def _ready(self, cpu, regs): return 1           # +0x58 ready(name)
    def _present(self, cpu, regs): return 1         # +0x18 present()
    def _error_code(self, cpu, regs): return 0      # +0x78 (only consulted when present() fails)
    def _read(self, cpu, regs):                     # +0x48 read(lba, count, buf)
        lba, count, buf = regs[5], regs[6], regs[7]
        self.reads.append((lba, count, buf, cpu.rp))
        if lba + count > self.geometry['total_sectors']: return 0
        data = self.image[lba * SECTOR:(lba + count) * SECTOR]
        for k, v in enumerate(data): cpu.mem.ov[buf + k] = v
        return 1
    def summary(self):
        return {'image_sectors': self.geometry['total_sectors'], 'files': self.geometry['files'],
                'sector_reads': len(self.reads), 'lbas_read': sorted(set(l for l, c, b, r in self.reads)),
                'slots_called': sorted(set((c['iface'], c['slot']) for c in self.calls))}
