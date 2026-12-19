#!/usr/bin/env python3
"""p3ntax_script_tests.py — M19 tests: the ORIGINAL service-script path end to end.
Unit tests of the host models (U), prep/stack proofs (K), the positive path (P), provenance (F), negative controls (N).
Run from tools/:  python3 p3ntax_script_tests.py
"""
import os, sys, struct, tempfile, hashlib, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fr_emu, p3ntax_menu_show as M, p3ntax_ui_runtime as R, p3ntax_lcd as L, p3ntax_vcard as V, p3ntax_script as S

HERE = os.path.dirname(os.path.abspath(__file__)); CARD = os.path.join(HERE, "virtual_card")
PASS = FAIL = 0
def check(name, cond, detail=""):
    global PASS, FAIL
    cond = bool(cond); PASS += cond; FAIL += (not cond)
    print(f"  [{'PASS' if cond else 'FAIL'}] {name}" + (f"  -- {detail}" if detail and not cond else ""))
def card_with(script, name=None):
    d = tempfile.mkdtemp(prefix="p3ntax_card_")
    if script is not None: open(os.path.join(d, name or "00077680.536"), 'wb').write(script)
    return d


def u_fat16():
    print("U — FAT16 image builder (host):")
    data = b"[OPEN_DEBUG_MENU]\r\n"
    img, g = V.build_fat16_image({"00077680.536": data, "big.bin": bytes(range(256)) * 5})
    bs = img[:512]
    check("boot signature 0x55AA and FAT16 label", bs[510:512] == b"\x55\xAA" and bs[54:62] == b"FAT16   ")
    bps, spc, rsv, nf, re_, ts = struct.unpack_from('<HBHBHH', bs, 11)
    check("BPB: 512 B/sector, 2 FATs, 512 root entries, total sectors", (bps, nf, re_, ts) == (512, 2, 512, g['total_sectors']))
    check("cluster count in the FAT16 range", 4085 <= g['clusters'] < 65525)
    fat = img[g['reserved'] * 512:]
    check("FAT[0..1] media/EOC, file 1 chain = single EOC entry", fat[:4] == b"\xF8\xFF\xFF\xFF" and struct.unpack_from('<H', fat, 2 * 2)[0] == 0xFFFF)
    big = g['files']['big.bin']; chain = [struct.unpack_from('<H', fat, 2 * (big['first_cluster'] + k))[0] for k in range(big['clusters'])]
    check("multi-cluster chain links then EOC", chain[:-1] == list(range(big['first_cluster'] + 1, big['first_cluster'] + big['clusters'])) and chain[-1] == 0xFFFF)
    root = img[g['root_lba'] * 512:]
    e = root[32:64]
    check("root entry: 8.3 name, archive attr, first cluster, size", e[:11] == b"00077680536" and e[11] == 0x20 and struct.unpack_from('<H', e, 26)[0] == 2 and struct.unpack_from('<I', e, 28)[0] == len(data))
    check("file data at the computed LBA", img[g['files']['00077680.536']['lba'] * 512:][:len(data)] == data)
    check("second FAT is a copy of the first", img[(g['reserved'] + g['fat_sectors']) * 512:][:g['fat_sectors'] * 512] == img[g['reserved'] * 512:][:g['fat_sectors'] * 512])


