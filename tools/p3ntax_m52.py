"""p3ntax_m52.py — M52: (1) the boot-time settings reset's condition (who calls the ROM-default copy `0x104895bc` through the
settings-store class vtable `0x1077a2e0`), the power-on cause and the emulated power cycle, (2) the 0x46 report's dial fields,
(3) the sub-CPU's real replies.  On top of p3ntax_m50 (observe-only: every hook records registers / stack words, writes nothing).
Knobs: P3NTAX_M52_STACK=<n> stack words per record (default 24)."""
import os, json
import p3ntax_m21 as R
import p3ntax_m50 as M50
from p3ntax_m26 import ACTIONS
from p3ntax_m28 import _safe

ST = {'slots': [], 'ctor': [], 'mgr': [], 'vcalls': [], 'blocks': []}
BLOCK = 0xc0455108; RECORD = 0xc0454f88
# the backup store (item 1): 72 settings items load from the flash sector 0x10070000 (marker 0xa55a5aa5 per item) else from ROM defaults 0x10008000..;
# the save chain: 0x1048bd6e save-all / 0x1048c82c save-one -> 0x10483078 begin (sector -> staging RAM 0xc003cf20) -> 0x10483148 write item -> 0x104830a8 end (0x10483240 commit)
SAVE_CHAIN = {0x1048bd6e: 'save-all', 0x1048c82c: 'save-one', 0x10483078: 'begin', 0x10483148: 'write-item', 0x104830a8: 'end', 0x10483240: 'commit', 0x104831f6: 'load-sector', 0x105ec486: 'controller store-ops', 0x105d1e96: 'power-manager store-op'}
BACKUP = (0x10070000, 0x10080000); STAGING = (0xc003cf20, 0xc003cf20 + 0x10000)                     # the unpacked 0x46 block and the input task's switch record (M50/M51)
# the settings manager's init (0x1048b25e): three stores at manager+0x8/+0xc/+0x10, each: slot +0x10 (validity) -> slot +0x38 (load) & flag, else slot +0x30 (fallback) — STATIC
MGR_STEPS = {0x1048b41a: 'store +0x8', 0x1048b562: 'store +0xc', 0x1048b730: 'store +0x10'}
MGR_RANGES = ((0x1048b41a, 0x1048b478), (0x1048b562, 0x1048b5c0), (0x1048b730, 0x1048b780), (0x1048bb36, 0x1048bc72))   # + the 79-item loop (items via 0x1048b8b0)
# the settings-store class: ctor 0x1048955a stores vtable 0x1077a2e0; its slots (8-byte entries at 0x1077a2ec..) — STATIC (atlas: no direct call site to 0x104895bc)
SLOTS = {0x1048958e: 'validity(ROM 0x10004000)', 0x104880a6: 'ret0', 0x104880aa: 'nop', 0x104880ac: 'ret-1', 0x104895a2: 'copy ROM 0x10008a80 -> master',
         0x104895bc: 'copy ROM 0x10004000 -> master', 0x104895d6: 'master addr', 0x104895de: 'ROM 0x10004000 addr', 0x104895e6: 'const 0xcca',
         0x104898ae: 'helper 0x10488f4c(master)', 0x104898c2: 'helper 0x10489236(master)'}
HELPERS = (0x10488f4c, 0x10489236, 0x104884f0, 0x10488084, 0x104880b2)   # 0x104886d0 (per-id defaults, 689 calls) is watched by m49/m51 already

