"""M36 — the consumer menu by a sweep of the controller's class-3 modes, and the status screen's display path.

Item 1: for each class-3 mode code 0x3000x (the ROM table 0x1071a8e8.., 34 codes; 0x30001 shooting and 0x3000a initial
setup are known) the M35 pipeline issues the information request 0x105e5504(ctrl, 0x50000, 0x3000x) at 32.2 M; the
mapper builds the type-1 transition [1, 0x3000x], the dispatcher's go path hands the mode to the display manager
(0x102a9efc), which picks screens.  Every run dumps block A (0xc1dcfa00), plane A/B and the compose buffer; `collect`
tabulates the screens and the frames per mode.
Item 2: the timestamped display-controller log (h.lcd_ctrl_log) of every run shows which block/plane registers are
written after the status screen is composed (M35: block A layer 0 = Y 0x1d5f200 / Cb / Cr / index plane 0x1dcfa00).

Run:  python3 p3ntax_m36.py sweep 0x30000 0x30002 ... [--parallel 8]      (spawns p3ntax_m35.py per value)
      python3 p3ntax_m36.py collect                                        (reads m21_traces/m21_summary_m36m*.json)"""
import os, sys, json, glob, struct, zlib, collections, subprocess, pathlib
HERE = pathlib.Path(__file__).resolve().parent
LOGDIR = pathlib.Path(os.environ.get('P3NTAX_M36_LOGDIR', HERE / 'm21_traces'))


def tag_of(v): return f'_m36m{v & 0xffff:02x}'


def sweep(values, parallel=8):
    env_base = dict(os.environ, P3NTAX_AUTO_OFF_OFF='1', P3NTAX_PHASE_BUDGET=os.environ.get('P3NTAX_PHASE_BUDGET', '20000000'))   # periodic switch reports stay on: the display manager's mode settle loop needs two pushes (M31)
    env_base.pop('P3NTAX_SWITCH_STOP_T', None)
    env_base.pop('P3NTAX_KEY_SCRIPT', None)
    pending = list(values); running = []
    while pending or running:
        while pending and len(running) < parallel:
            v = pending.pop(0); tag = tag_of(v); env = dict(env_base, P3NTAX_UI_REQUEST_VALUE=hex(v), P3NTAX_TAG=tag)
            log = open(LOGDIR / f'run{tag}.log', 'w'); p = subprocess.Popen([sys.executable, str(HERE / 'p3ntax_m35.py')], env=env, stdout=log, stderr=subprocess.STDOUT, cwd=str(HERE))
            running.append((v, p, log)); print(f'[sweep] started {hex(v)} pid {p.pid}', flush=True)
        for v, p, log in list(running):
            if p.poll() is not None:
                log.write(f'\nEXIT {p.returncode}\n'); log.close(); running.remove((v, p, log)); print(f'[sweep] {hex(v)} exit {p.returncode}', flush=True)
        import time; time.sleep(5)


def png_hist(path):
    d = open(path, 'rb').read(); w, h = struct.unpack('>II', d[16:24]); pos = 8; idat = b''
    while pos < len(d):
        n = struct.unpack('>I', d[pos:pos + 4])[0]; typ = d[pos + 4:pos + 8]
        if typ == b'IDAT': idat += d[pos + 8:pos + 8 + n]
        pos += 12 + n
    raw = zlib.decompress(idat); px = b''.join(raw[y * (w + 1) + 1:(y + 1) * (w + 1)] for y in range(h))
    return w, h, collections.Counter(px)


def collect():
    rows = []
    for p in sorted(glob.glob(str(HERE / 'm21_traces' / 'm21_summary_m36m*.json'))):
        tag = p.split('m21_summary')[1][:-5]; s = json.load(open(p)); m = s.get('m26', {}).get('m35', {})
        req = m.get('request') or {}; tr = m.get('transitions_after', []); sc = m.get('screens_after', [])
        modes = [r5 for _, _, pc, r5 in sc if pc == '0x102a9efc']; screens = [r5 for _, _, pc, r5 in sc if pc in ('0x102b01d0', '0x102b1c96')]
        frames = {}
        for base in ('c1dcfa00', 'c1e1aa00', 'c1c9a400', 'c1b19e00'):
            f = HERE / 'm21_traces' / f'm35_frame{tag}_{base}.png'
            if f.exists():
                w, h, hist = png_hist(f); frames[base] = {'size': (w, h), 'indexes>=500': sorted(i for i, n in hist.items() if n >= 500), 'top': hist.most_common(3)}
        ctrl = m.get('lcd_ctrl_after') or []
        rows.append({'tag': tag, 'value': req.get('value'), 'r4': req.get('r4'), 'transitions': [(t, pc, a) for t, _, pc, a in tr][:6], 'modes': modes[:6], 'screens': screens[:12],
                     'tasks_created': len(m.get('tasks_created_after', [])), 'frames': frames, 'ctrl_writes_after_request': len(ctrl), 'ctrl_enables': [(t, tid, a, v) for t, tid, a, sz, v, pc in ctrl if a in ('0x40040010', '0x400400c0', '0x40040810', '0x400408c0', '0x400400c8', '0x400408c8', '0x40040028', '0x40040828', '0x40040018', '0x4004001c', '0x40040020')][:12]})
    out = HERE / 'm21_traces' / 'm36_sweep.json'; json.dump(rows, open(out, 'w'), indent=1, default=str)
    for r in rows: print(r['tag'], r['value'], 'r4', r['r4'], 'trans', r['transitions'][:3], 'modes', r['modes'][:3], 'screens', r['screens'][:8], 'blockA', (r['frames'].get('c1dcfa00') or {}).get('indexes>=500'), 'planeA', (r['frames'].get('c1e1aa00') or {}).get('indexes>=500'))
    print('wrote', out)


if __name__ == '__main__':
    if sys.argv[1] == 'sweep':
        par = 8; vals = []
        args = sys.argv[2:]
        if '--parallel' in args: i = args.index('--parallel'); par = int(args[i + 1]); del args[i:i + 2]
        for a in args: vals.append(int(a, 0))
        sweep(vals, par)
    elif sys.argv[1] == 'collect': collect()