def u_rtos():
    print("U — RTOS model (int #0x40 gate: flags + pools):")
    class CPU:   # minimal stand-in: registers, memory, rp, pc
        def __init__(s): s.r = [0] * 16; s.rp = 0; s.pc = 0; s.mem = fr_emu.Mem(b"")
    h = M.Harness(); m = S.RTOSModel(h); c = CPU()
    def call(entry, r4=0, r5=0, r6=0, r7=0):
        c.r[12], c.r[4], c.r[5], c.r[6], c.r[7] = entry, r4, r5, r6, r7; return m(c)
    c.mem.wr(0xc0500000, 4, 0x20000); c.mem.wr(0xc0500004, 4, 0)
    fid = call(0x100f98e8, 0xc0500000); fid2 = call(0x100f98e8, 0xc0500000)
    check("acre_flg returns distinct positive ids", fid == 1 and fid2 == 2)
    out = 0xc0500100
    check("wai_flg on a never-set flag -> foreign-ack (returns 0, pattern not written)", call(0x100fc2c4, fid, 1, 1, out) == 0 and c.mem.rd(out, 4) == 0 and m.foreign_acks)
    call(0x100fad28, fid, 1)
    check("set_flg then wai_flg (OR mode) satisfied: pattern written, E_OK", call(0x100fc2c4, fid, 1, 1, out) == 0 and c.mem.rd(out, 4) == 1)
    call(0x100f9f20, fid, 0xfffffffe)
    check("clr_flg then wai_flg on a flag executed code had set -> BLOCK", call(0x100fc2c4, fid, 1, 1, out) is fr_emu.BLOCK and m.blocked['flag'] == fid)
    m.strict_flags.add(fid2)
    check("strict flag (scheduler's own) blocks even if never set", call(0x100fc2c4, fid2, 1, 1, out) is fr_emu.BLOCK)
    call(0x100fad28, fid2, 3)
    check("AND-wait mode 0 needs all bits", call(0x100fc2c4, fid2, 3, 0, out) == 0 and c.mem.rd(out, 4) == 3)
    c.mem.wr(0xc0500200, 4, 0); c.mem.wr(0xc0500204, 4, 0x1000); c.mem.wr(0xc0500208, 4, 0x80300000); c.mem.wr(0xc050020c, 4, 0x14)
    mid = call(0x100f9a10, 0xc0500200)
    check("cre_mpl records the firmware's pool {size, base} and returns an id", mid == 1 and m.pools[mid]['base'] == 0x80300000 and m.pools[mid]['size'] == 0x1000)
    r = call(0x100fd83c, mid, 0x100, 0xc0500300); p1 = c.mem.rd(0xc0500300, 4)
    r2 = call(0x100fd83c, mid, 0x100, 0xc0500300); p2 = c.mem.rd(0xc0500300, 4)
    check("pget_mpl bump-allocates inside the pool's declared range", r == 0 and p1 == 0x80300000 and p2 == 0x80300100)
    check("pget_mpl beyond the pool size fails (E_xx, no block)", call(0x100fd83c, mid, 0x2000, 0xc0500300) != 0)
    check("unknown kernel entry -> 0 as in M14, recorded", call(0x12345678) == 0 and m.other)


def u_card():
    print("U — virtual card object:")
    h = M.Harness(); d = card_with(b"[OPEN_DEBUG_MENU]\r\n"); card = V.VirtualCard(h, d)
    class CPU:
        def __init__(s): s.r = [0] * 16; s.rp = 0x10000000; s.mem = h.cpu.mem
    c = CPU(); c.r[4:8] = [card.obj + 4, 0, 1, 0xc0600000]
    r = card._trap(1, 0x48, c)
    check("read(lba 0, 1, buf) copies the boot sector and returns ok", r == 1 and h.rd(0xc0600000 + 510, 2) == 0x55AA)
    c.r[5] = card.geometry['total_sectors']; c.r[6] = 1
    check("read beyond the image fails", card._trap(1, 0x48, c) == 0)
    try:
        card._trap(1, 0x50, c); trapped = False
    except V.CardTrap as e: trapped = True
    check("an unimplemented slot raises CardTrap (no silent stub)", trapped)
    check("vtable entries are {adjustor 0, trap fn} and the trap fns are registered as stubs", h.rd(card.vts[1] + 0x48, 2) == 0 and h.rd(card.vts[1] + 0x4c) in h.cpu.stubs)
    check("every call is recorded with slot, args, caller", card.calls and card.calls[-1]['slot'] == 0x50 and card.calls[-1]['caller'] == 0x10000000)


