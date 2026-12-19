"""p3ntax_m39.py — M39: a card in the emulated camera (item 1), the session's screens (item 2), key naming (item 4).
The host registers M19's virtual card (p3ntax_vcard.VirtualCard: a FAT16 image served through the media-service object, id 0xb0)
BEFORE the boot task (p3ntax_m21 pre-boot hook, after the 40 init routines), with the firmware's own registry wrapper 0x101f3daa
(RECONSTRUCTED host step: in the camera the card-mount module 0x104a5018 registers that object after the SD host controller has
identified a card).  Everything after it is firmware: the storage init 0x106c1d32 finds and attaches the object, task 5's mount
reads the boot sector, both FATs and the root directory, the power-on shows the guide display, the firmware-created UI session
(M38) says "No image" instead of "No card in the camera".
Findings (K5II_M39_REPORT.md, investigation §25): sector buffers come in the uncached window 0x80000000.. (copy at +0x40000000);
media slots: +0x18 present, +0x48 and +0x40 read(lba, count, buf), +0x58 ready, +0x60/+0x68 status (0 = ok), +0x90 prepare
(1 = proceed), +0x30 and +0x80 UNKNOWN (answered 0); an 8 MB card gives "Memory card full"; key 0x07 = MENU (playback menu
presented via display-manager mode 0x30012); keys 0x00/0x01/0x05 wake the shooting display (mode 0x3000d) and the status screen
is presented with the camera's own remaining-shots count; the session's own "No image" compose is never applied by itself.
Run: P3NTAX_CARD_DIR=virtual_card_clean P3NTAX_AUTO_OFF_OFF=1 P3NTAX_PHASE_BUDGET=32000000 P3NTAX_UI_REQUEST_VALUE=0x3001e P3NTAX_TAG=_m39g python3 p3ntax_m39.py
Keys: add P3NTAX_PHASE_BUDGET=40000000 P3NTAX_KEY_SCRIPT="50000000:0x07;63000000:idle" P3NTAX_TAG=_m39k07
Card: P3NTAX_CARD_DIR (files for the root directory; default virtual_card/ = M19's script card), P3NTAX_CARD_SECTORS (2000000),
P3NTAX_CARD_SPC (32); P3NTAX_NO_CARD=1 disables the step."""
import os, json, collections, pathlib
import p3ntax_m21 as R
import p3ntax_m38 as M38
from p3ntax_m26 import WATCH, CALLS, EXTRA, ACTIONS, LIMIT, COUNTS
from p3ntax_m28 import _safe
import p3ntax_vcard as V

HERE = pathlib.Path(__file__).resolve().parent
STORAGE_INIT = 0x106c1d32      # M19: drive table, FS object, wiring (looks service 0xb0 up; calls its attach slot)
REGISTER = 0x101f3daa          # (obj, id) -> registry 0x101f3f40(reg, id, obj)
LOOKUP = 0x101f3f7a            # (reg, id) -> obj
REG = 0xc00094e8               # service-ID registry (256 x 12 bytes {used, id, obj})
MEDIA_ID = 0xb0
CARD_BASE = 0xc3ff0000         # private RAM window for the card object (outside the firmware's pools 0x80200000.., 0xc0900000..0xc2000000 and its statics 0xc04xxxxx)
ST = {'card': None, 'reg': None, 'traps': [], 'init_hits': 0}