def setup_m52(ctx):
    M50.setup_m50(ctx)
    h, k = ctx['h'], ctx['k']
    NW = int(os.environ.get('P3NTAX_M52_STACK', '24'))
    def rec(kind):
        def act(cpu, h_, k_):
            if len(ST['slots']) < 400:
                sp = cpu.r[15]; words = [_safe(h_, sp + 4 * i) or 0 for i in range(NW)]
                ST['slots'].append((k_.t, k_.current.id if k_.current else None, kind, cpu.pc, cpu.rp, cpu.r[4], cpu.r[5], cpu.r[6], words))
        return act
    for pc, name in SLOTS.items(): M50.M49.M48._chain(pc, rec('slot ' + name))
    for pc in HELPERS: M50.M49.M48._chain(pc, rec(f'helper {pc:#x}'))
    def mgr(cpu, h_, k_):                                      # the manager object and its three store objects (+0x8/+0xc/+0x10) with their vtables
        if len(ST['mgr']) < 12:
            m = cpu.r[4]; stores = [(_safe(h_, m + o) or 0) for o in (8, 0xc, 0x10)]
            ST['mgr'].append((k_.t, k_.current.id if k_.current else None, cpu.pc, m, stores, [(_safe(h_, st_) or 0) for st_ in stores]))
    for pc in MGR_STEPS: M50.M49.M48._chain(pc, mgr)
    from fr_subset import decode as _dec
    rom = h.cpu.mem.rom
    for lo, hi in MGR_RANGES:                                  # every indirect call inside the three init steps: record the target (the store's virtual slot)
        p = lo
        while p < hi:
            n, txt = _dec(rom, p - 0x10000000)
            if txt.startswith('call') and '@r12' in txt:
                def vc(cpu, h_, k_, _pc=p):
                    if len(ST['vcalls']) < 400: ST['vcalls'].append((k_.t, k_.current.id if k_.current else None, _pc, cpu.r[12], cpu.r[4]))
                M50.M49.M48._chain(p, vc)
            p += n
    def sc(cpu, h_, k_):                                       # save-chain entries: caller, arguments (r4..r7)
        if len(ST.setdefault('save_chain', [])) < 300: ST['save_chain'].append((k_.t, k_.current.id if k_.current else None, SAVE_CHAIN.get(cpu.pc, hex(cpu.pc)), cpu.rp, cpu.r[4], cpu.r[5], cpu.r[6], cpu.r[7]))
    for pc in SAVE_CHAIN: M50.M49.M48._chain(pc, sc)
    owr = h.cpu.mem.wr                                         # READ-ONLY observer: writes into the ROM address space (a flash program attempt lands in the emulator's overlay) and into the staging buffer
    BLK_ON = bool(os.environ.get('P3NTAX_M52_BLOCKS'))
    def wr(a, sz, v):
        if BLK_ON and BLOCK <= a < BLOCK + 0x60 and len(ST.setdefault('blkwr', [])) < 6000:
            ST['blkwr'].append((k.t, h.cpu.pc, a - BLOCK, sz, v))
        if (0x10000000 <= a < 0x10800000 or STAGING[0] <= a < STAGING[1]) and not (0x100f0000 <= h.cpu.pc < 0x10100000) and not M50.M49.ST.get('host_writing') and len(ST.setdefault('romwr', [])) < 4000:   # boot-ROM (crt0) clears/copies are not firmware saves
            ST['romwr'].append((k.t, k.current.id if k.current else None, h.cpu.pc, a, sz, v))
        return owr(a, sz, v)
    h.cpu.mem.wr = wr
    fimg = os.environ.get('P3NTAX_M52_FLASH_IMAGE')             # item 1 power cycle: a master block (0x1994 bytes; file offset P3NTAX_M52_FLASH_IMAGE_OFF, default 0x20 = after the M51 header) placed in the EMULATED flash at 0x10004000 before the boot
    if fimg:
        data = open(fimg, 'rb').read(); off = int(os.environ.get('P3NTAX_M52_FLASH_IMAGE_OFF', '0x20'), 0); blkd = data[off:off + 0x1994]
        prev_pb = getattr(h, 'pre_boot', None)
        def pre_boot(hh, host):
            if prev_pb is not None: prev_pb(hh, host)
            M50.M49.ST['host_writing'] = True
            for i, b in enumerate(blkd): hh.wr(0x10004000 + i, 1, b)
            M50.M49.ST['host_writing'] = False
            host('settings sector image (emulated flash)', 'RECONSTRUCTED flash content: the 0x1994-byte master block written into the emulator\'s private ROM overlay at 0x10004000 (the firmware\'s settings sector) before the boot task; no physical write', f'{fimg} +{off:#x} ({len(blkd)} bytes, marker {blkd[:4].hex()})')
        h.pre_boot = pre_boot
    def blk(cpu, h_, k_):                                      # item 2: the unpacked 0x46 block (96 bytes) at every record-builder entry 0x104b7cee, with the record it produces later
        if os.environ.get('P3NTAX_M52_BLOCKS'):                 # M54: keep the LAST 300 entries (the first-60 cap of M52/M53 ended around 44 M, before any scripted report)
            ST['blocks'].append((k_.t, bytes((_safe(h_, BLOCK + i, 1) or 0) for i in range(0x60)).hex(), bytes((_safe(h_, RECORD + i, 1) or 0) for i in range(0x11)).hex()))
            if len(ST['blocks']) > 300: del ST['blocks'][:len(ST['blocks']) - 300]
    M50.M49.M48._chain(0x104b7cee, blk)
    def ctor(cpu, h_, k_):
        if len(ST['ctor']) < 40: ST['ctor'].append((k_.t, k_.current.id if k_.current else None, cpu.rp, cpu.r[4], cpu.r[5]))
    M50.M49.M48._chain(0x1048955a, ctor)