def k_stack(sr):
    print("K — the storage stack is brought up by firmware code:")
    st = {s['step'][:24]: s for s in sr.steps}
    h = sr.h
    reg = [s for s in sr.steps if s['step'].startswith('register')][0]
    check("service 0xb0 registered through the firmware wrapper and found by 0x101f3f7a", reg['status'] == 'halt' and reg['found'] == sr.card.obj)
    init = [s for s in sr.steps if 'init 0x1058f040' in s['step']][0]
    check("file-manager init halts, runs the storage init inside, firmware copies the FS object (0x1058f110)", init['status'] == 'halt' and init['storage_init_called'] and init['copied_by_firmware'])
    check("no host write was needed for the FS object", not any(s['status'] == 'host-write' for s in sr.steps))
    start = [s for s in sr.steps if 'start 0x1058f182' in s['step']][0]
    check("start phase halts and the FAT volume registers its disk callbacks (0x106de7bc from 0x106be764)", start['status'] == 'halt' and start['fat_register_calls'] == [0x106be764])
    mnt = [s for s in sr.steps if 'FS mount' in s['step']][0]
    check("FS mount halts, calls the FAT library mount (0x106dd602 from 0x106bf33e), fs status 0", mnt['status'] == 'halt' and mnt['ret'] == 1 and mnt['fat_lib_mount_calls'] == [0x106bf33e] and mnt['fs_status'] == 0)
    check("drive C object installed in the FS drive array = the firmware's FAT volume (fs+0xc)", mnt['drive_C_object'] and mnt['drive_C_object'] == h.rd(sr.fs + 0xc))
    check("mount read sector 0 only; card slots used: ready/present/read", mnt['sector_reads'] == 1 and set(mnt['card_slots']) == {(1, 0x18), (1, 0x48), (1, 0x58)})
    check("the manager's +8 object is a different volume (not the card FS)", mnt['mgr_plus8_is_fs'] is False)
    pools = sr.flags.pools
    check("pool table recorded via cre_mpl: 8 pools, main heap 0xc0980000, pool index 4 = 0x80300000", len(pools) == 8 and pools[2]['base'] == 0xc0980000 and pools[5]['base'] == 0x80300000)


def p_path(sr, out):
    print("P — the path, executed by firmware:")
    sh, tk, ev = out['show'], out['task'], out['event']
    check("SHOW mode 1 halts; service screen opened (flag +0xa9) and active", sh['status'] == 'halt' and sh['opened_flag'] == 1 and sh['active_screen'] == S.SVC_OBJ)
    check("script reader 0x1060f75a called from onOpen (0x1060f586)", sh['reader_called'] == [0x1060f586])
    check("the card served the file: FAT (lba 1), root dir (129) and the data cluster (161) were read", {129, 161} <= set(out['card']['lbas_read']))
    check("line reader called; cascade called from the '[...]' token site 0x1060f93e; strcmp used", sh['line_reader_calls'] >= 1 and sh['cascade_calls'] == [0x1060f93e] and sh['strcmp_calls'] >= 40)
    check("req[0x23] = 1 written by the cascade's OPEN_DEBUG_MENU branch (0x1061005c)", (0x1061005c, 0x23, 1) in sh['req_writes'])
    check("no other command byte set (only the ctor's req[0x25]=0xff)", all(i in (0x23, 0x25) for pc, i, v in sh['req_writes']))
    check("onOpen raised the screen's flag through 0x101f4e18 (site 0x1060f5a6), flag id = *(screen+0x74)", sh['flag_set_calls'] == [0x1060f5a6] and ('set_flg', sr.h.rd(S.SVC_OBJ + 0x74), 1, 0x101f4e22) in sh['flag_log'])
    check("task body: woke on the flag (wait satisfied), executor entered with (ctx, ctx+0x7d)", tk['executor_entries'] and tk['executor_entries'][0][2:] == (S.SVC_OBJ, S.SVC_OBJ + 0x7d))
    check("executor took the req[0x23] branch (0x1061111a) and called the Dev-menu open routine from 0x10611126", tk['branch_hits'] and tk['dev_open_calls'] == [0x10611126])
    check("child screen stored at ctx+0xac by 0x1060f750 = DevMenu1; done flag by 0x1060f758", tk['stored_child'] == M.DEV_OBJ and tk['child_writers'] == [0x1060f750] and tk['done_flag'] == 1 and tk['done_writers'] == [0x1060f758])
    check("task body then blocks on its own flag (second wait) — BLOCK, not limit", tk['status'] == 'stop' and tk['blocked'] and tk['blocked']['flag'] == sr.task_flag)
    check("next event: service handler returns *(ctx+0xac) = DevMenu1; session switches (onClose svc, onOpen dev)", ev['handler_return'] == M.DEV_OBJ and ev['dst'] == M.DEV_OBJ
          and [x['object'] for x in ev['onClose']] == [S.SVC_OBJ] and [x['object'] for x in ev['onOpen']] == [M.DEV_OBJ] and ev['onOpen'][0]['fn'] == M.DEV_ONOPEN)
    check("session+0x50 written only by the firmware's dispatcher (0x1060c35a)", set(ev['active_writers']) == {0x1060c35a})
    check("DOWN after the switch: DevMenu1 selection advances (the menu is live)", out['down']['dst'] == M.DEV_OBJ and out['down']['after']['selection'] == 3)