class SparseImage:
    """a FAT16 volume held as {lba: 512-byte sector}; unlisted sectors read as zeros; slice reads/writes on byte offsets (sector-aligned)"""
    def __init__(self, sectors, total_sectors):
        self.sectors = dict(sectors); self.total = total_sectors
    def __len__(self): return self.total * V.SECTOR
    def __getitem__(self, sl):
        a, b = sl.start or 0, sl.stop if sl.stop is not None else len(self)
        out = bytearray()
        for lba in range(a // V.SECTOR, (b + V.SECTOR - 1) // V.SECTOR):
            out += self.sectors.get(lba, bytes(V.SECTOR))
        off = a - (a // V.SECTOR) * V.SECTOR; return bytes(out[off:off + (b - a)])
    def __setitem__(self, sl, data):
        a = sl.start or 0; data = bytes(data)
        for i in range(0, len(data), V.SECTOR):
            lba = (a + i) // V.SECTOR; cur = bytearray(self.sectors.get(lba, bytes(V.SECTOR))); o = (a + i) % V.SECTOR
            chunk = data[i:i + V.SECTOR - o]; cur[o:o + len(chunk)] = chunk; self.sectors[lba] = bytes(cur)


def build_sparse_fat16(files, total_sectors, sectors_per_cluster, root_entries=512, label=b"P3NTAX     "):
    """the layout of p3ntax_vcard.build_fat16_image (superfloppy FAT16: boot sector, 2 FATs, root directory, data) as a sparse image"""
    import struct
    reserved = 1; nfats = 2; root_sectors = root_entries * 32 // V.SECTOR
    clusters_max = (total_sectors - reserved - root_sectors) // sectors_per_cluster
    fat_sectors = ((clusters_max + 2) * 2 + V.SECTOR - 1) // V.SECTOR
    data_start = reserved + nfats * fat_sectors + root_sectors
    bs = bytearray(V.SECTOR); bs[0:3] = b'\xEB\x3C\x90'; bs[3:11] = b'MSWIN4.1'
    struct.pack_into('<HBHBHHBHHHII', bs, 11, V.SECTOR, sectors_per_cluster, reserved, nfats, root_entries, total_sectors if total_sectors < 65536 else 0, 0xF8, fat_sectors, 63, 255, 0, total_sectors if total_sectors >= 65536 else 0)
    bs[36] = 0x80; bs[38] = 0x29; struct.pack_into('<I', bs, 39, 0x50334e54); bs[43:54] = label; bs[54:62] = b'FAT16   '; bs[510] = 0x55; bs[511] = 0xAA
    need = 2 + sum(max(1, (len(d) + sectors_per_cluster * V.SECTOR - 1) // (sectors_per_cluster * V.SECTOR)) for d in files.values()) + 2 * sum(1 for n in files if '/' in n) + 8
    fat = bytearray(max(V.SECTOR * 2, ((2 * need + V.SECTOR - 1) // V.SECTOR + 1) * V.SECTOR)); fat[0:4] = b'\xF8\xFF\xFF\xFF'          # the FAT sectors actually used (entries 0, 1 and the chains); M56: sized for the footage set
    root = bytearray(root_entries * 32); root[0:11] = label; root[11] = 0x08
    sectors = {0: bytes(bs)}; next_cluster = 2; e = 32; geometry_files = {}
    # M56: subdirectories — a key with '/' is placed under its directories (each directory = one cluster chain of 32-byte entries, '.' and '..' first);
    # directories are allocated before their files so the DCIM/xxx tree of a real card can be served (the footage set)
    dirs = {}                                                        # path -> {'cluster': c, 'buf': bytearray, 'e': offset}
    def _dir_entry(buf, off, name83, attr, first, size):
        buf[off:off + 11] = name83; buf[off + 11] = attr
        struct.pack_into('<HHHHHHHI', buf, off + 14, 0, 0x5B5A, 0x5B5A, 0, 0, 0x5B5A, first, size)
    def _mkdir(path):
        if path in dirs: return dirs[path]
        parent = path.rsplit('/', 1)[0] if '/' in path else ''
        pd = _mkdir(parent) if parent else None
        nonlocal_c = _alloc(1)
        buf = bytearray(sectors_per_cluster * V.SECTOR)
        _dir_entry(buf, 0, b'.          ', 0x10, nonlocal_c, 0); _dir_entry(buf, 32, b'..         ', 0x10, pd['cluster'] if pd else 0, 0)
        d = {'cluster': nonlocal_c, 'buf': buf, 'e': 64}; dirs[path] = d
        nm = V.to_83(path.rsplit('/', 1)[-1])
        if pd is None:
            nonlocal e
            _dir_entry(root, e, nm, 0x10, nonlocal_c, 0); e += 32
        else:
            _dir_entry(pd['buf'], pd['e'], nm, 0x10, nonlocal_c, 0); pd['e'] += 32
        return d
    def _alloc(n):
        nonlocal next_cluster
        first = next_cluster
        for c in range(first, first + n):
            nxt = 0xFFFF if c == first + n - 1 else c + 1
            if 2 * c + 1 < len(fat): struct.pack_into('<H', fat, 2 * c, nxt)
        next_cluster += n; return first
    for name in list(files):
        if '/' in name: _mkdir(name.rsplit('/', 1)[0])
    for name, data in files.items():
        if '/' in name:
            d = dirs[name.rsplit('/', 1)[0]]; n = max(1, (len(data) + sectors_per_cluster * V.SECTOR - 1) // (sectors_per_cluster * V.SECTOR)); first = _alloc(n)
            _dir_entry(d['buf'], d['e'], V.to_83(name.rsplit('/', 1)[-1]), 0x20, first, len(data)); d['e'] += 32
            lba0 = data_start + (first - 2) * sectors_per_cluster
            for i in range(0, len(data), V.SECTOR): sectors[lba0 + i // V.SECTOR] = bytes(data[i:i + V.SECTOR].ljust(V.SECTOR, b'\0'))
            geometry_files[name] = {'first_cluster': first, 'clusters': n, 'size': len(data), 'lba': lba0}
            continue
        n = max(1, (len(data) + sectors_per_cluster * V.SECTOR - 1) // (sectors_per_cluster * V.SECTOR)); first = next_cluster
        for c in range(first, first + n):
            nxt = 0xFFFF if c == first + n - 1 else c + 1
            if 2 * c + 1 < len(fat): struct.pack_into('<H', fat, 2 * c, nxt)
        root[e:e + 11] = V.to_83(name); root[e + 11] = 0x20
        struct.pack_into('<HHHHHHHI', root, e + 14, 0, 0x5B5A, 0x5B5A, 0, 0, 0x5B5A, first, len(data)); e += 32
        lba0 = data_start + (first - 2) * sectors_per_cluster
        for i in range(0, len(data), V.SECTOR): sectors[lba0 + i // V.SECTOR] = bytes(data[i:i + V.SECTOR].ljust(V.SECTOR, b'\0'))
        geometry_files[name] = {'first_cluster': first, 'clusters': n, 'size': len(data), 'lba': lba0}; next_cluster += n
    for path, d in dirs.items():
        lba0 = data_start + (d['cluster'] - 2) * sectors_per_cluster
        for i in range(sectors_per_cluster): sectors[lba0 + i] = bytes(d['buf'][i * V.SECTOR:(i + 1) * V.SECTOR])
        geometry_files[path + '/'] = {'first_cluster': d['cluster'], 'clusters': 1, 'size': 0, 'lba': lba0, 'entries': (d['e'] - 64) // 32}
    fat_sectors_used = (2 * next_cluster + V.SECTOR - 1) // V.SECTOR + 1
    for k in range(nfats):
        for i in range(min(len(fat) // V.SECTOR, max(2, fat_sectors_used))): sectors[reserved + k * fat_sectors + i] = bytes(fat[i * V.SECTOR:(i + 1) * V.SECTOR])
    for i in range(root_sectors): sectors[reserved + nfats * fat_sectors + i] = bytes(root[i * V.SECTOR:(i + 1) * V.SECTOR])
    geometry = {'total_sectors': total_sectors, 'sectors_per_cluster': sectors_per_cluster, 'fat_sectors': fat_sectors, 'root_entries': root_entries, 'root_lba': reserved + nfats * fat_sectors, 'data_start': data_start, 'clusters': clusters_max, 'files': geometry_files}
    return SparseImage(sectors, total_sectors), geometry


class RtosVirtualCard(V.VirtualCard):
    """M19's card object placed in a private RAM window (the M19 host heap 0xc0400000 lies inside the firmware's statics)"""
    def _alloc(self, n):
        p = self._bump; self._bump += (n + 0xf) & ~0xf
        for k in range(n): self.h.cpu.mem.ov[p + k] = 0
        return p
    @staticmethod
    def _ram(a):                      # M33 alias: the firmware hands buffers in the uncached window 0x80000000.. (fr_emu.Mem.ALIAS_80 maps it to +0x40000000)
        return a + 0x40000000 if 0x80000000 <= a < 0x90000000 else a
    def _read(self, cpu, regs):       # +0x48 read(lba, count, buf) -> 1 = ok
        lba, count, buf = regs[5], regs[6], regs[7]
        self.reads.append((lba, count, buf, cpu.rp))
        if lba + count > self.geometry['total_sectors']: return 0
        data = self.image[lba * V.SECTOR:(lba + count) * V.SECTOR]; dst = self._ram(buf)
        for k, v in enumerate(data): cpu.mem.ov[dst + k] = v
        return 1
    def __init__(self, h, root):
        self._bump = CARD_BASE
        super().__init__(h, root)
        nsec = int(os.environ.get('P3NTAX_CARD_SECTORS', '2000000'), 0); spc = int(os.environ.get('P3NTAX_CARD_SPC', '32'), 0)
        files = {}
        for dp, dn, fn in os.walk(root):                                 # M56: the directory tree (DCIM/xxx of a real card)
            rel = os.path.relpath(dp, root).replace(os.sep, '/'); dn[:] = sorted(x for x in dn if not x.startswith('.'))
            for n in sorted(fn):
                if n.startswith('.'): continue
                files[(rel + '/' if rel != '.' else '') + n] = open(os.path.join(dp, n), 'rb').read()
        self.image, self.geometry = build_sparse_fat16(files, nsec, spc)      # a realistically sized card (default ≈ 1 GB, 32 sectors per cluster), sparse and writable
        self.impl[(1, 0x60)] = lambda cpu, regs: 0              # volume driver 0x106bf0e2 / FS 0x106c1b6e: a status query, 0 = no error (RECONSTRUCTED from the call sites: nonzero aborts)
        self.impl[(1, 0x68)] = lambda cpu, regs: 0              # same path, second query, 0 = no error
        self.impl[(1, 0x90)] = lambda cpu, regs: 1
        self.impl[(1, 0x40)] = self._read
        self.impl[(1, 0x30)] = lambda cpu, regs: 1              # M40: FS wrapper 0x106c1aae(name, -1, 0) from task 5's reset handler 0x10592dfe, whose return is discarded (EXECUTED: 'ldi:8 #1,r4; ret' follows the call) — a reset/notify slot
        if __import__('os').environ.get('P3NTAX_CARD_SLOT28'):    # M51: the power-off call (0x1055e1d4; args card, 0, 1, buffer): observed, buffer dumped, answered 1 (RECONSTRUCTED success; semantics UNKNOWN)
            def slot28(cpu, regs):
                buf = cpu.r[7]; data = bytes((self.h.rd(self._ram(buf) + i, 1) or 0) for i in range(512)) if buf else b''
                ST.setdefault('slot28', []).append({'t': getattr(self.h, '_kernel', None).t if getattr(self.h, '_kernel', None) else -1, 'args': [hex(cpu.r[k]) for k in range(4, 8)], 'caller': hex(cpu.rp), 'buf_hex': data[:64].hex(), 'buf_nonzero': sum(1 for b in data if b)})
                return 1
            self.impl[(1, 0x28)] = slot28
        self.impl[(1, 0x80)] = lambda cpu, regs: 1              # M40: listener registration from the card monitor 0x105f2702 (callback 0x8023e2b4, 1): nonzero = accepted (INFERRED; no card events are generated here)                       # the volume driver's second read entry point (0x106bf0e2 after the prepare slot: lba, count, buf — same contract as 0x48; EXECUTED args 0x81, 1, buf)              # same path: prepare/lock before the transfer, nonzero = proceed (the read is then issued through a function pointer)
    def _trap(self, iface, off, cpu):
        try: return super()._trap(iface, off, cpu)
        except V.CardTrap as e:
            ST['traps'].append({'iface': iface, 'slot': off, 'caller': hex(cpu.rp), 'args': [hex(cpu.r[k]) for k in range(4, 8)]})
            return 0           # an unimplemented slot answers 0 and is recorded (the run goes on; M19 stopped the run)


def setup_m39(ctx):
    M38.setup_m38(ctx)
    h, k = ctx['h'], ctx['k']
    if os.environ.get('P3NTAX_NO_CARD'): return
    root = os.environ.get('P3NTAX_CARD_DIR', str(HERE / 'virtual_card'))
    def a_init(cpu, h_, k_): ST['init_hits'] += 1
    ACTIONS[STORAGE_INIT] = a_init
    def pre_boot(h_, host):
        card = RtosVirtualCard(h_, root); ST['card'] = card
        st, insns, r4 = h_.call(REGISTER, r4=card.obj, r5=MEDIA_ID)
        found = h_.call(LOOKUP, r4=REG, r5=MEDIA_ID)[2]
        ST['reg'] = {'status': st, 'insns': insns, 'r4': r4, 'found': found, 'obj': card.obj, 'image_sectors': card.geometry['total_sectors'], 'files': card.geometry['files']}
        host('virtual card as media service 0xb0', 'RECONSTRUCTED host step (p3ntax_vcard: FAT16 image served through the media-service object; registered with the firmware wrapper 0x101f3daa before the boot task, where the card-mount module 0x104a5018 would register it after SD identification)', str(ST['reg']))
        ctx['say']('m39: virtual card registered as media service 0xb0', ST['reg'])
    h.pre_boot = pre_boot


def phase_m39(ctx, budget=20_000_000):
    res = M38.phase_m38(ctx, budget)
    m = {'label': 'M39 item 1: virtual card as media service 0xb0'}
    try:
        m['registration'] = ST['reg']; m['storage_init_hits'] = ST['init_hits']
        c = ST['card']
        if c is not None:
            m['card'] = c.summary(); m['card_calls'] = collections.Counter((x['iface'], hex(x['slot']), hex(x['caller'])) for x in c.calls).most_common(40)
            m['card_calls_total'] = len(c.calls); m['card_traps'] = ST['traps'][:40]; m['card_traps_total'] = len(ST['traps'])
            m['slot28'] = ST.get('slot28', [])[:8]
            m['card_read_timeline'] = [(l, n, hex(b), hex(rp)) for l, n, b, rp in c.reads[:60]]
    except Exception as e:
        m['report_error'] = repr(e)
    res['m39'] = m
    return res


def main():
    for kk, v in (('P3NTAX_SKIP_STEP2', '1'), ('P3NTAX_MARKERS', '1'), ('P3NTAX_DEVICE_GO', '1'), ('P3NTAX_NO_KEYS', '1'), ('P3NTAX_NO_SESSION', '1'), ('P3NTAX_NO_GO', '1'), ('P3NTAX_SWITCH_PERIOD_MS', '500'), ('P3NTAX_2D_MODEL', '1'), ('P3NTAX_UNIT_COPY', '1'), ('P3NTAX_RAM_ALIAS', '1')):
        os.environ.setdefault(kk, v)
    tag = os.environ.get('P3NTAX_TAG', '_m39')
    budget = int(os.environ.get('P3NTAX_PHASE_BUDGET', '20000000'))
    s, k, h, lcd, rec = R.run_m21(tag=tag, experiment=(lambda ctx: phase_m39(ctx, budget=budget)), pre_hook=setup_m39)
    m = s.get('m26', {}).get('m39', {})
    print(json.dumps(R._hx(m), indent=1, default=str)[:40000])


if __name__ == '__main__': main()