def phase_m52(ctx, budget=20_000_000):
    if callable(ctx.get('host')): ctx['host']('settings-store slot observer', 'records (no writes) every entry into the settings-store class slots / helpers with the caller address and 24 stack words', 'M52 item 1')
    res = M50.phase_m50(ctx, budget)
    m = {'label': 'M52: settings-store slots, power-on cause'}
    try:
        hh = ctx['h']
        m['master_bytes_0x460'] = bytes((_safe(hh, 0xc005a790 + 0x460 + i, 1) or 0) for i in range(0x20)).hex()   # id 0x50 (JPEG Quality) lives at +0x470
        m['objA_bytes_0x460'] = bytes((_safe(hh, 0xc0405fe0 + 0x460 + i, 1) or 0) for i in range(0x20)).hex()
        m['slots'] = [(t, task, kind, hex(pc), hex(rp), hex(r4), hex(r5), hex(r6), [hex(w) for w in words]) for t, task, kind, pc, rp, r4, r5, r6, words in ST['slots']]
        m['ctor'] = [(t, task, hex(rp), hex(r4), hex(r5)) for t, task, rp, r4, r5 in ST['ctor']]
        m['mgr'] = [(t, task, hex(pc), hex(mm), [hex(x) for x in stores], [hex(x) for x in vts]) for t, task, pc, mm, stores, vts in ST['mgr']]
        m['blocks'] = ST['blocks']
        m['blkwr'] = [(t, hex(pc), off, sz, v) for t, pc, off, sz, v in ST.get('blkwr', [])]
        m['save_chain'] = [(t, task, kind, hex(rp), hex(r4), hex(r5), hex(r6), hex(r7)) for t, task, kind, rp, r4, r5, r6, r7 in ST.get('save_chain', [])]
        rw = ST.get('romwr', []); m['romwr_n'] = len(rw); m['romwr'] = [(t, task, hex(pc), hex(a), sz, v) for t, task, pc, a, sz, v in rw[:400]]
        sw = ST.get('stgwr', []); m['stgwr_n'] = len(sw); m['stgwr_by_pc'] = {hex(pc): n for pc, n in __import__('collections').Counter(pc for _, _, pc, _, _, _ in sw).most_common(8)}
        import collections as _c; m['romwr_by_pc'] = {hex(pc): n for pc, n in _c.Counter(pc for _, _, pc, _, _, _ in rw).most_common(20)}
        m['romwr_ranges'] = {'rom': sum(1 for r in rw if 0x10000000 <= r[3] < 0x10800000), 'backup_sector': sum(1 for r in rw if BACKUP[0] <= r[3] < BACKUP[1]), 'staging': sum(1 for r in rw if STAGING[0] <= r[3] < STAGING[1])}
        import pathlib
        tr = pathlib.Path(__file__).resolve().parent / 'm21_traces'; tg = os.environ.get('P3NTAX_TAG', '_m52')
        (tr / f'm52_backup{tg}.bin').write_bytes(bytes((_safe(hh, BACKUP[0] + i, 1) or 0) for i in range(0x8000)))
        (tr / f'm52_sector0{tg}.bin').write_bytes(bytes((_safe(hh, 0x10000000 + i, 1) or 0) for i in range(0x10000)))   # the settings sector (0x10002000/0x10003000/0x10004000 live blocks, 0x10008000.. item defaults) as the emulated flash holds it at the end
        (tr / f'm52_staging{tg}.bin').write_bytes(bytes((_safe(hh, STAGING[0] + i, 1) or 0) for i in range(0x8000)))
        m['ramcode'] = {hex(a): bytes((_safe(hh, a + i, 1) or 0) for i in range(8)).hex() for a in (0xc0000776, 0xc0000794, 0xc00008f8, 0xc000094a)}   # RAM-resident flash primitives called by the commit 0x10483240
        m['backup_head'] = [hex(_safe(hh, BACKUP[0] + 4 * i) or 0) for i in range(8)]; m['staging_head'] = [hex(_safe(hh, STAGING[0] + 4 * i) or 0) for i in range(8)]
        m['vcalls'] = [(t, task, hex(pc), hex(tgt), hex(this)) for t, task, pc, tgt, this in ST['vcalls']]
        m['master_head'] = [hex(_safe(hh, 0xc005a790 + 4 * i) or 0) for i in range(8)]
    except Exception as e:
        m['report_error'] = repr(e)
    res['m52'] = m
    return res

def main():
    for kk, v in (('P3NTAX_SKIP_STEP2', '1'), ('P3NTAX_MARKERS', '1'), ('P3NTAX_DEVICE_GO', '1'), ('P3NTAX_NO_KEYS', '1'), ('P3NTAX_NO_SESSION', '1'), ('P3NTAX_NO_GO', '1'), ('P3NTAX_SWITCH_PERIOD_MS', '500'), ('P3NTAX_2D_MODEL', '1'), ('P3NTAX_UNIT_COPY', '1'), ('P3NTAX_RAM_ALIAS', '1'), ('P3NTAX_BLIT_CAP', '20000'), ('P3NTAX_CARD_DIR', 'virtual_card_clean')):
        os.environ.setdefault(kk, v)
    tag = os.environ.get('P3NTAX_TAG', '_m52')
    budget = int(os.environ.get('P3NTAX_PHASE_BUDGET', '20000000'))
    s, k, h, lcd, rec = R.run_m21(tag=tag, experiment=(lambda ctx: phase_m52(ctx, budget=budget)), pre_hook=setup_m52)
    m = s.get('m26', {}).get('m52', {})
    print(json.dumps(m, indent=1, default=str)[:30000])

if __name__ == '__main__': main()