def f_frames(sr, out):
    print("F — frames and provenance:")
    s0, px0 = out['frames']['service_screen']; s1, px1 = out['frames']['devmenu_via_script']; s2, px2 = out['frames']['devmenu_via_script_down']
    check("service screen draws nothing by itself (no firmware pixel writes after SHOW)", s0['firmware_writes'] == 0 and s0['nonzero'] == 0)
    ok1, why1 = L.LCD.verify_frame(s1); ok2, why2 = L.LCD.verify_frame(s2)
    check("Dev menu frame verified firmware-rendered (writer PCs in ROM, no host writes)", ok1 and all(pc in L.ROM for pc in s1['writer_pcs']), str(why1))
    ref1 = hashlib.sha256(open(os.path.join(HERE, "lcd_devmenu1_initial.raw"), 'rb').read()).hexdigest()
    ref2 = hashlib.sha256(open(os.path.join(HERE, "lcd_devmenu1_down.raw"), 'rb').read()).hexdigest()
    check("byte-for-byte equal to M16's mode-3 initial frame", s1['sha256'] == ref1)
    check("after DOWN: byte-for-byte equal to M16's DOWN frame", ok2 and s2['sha256'] == ref2)
    check("same writer PCs and write count as M16 (235008)", s1['firmware_writes'] == 235008 and s1['writer_pcs'][0] == 0x104837da)
    base = out['draw_surface']
    check("draw surface = firmware main pool 0xc0980000 + 0x19c800 (M16's 'VRAM 0x19c800' was this offset against a NULL block)", base == S.POOL_MAIN_BASE + S.M16_OSD_OFFSET)
    check("LCD block B OSD register = surface - 0xc0000000 (DRAM-physical), 720 wide", out['osd_register']['base'] == base - 0xc0000000 and out['osd_register']['pitch'] == 720)
    for name in ("lcd_script_devmenu_via_script.raw", "lcd_script_devmenu_via_script.png", "script_path_trace.txt", "script_path_state.json"):
        check(f"evidence file {name} exists", os.path.exists(os.path.join(HERE, name)))


def n_controls():
    print("N — negative controls:")
    def run(script, name=None, limit_task=True):
        d = card_with(script, name); sr = S.ScriptRuntime(d); sh = sr.open(); tk = sr.run_task(); return sr, sh, tk
    sr, sh, tk = run(None)
    check("N1 no script file: reader runs, stat fails (root dir read, no data read), onOpen returns 0 -> screen not opened", sh['reader_called'] and sh['opened_flag'] == 0 and sh['active_screen'] == 0 and not sh['cascade_calls'] and 161 not in sr.card.summary()['lbas_read'])
    check("N1 task without a wake-up: blocks at its first wait, no executor", tk['status'] == 'stop' and not tk['executor_entries'] and not tk['dev_open_calls'])
    def closes(sr, sh, tk):
        """EXECUTED firmware behaviour for a readable script without a recognised command: the screen opens (the
        reader returns the open handle), the executor runs with an empty request, stores no child, and the next
        event makes the handler return 0 -> the session closes the service screen (onClose + exit signal)."""
        ev = sr.rt.idle()
        return (sh['opened_flag'] == 1 and sh['flag_set_calls'] == [0x1060f5a6] and tk['executor_entries'] and not tk['dev_open_calls']
                and tk['stored_child'] == 0 and tk['done_flag'] == 1 and ev['handler_return'] == 0 and ev['dst'] == 0
                and [x['object'] for x in ev['onClose']] == [S.SVC_OBJ] and ev['exit_signal'] and not ev['onOpen'])
    sr, sh, tk = run(b"[OPEN_DEBUG_MENX]\r\n")
    check("N2 unknown token: whole cascade compared (56 strcmp > 40), no req byte set, no Dev menu; screen closes on the next event",
          sh['cascade_calls'] == [0x1060f93e] and sh['strcmp_calls'] == 56 and not [1 for pc, i, v in sh['req_writes'] if i != 0x25] and closes(sr, sh, tk))
    sr, sh, tk = run(b"; [OPEN_DEBUG_MENU]\r\n")
    check("N3 comment line (';'): token never reaches the cascade (0 strcmp); no Dev menu; screen closes", not sh['cascade_calls'] and sh['strcmp_calls'] == 0 and closes(sr, sh, tk))
    sr, sh, tk = run(b"[open_debug_menu]\r\n")
    check("N4 lower-case token: strcmp is case-sensitive (56 compares, no match); no Dev menu; screen closes", sh['cascade_calls'] and sh['strcmp_calls'] == 56 and closes(sr, sh, tk))
    sr, sh, tk = run(b"[OPEN_DEBUG_MENU]\r\n", name="00077680.537")
    check("N5 wrong file name (ROM header names 00077680.536): not found", sh['opened_flag'] == 0 and not sh['cascade_calls'])
    # N6: an unimplemented card slot stops the run instead of being stubbed
    d = card_with(b"[OPEN_DEBUG_MENU]\r\n")
    orig = V.VirtualCard.__init__
    def init_no_read(self, *a, **k):
        orig(self, *a, **k); self.impl.pop((1, 0x48))
    V.VirtualCard.__init__ = init_no_read
    try:
        sr = S.ScriptRuntime(d); mnt = [s for s in sr.steps if 'FS mount' in s['step']][0]
        check("N6 read slot removed: the mount step stops with a named CardTrap (no silent stub)", mnt['status'] == 'card-trap' and 'iface1+0x48' in mnt['error'])
    finally: V.VirtualCard.__init__ = orig
    # N7: the task body run before onOpen (flag never set) blocks immediately
    sr = S.ScriptRuntime(CARD); sr.rt.init_session(); tk = sr.run_task()
    check("N7 task body before any onOpen: BLOCK at the first wait, executor never entered", tk['status'] == 'stop' and not tk['executor_entries'] and tk['insns'] < 100)
    # N8: the handler is not short-circuited: without run_task the idle event keeps the service screen
    sr = S.ScriptRuntime(CARD); sh = sr.open(); ev = sr.rt.idle()
    check("N8 event before the task ran: handler returns the service screen itself (no switch)", sh['opened_flag'] == 1 and ev['handler_return'] == S.SVC_OBJ and ev['dst'] == S.SVC_OBJ and not ev['onOpen'])
    # N9: emulator sentinel
    check("N9 BLOCK sentinel is an opaque object, never an integer the firmware could see", not isinstance(fr_emu.BLOCK, int))


if __name__ == "__main__":
    t = time.time()
    u_fat16(); u_rtos(); u_card()
    sr, out = S.run_path(CARD)
    k_stack(sr); p_path(sr, out); f_frames(sr, out)
    n_controls()
    print(f"\nRESULT: {PASS} passed, {FAIL} failed  —  {'ALL PASS' if FAIL == 0 else 'FAILURES'}  ({time.time() - t:.0f}s)")
