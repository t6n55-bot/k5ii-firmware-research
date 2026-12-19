#!/usr/bin/env python3
"""build_p3ntax_atlas.py — M20: reproducible builder of the K-5 II 1.04 firmware architecture atlas (SQLite).

Pipeline (every step logged into build_meta / checks):
  1. identify the firmware image and verify its SHA-256 (c551371f…) and header (model 0x00012f70, v1.04)
  2. load the execution traces (atlas_traces/*.json; `--retrace` regenerates them with p3ntax_atlas_traces.py)
  3. STATIC extraction (p3ntax_atlas_static.StaticAtlas) seeded with the curated and executed addresses
  4. import the CURATED knowledge (p3ntax_atlas_curated) — kept apart from generated rows by `source`
  5. join: executed coverage per function, dynamic resolution of indirect call sites, service providers
     from the executed registrations, RTOS objects from the executed creation packets
  6. derived labels (INFERRED/LOW only): subsystem propagation to unnamed functions whose callers all
     belong to one subsystem; string-keyword tags
  7. consistency checks, statistics, exports (CSV/JSON/DOT) and the reproducibility report

Generated rows never overwrite curated ones: a curated name/subsystem/evidence wins; generated class,
size, callers and coverage are added beside it.  Offline only; read-only on the ROM.
"""
import sqlite3, json, csv, sys, time, hashlib, collections, bisect, argparse, subprocess
from pathlib import Path
import p3ntax_atlas_static as A
import p3ntax_atlas_curated as C
import k5ii_fw

HERE = Path(__file__).resolve().parent
DB_DEFAULT = HERE / 'p3ntax_atlas.sqlite'
TRACES_DIR = HERE / 'atlas_traces'
EXPORT_DIR = HERE / 'atlas_exports'
FW_ID = 1
MODEL, VERSION = 'PENTAX K-5 II', '1.04'

SCHEMA = """
CREATE TABLE firmware(fw_id INTEGER PRIMARY KEY, model TEXT, version TEXT, path TEXT, sha256 TEXT, size INTEGER, model_id INTEGER, version_word INTEGER, built_at TEXT);
CREATE TABLE regions(fw_id INTEGER, lo INTEGER, hi INTEGER, name TEXT, kind TEXT, evidence TEXT, confidence TEXT, source TEXT);
CREATE TABLE functions(fw_id INTEGER, addr INTEGER, end INTEGER, walk_end INTEGER, size INTEGER, insns INTEGER, prologue INTEGER, class TEXT, indicators TEXT, n_callers INTEGER,
    signature TEXT, overlap INTEGER, name TEXT, subsystem TEXT, subsystem_evidence TEXT, evidence TEXT, confidence TEXT, source TEXT, executed INTEGER, exec_pcs INTEGER, exec_traces TEXT,
    PRIMARY KEY(fw_id, addr));
CREATE TABLE call_edges(fw_id INTEGER, site INTEGER, from_fn INTEGER, to_fn INTEGER, kind TEXT, reg INTEGER, slot_offset INTEGER, resolved INTEGER, dynamic_targets TEXT, exec_count INTEGER);
CREATE TABLE data_references(fw_id INTEGER, site INTEGER, fn INTEGER, value INTEGER, class TEXT, reg INTEGER);
CREATE TABLE strings(fw_id INTEGER, addr INTEGER, text TEXT, n_refs INTEGER, PRIMARY KEY(fw_id, addr));
CREATE TABLE string_refs(fw_id INTEGER, str_addr INTEGER, site INTEGER, fn INTEGER);
CREATE TABLE vtables(fw_id INTEGER, addr INTEGER, n_slots INTEGER, offset_to_top INTEGER, rtti INTEGER, class_name TEXT, ctor INTEGER, PRIMARY KEY(fw_id, addr));
CREATE TABLE vtable_slots(fw_id INTEGER, vt INTEGER, slot INTEGER, offset INTEGER, fn INTEGER, adjustor INTEGER);
CREATE TABLE fnptr_tables(fw_id INTEGER, addr INTEGER, n INTEGER);
CREATE TABLE fnptr_entries(fw_id INTEGER, table_addr INTEGER, idx INTEGER, fn INTEGER);
CREATE TABLE classes(fw_id INTEGER, vtable INTEGER, name TEXT, base INTEGER, ctor INTEGER, size INTEGER, vptr_offset INTEGER, evidence TEXT, confidence TEXT, source TEXT, fields TEXT, slots TEXT);
CREATE TABLE global_objects(fw_id INTEGER, addr INTEGER, name TEXT, subsystem TEXT, evidence TEXT, confidence TEXT, source TEXT);
CREATE TABLE services(fw_id INTEGER, id INTEGER, name TEXT, subsystem TEXT, evidence TEXT, confidence TEXT, source TEXT, n_providers INTEGER, n_consumer_sites INTEGER, PRIMARY KEY(fw_id, id));
CREATE TABLE service_providers(fw_id INTEGER, id INTEGER, obj INTEGER, registering_pc INTEGER, registering_fn INTEGER, trace TEXT, insn_index INTEGER, obj_vtable INTEGER, module TEXT);
CREATE TABLE service_consumers(fw_id INTEGER, id INTEGER, site INTEGER, fn INTEGER, kind TEXT);
CREATE TABLE service_sites(fw_id INTEGER, site INTEGER, fn INTEGER, kind TEXT, helper INTEGER, service_id INTEGER);
CREATE TABLE tasks(fw_id INTEGER, idx INTEGER, name TEXT, entry INTEGER, created_by TEXT, stack INTEGER, stack_size INTEGER, packet TEXT, evidence TEXT, confidence TEXT, source TEXT);
CREATE TABLE rtos_objects(fw_id INTEGER, kind TEXT, id INTEGER, creating_pc INTEGER, creating_fn INTEGER, packet TEXT, trace TEXT);
CREATE TABLE event_flags(fw_id INTEGER, id INTEGER, init_pattern INTEGER, creating_pc INTEGER, creating_fn INTEGER, trace TEXT);
CREATE TABLE memory_pools(fw_id INTEGER, idx INTEGER, base INTEGER, size INTEGER, blksz INTEGER, attr INTEGER, table_addr INTEGER);
CREATE TABLE mmio_registers(fw_id INTEGER, addr INTEGER, size INTEGER, access TEXT, name TEXT, evidence TEXT, confidence TEXT, source TEXT);
CREATE TABLE io_refs(fw_id INTEGER, site INTEGER, fn INTEGER, addr INTEGER, size INTEGER, write INTEGER);
CREATE TABLE interrupts(fw_id INTEGER, vector INTEGER, addr INTEGER, target INTEGER, name TEXT);
CREATE TABLE syscall_table(fw_id INTEGER, table_addr INTEGER, entry INTEGER, fc INTEGER, uitron_name TEXT, m19_name TEXT);
CREATE TABLE syscall_wrappers(fw_id INTEGER, wrapper INTEGER, kernel_entry INTEGER, fc INTEGER, name TEXT);
CREATE TABLE init_routines(fw_id INTEGER, idx INTEGER, entry INTEGER, list_addr INTEGER, executed INTEGER);
CREATE TABLE kernel_config(fw_id INTEGER, addr INTEGER, code_ptr INTEGER, following TEXT);
CREATE TABLE script_commands(fw_id INTEGER, idx INTEGER, addr INTEGER, name TEXT, risk TEXT, risk_evidence TEXT, executed TEXT);
CREATE TABLE autorun_commands(fw_id INTEGER, idx INTEGER, name TEXT, handler INTEGER);
CREATE TABLE static_rows(fw_id INTEGER, row_ram INTEGER, row_rom INTEGER, obj INTEGER, installer INTEGER);
CREATE TABLE subsystems(fw_id INTEGER, name TEXT, scope TEXT, n_named INTEGER, n_inferred INTEGER, n_executed INTEGER);
CREATE TABLE execution_traces(fw_id INTEGER, name TEXT, status TEXT, n_pcs INTEGER, n_edges INTEGER, summary TEXT, boundaries TEXT, file TEXT);
CREATE TABLE boot_landmarks(fw_id INTEGER, trace TEXT, seq INTEGER, site INTEGER, target INTEGER, name TEXT, insn_index INTEGER);
CREATE TABLE findings(fw_id INTEGER, id TEXT, name TEXT, subsystem TEXT, addresses TEXT, evidence TEXT, confidence TEXT, summary TEXT, rom_refs TEXT, traces TEXT, tests TEXT, callers TEXT, callees TEXT, dependencies TEXT, open_questions TEXT, source TEXT, PRIMARY KEY(fw_id, id));
CREATE TABLE evidence(fw_id INTEGER, finding_id TEXT, kind TEXT, ref TEXT);
CREATE TABLE unknowns(fw_id INTEGER, id TEXT, subsystem TEXT, question TEXT, blocking TEXT, evidence_so_far TEXT);
CREATE TABLE backlog(fw_id INTEGER, rank INTEGER, unknown_id TEXT, title TEXT, importance INTEGER, dependents INTEGER, evidence INTEGER, likelihood INTEGER, relevance INTEGER, effort INTEGER, score REAL, rationale TEXT);
CREATE TABLE m21_tasks(fw_id INTEGER, id INTEGER, name TEXT, body INTEGER, pri INTEGER, state TEXT, origin TEXT, insns INTEGER, slices INTEGER, wait_kind TEXT, wait_obj INTEGER, wait_ptn INTEGER, wait_mode INTEGER, wait_tmout INTEGER, fault TEXT, stack INTEGER, stksz INTEGER, exinf INTEGER);
CREATE TABLE m21_sync(fw_id INTEGER, t INTEGER, task INTEGER, producer_kind TEXT, producer_task INTEGER, producer_pc INTEGER, hardware_event TEXT, was_kind TEXT, was_obj INTEGER, was_ptn INTEGER, value INTEGER);
CREATE TABLE m21_transitions(fw_id INTEGER, ev TEXT, count INTEGER);
CREATE TABLE m21_irq(fw_id INTEGER, vector INTEGER, handler_obj INTEGER, caller INTEGER, registering_task INTEGER, caller_fn INTEGER);
CREATE TABLE m21_host_steps(fw_id INTEGER, step TEXT, evidence TEXT, detail TEXT);
CREATE TABLE m21_summary(fw_id INTEGER, key TEXT, value TEXT);
CREATE TABLE checks(fw_id INTEGER, name TEXT, passed INTEGER, detail TEXT);
CREATE TABLE build_meta(key TEXT PRIMARY KEY, value TEXT);
CREATE INDEX ix_edges_from ON call_edges(from_fn); CREATE INDEX ix_edges_to ON call_edges(to_fn); CREATE INDEX ix_edges_site ON call_edges(site);
CREATE INDEX ix_dref_fn ON data_references(fn); CREATE INDEX ix_dref_val ON data_references(value);
CREATE INDEX ix_sref_fn ON string_refs(fn); CREATE INDEX ix_vslots_fn ON vtable_slots(fn); CREATE INDEX ix_fn_name ON functions(name); CREATE INDEX ix_fn_sub ON functions(subsystem);
CREATE INDEX ix_prov_id ON service_providers(id); CREATE INDEX ix_cons_id ON service_consumers(id);
"""

RISK_RULES = [  # (predicate on the command name, risk class) — INFERRED from the names and the M19 executor branches
    (lambda n: n.endswith(' DIS'), 'state-change (disables a mode)'),
    (lambda n: 'FIRMUP' in n or 'RECOVERY_FW' in n, 'destructive: flash/firmware write'),
    (lambda n: 'STORE' in n or 'CLEAR' in n or 'WRITE' in n or n.startswith('REGION_CODE'), 'persistent: writes calibration/settings'),
    (lambda n: 'TEST' in n or 'AGING' in n or 'CHECK' in n, 'hardware exercise'),
    (lambda n: n.startswith('OPEN_') or 'DISP' in n or 'LOAD' in n or 'READ' in n or n.startswith('SW_'), 'read-only / display'),
    (lambda n: n.endswith(' EN'), 'state-change (enables a mode)'),
]
def risk_of(name):
    for pred, r in RISK_RULES:
        if pred(name): return r
    return 'unclassified'

KEYWORDS = {'video': ('MOVIE', 'AVI', 'MJPG', 'Vsync', 'LvGn'), 'usb': ('USB', 'PTP', 'MTP', 'USBC'), 'io': ('CPUCOM', 'UART', 'DtoC', 'CtoD'),
            'imaging': ('AE ', 'AF ', 'Ae', 'ISO', 'GAIN', 'SHUTTER', 'LENS', 'RAW', 'JPEG', 'WB '), 'storage': ('C:\\', 'FAT', 'SD ', 'Debug.txt'),
            'update': ('FWDC', 'KB536', 'FIRM'), 'power': ('BATT', 'POWER', 'SHUTDOWN'), 'settings': ('SYSPARAM', 'PARAM'), 'display': ('LCD', 'OSD', 'ScreenControl'),
            'script': ('AUTORUN', 'SCRIPT')}


class Builder:
    def __init__(self, rom, strings, db, traces_dir=TRACES_DIR, export_dir=EXPORT_DIR, verbose=True, static_cache=None):
        self.rom_path = Path(rom); self.strings_path = Path(strings) if strings else None; self.db_path = Path(db)
        self.traces_dir = Path(traces_dir); self.export_dir = Path(export_dir); self.verbose = verbose; self.static_cache = static_cache
        self.t0 = time.time(); self.checks = []; self.meta = {}
    def say(self, *a):
        if self.verbose: print(f"[{time.time()-self.t0:6.1f}s]", *a, file=sys.stderr)
    def check(self, name, ok, detail=''):
        self.checks.append((name, bool(ok), str(detail))); self.say(('PASS ' if ok else 'FAIL ') + name, detail)

    # ---- 1. identity -----------------------------------------------------------------------------------
    def identify(self):
        data = self.rom_path.read_bytes(); sha = hashlib.sha256(data).hexdigest(); hdr = k5ii_fw.parse_header(data)
        self.fw = {'sha256': sha, 'size': len(data), 'model_id': hdr['model_id'], 'version_word': hdr['version'], 'version_str': hdr['version_str']}
        self.check('firmware sha256 matches the M1 decoded image', sha == A.ROM_SHA256, sha)
        self.check('header model id 0x00012f70 / version 1.04', hdr['model_id'] == 0x00012f70 and hdr['version_str'] == '1.04', f"{hdr['model_id']:#x} {hdr['version_str']}")
        return self.fw

    # ---- 2. traces ----------------------------------------------------------------------------------------
    def load_traces(self, retrace=False, names=('crt0', 'boot', 'boot_ready', 'ui_devmenu', 'script_path')):
        if retrace:
            self.say("regenerating traces (this executes firmware; several minutes)")
            subprocess.run([sys.executable, str(HERE / 'p3ntax_atlas_traces.py'), *names], check=True, cwd=HERE)
        self.traces = {}
        for n in names:
            p = self.traces_dir / f'{n}.json'
            if p.exists(): self.traces[n] = json.load(open(p)); self.traces[n]['_file'] = p.name
            else: self.say(f"trace {n} missing")
        self.exec_pcs = set(); self.exec_targets = set()
        for t in self.traces.values():
            self.exec_pcs.update(t.get('executed_pcs', []))
            self.exec_targets.update(tg for p, tg, c in t.get('edges', []))        # executed call targets = function entries
            self.exec_targets.update(lm['target'] for lm in t.get('landmarks', []))
        self.check('execution traces loaded', len(self.traces) >= 3, f"{sorted(self.traces)} pcs={len(self.exec_pcs)}")
        return self.traces

    # ---- 3. static --------------------------------------------------------------------------------------
    def extract(self):
        seeds = set(C.NAMES) | {f['addresses'][0] for f in C.FINDINGS if f['addresses'] and A.CODE_LO <= f['addresses'][0] < A.MAIN_END}
        self.S = A.StaticAtlas(self.rom_path, self.strings_path if self.strings_path and self.strings_path.exists() else None,
                               extra_seeds=seeds, executed_pcs=self.exec_targets, verbose=self.verbose)
        self.S.discover(); self.X = self.S.export()
        self.check('static extraction produced functions', len(self.X['functions']) > 5000, len(self.X['functions']))
        return self.X

    # ---- 4–7. database --------------------------------------------------------------------------------------
    def build(self, retrace=False):
        self.identify(); self.load_traces(retrace=retrace); self.extract()
        if self.db_path.exists(): self.db_path.unlink()
        con = sqlite3.connect(self.db_path); con.executescript(SCHEMA); cur = con.cursor(); X = self.X; S = self.S
        cur.execute("INSERT INTO firmware VALUES(?,?,?,?,?,?,?,?,?)", (FW_ID, MODEL, VERSION, str(self.rom_path), self.fw['sha256'], self.fw['size'], self.fw['model_id'], self.fw['version_word'], time.strftime('%Y-%m-%dT%H:%M:%S')))
        # regions: curated + generated code banks
        cur.executemany("INSERT INTO regions VALUES(?,?,?,?,?,?,?,?)", [(FW_ID, lo, hi, n, k, e, c, s) for lo, hi, n, k, e, c, s in C.REGIONS])
        cur.executemany("INSERT INTO regions VALUES(?,?,?,?,?,?,?,?)", [(FW_ID, r['lo'], r['hi'], r['name'], r['kind'], 'STATIC', 'MEDIUM', 'generated: function hull') for r in X['regions'] if r['kind'] == 'code'])
        # functions + coverage
        fns = {int(a): f for a, f in X['functions'].items()}; ents = sorted(fns); self.ents = ents
        def fn_of(pc):
            k = bisect.bisect_right(ents, pc) - 1
            if k >= 0 and ents[k] <= pc < fns[ents[k]]['end']: return ents[k]
            return None
        self.fn_of = fn_of
        cov = collections.Counter(); cov_tr = collections.defaultdict(set)
        for tn, t in self.traces.items():
            for pc in t.get('executed_pcs', []):
                f = fn_of(pc)
                if f is not None: cov[f] += 1; cov_tr[f].add(tn)
        rows = []
        for a in ents:
            f = fns[a]; nm = C.NAMES.get(a)
            executed = a in self.exec_targets or cov.get(a, 0) > 0
            # M21 audit: CONFIRMED = executed in an atlas trace, or curated with EXECUTED evidence (an earlier milestone's
            # harness ran it); a curated STATIC/INFERRED/RECONSTRUCTED name keeps its name but the class stays PROBABLE
            cls = 'CONFIRMED' if (executed or (nm and nm[2] == 'EXECUTED')) else ('PROBABLE' if nm else f['class'])
            rows.append((FW_ID, a, f['end'], f['walk_end'], f['size'], f['insns'], int(f['prologue']), cls, ','.join(f['indicators']), f['n_callers'], f['signature'], int(f['overlap']),
                         nm[0] if nm else None, nm[1] if nm else None, 'curated' if nm else None, nm[2] if nm else ('EXECUTED' if executed else 'STATIC'),
                         nm[3] if nm else ('HIGH' if executed else ('MEDIUM' if f['class'] == 'PROBABLE' else 'LOW')), nm[4] if nm else 'generated',
                         int(executed), cov.get(a, 0), ','.join(sorted(cov_tr.get(a, ())))))
        cur.executemany("INSERT INTO functions VALUES(" + ','.join('?' * 21) + ")", rows)
        # curated names whose address is not a discovered function: insert as CONFIRMED rows with unknown extent
        missing = [a for a in C.NAMES if a not in fns]
        for a in missing:
            nm = C.NAMES[a]
            cur.execute("INSERT OR IGNORE INTO functions VALUES(" + ','.join('?' * 21) + ")", (FW_ID, a, None, None, None, None, None, 'CONFIRMED' if (a in self.exec_pcs or nm[2] == 'EXECUTED') else 'CANDIDATE', 'curated-only', 0, None, 0,
                        nm[0], nm[1], 'curated', nm[2], nm[3], nm[4], int(a in self.exec_pcs), 0, ''))
        self.check('curated function addresses found by the static walker', len(missing) <= 25, f"{len(missing)} missing: {[hex(a) for a in missing][:12]}")
        # edges + dynamic resolution
        dyn = collections.defaultdict(collections.Counter)
        for tn, t in self.traces.items():
            for p, tg, c in t.get('edges', []): dyn[p][tg] += c
        erows = []
        for e in X['call_edges']:
            d = dyn.get(e['site'])
            erows.append((FW_ID, e['site'], e['from'], e['to'], e['kind'], e.get('reg'), e.get('slot_offset'), int(bool(e['resolved'])),
                          json.dumps({hex(k): v for k, v in d.items()}) if d else None, sum(d.values()) if d else 0))
        cur.executemany("INSERT INTO call_edges VALUES(?,?,?,?,?,?,?,?,?,?)", erows)
        # executed edges whose site is not a static site (e.g. inside functions the walker missed)
        static_sites = {e['site'] for e in X['call_edges']}; extra = 0
        for site, d in dyn.items():
            if site not in static_sites:
                for tg, c in d.items():
                    cur.execute("INSERT INTO call_edges VALUES(?,?,?,?,?,?,?,?,?,?)", (FW_ID, site, fn_of(site), tg, 'dynamic-only', None, None, 1, None, c)); extra += 1
        self.meta['dynamic_only_edges'] = extra
        cur.executemany("INSERT INTO data_references VALUES(?,?,?,?,?,?)", [(FW_ID, d['site'], d['fn'], d['value'], d['class'], d['reg']) for d in X['data_refs'] if d['class'] not in ('small', 'other')])
        self.meta['data_refs_constants_dropped'] = sum(1 for d in X['data_refs'] if d['class'] in ('small', 'other'))
        # strings
        srefs = {int(k, 16): v for k, v in X['string_refs'].items()}
        cur.executemany("INSERT OR IGNORE INTO strings VALUES(?,?,?,?)", [(FW_ID, a, s, len(srefs.get(a, ()))) for a, s in X['strings'].items()])
        cur.executemany("INSERT INTO string_refs VALUES(?,?,?,?)", [(FW_ID, a, pc, f) for a, lst in srefs.items() for pc, f in lst])
        # vtables / classes
        for vt in X['vtables']:
            cl = C.CLASSES.get(vt['addr'])
            cur.execute("INSERT OR IGNORE INTO vtables VALUES(?,?,?,?,?,?,?)", (FW_ID, vt['addr'], vt['n_slots'], vt['offset_to_top'], vt['rtti'], cl['name'] if cl else None, cl['ctor'] if cl else None))
            cur.executemany("INSERT INTO vtable_slots VALUES(?,?,?,?,?,?)", [(FW_ID, vt['addr'], s['slot'], s['offset'], s['fn'], s['adjustor']) for s in vt['slots']])
        found_vts = {vt['addr'] for vt in X['vtables']}
        for vt, cl in C.CLASSES.items():
            cur.execute("INSERT INTO classes VALUES(?,?,?,?,?,?,?,?,?,?,?,?)", (FW_ID, vt, cl['name'], cl['base'], cl['ctor'], cl['size'], cl['vptr_offset'], cl['evidence'], cl['confidence'], cl['source'],
                        json.dumps({hex(k) if isinstance(k, int) else k: v for k, v in cl['fields'].items()}), json.dumps({str(k): v for k, v in cl['slots'].items()})))
            if vt not in found_vts:
                cur.execute("INSERT OR IGNORE INTO vtables VALUES(?,?,?,?,?,?,?)", (FW_ID, vt, None, None, None, cl['name'], cl['ctor']))
        self.check('curated class vtables found by the vtable scan', sum(1 for vt in C.CLASSES if vt in found_vts) >= len(C.CLASSES) - 4, f"{sum(1 for vt in C.CLASSES if vt in found_vts)}/{len(C.CLASSES)}")
        for tb in X['fnptr_tables']:
            cur.execute("INSERT INTO fnptr_tables VALUES(?,?,?)", (FW_ID, tb['addr'], tb['n']))
            cur.executemany("INSERT INTO fnptr_entries VALUES(?,?,?,?)", [(FW_ID, tb['addr'], i, f) for i, f in enumerate(tb['entries'])])
        cur.executemany("INSERT INTO global_objects VALUES(?,?,?,?,?,?,?)", [(FW_ID, a, n, sub, e, c, s) for a, (n, sub, e, c, s) in C.OBJECTS.items()])
        # services: executed providers (boot trace), static sites, curated roles
        prov = []
        bt0 = self.traces.get('boot')
        if bt0:
            lms = sorted((lm['insn_index'], lm['name'], lm['target']) for lm in bt0.get('landmarks', []))
            lm_idx = [x[0] for x in lms]
            for s in bt0.get('services', []):
                k = bisect.bisect_right(lm_idx, s['insn_index']) - 1
                module = f"{lms[k][1]} (0x{lms[k][2]:08x})" if k >= 0 else None
                prov.append((FW_ID, s['id'], s['obj'], s['caller'], fn_of(s['caller']), 'boot', s['insn_index'], None, module))
        if not prov and 'ui_devmenu' in self.traces:   # fallback: ids registered during the M16 bring-up (no object/pc)
            prov = [(FW_ID, sid, None, None, None, 'ui_devmenu', None, None, None) for sid in self.traces['ui_devmenu'].get('registered_services', [])]
        cur.executemany("INSERT INTO service_providers VALUES(?,?,?,?,?,?,?,?,?)", prov)
        cur.executemany("INSERT INTO service_sites VALUES(?,?,?,?,?,?)", [(FW_ID, s['site'], s['fn'], s['kind'], s['helper'], s['service_id']) for s in X['service_sites']])
        cur.executemany("INSERT INTO service_consumers VALUES(?,?,?,?,?)", [(FW_ID, s['service_id'], s['site'], s['fn'], s['kind']) for s in X['service_sites'] if s['kind'] == 'lookup' and s['service_id'] is not None])
        ids = set(p[1] for p in prov) | {s['service_id'] for s in X['service_sites'] if s['service_id'] is not None} | set(C.SERVICES)
        pc = collections.Counter(p[1] for p in prov); cc = collections.Counter(s['service_id'] for s in X['service_sites'] if s['kind'] == 'lookup' and s['service_id'] is not None)
        for sid in sorted(ids):
            cu = C.SERVICES.get(sid)
            cur.execute("INSERT INTO services VALUES(?,?,?,?,?,?,?,?,?)", (FW_ID, sid, cu[0] if cu else None, cu[1] if cu else None, cu[2] if cu else ('EXECUTED' if pc[sid] else 'STATIC'),
                        cu[3] if cu else ('HIGH' if pc[sid] else 'MEDIUM'), cu[4] if cu else 'generated', pc[sid], cc[sid]))
        dup = [sid for sid, n in pc.items() if n > 1]
        self.check('service ids registered once each in the executed boot', not dup, f"duplicates: {[hex(x) for x in dup][:10]}")
        # RTOS objects from the executed boot
        bt = self.traces.get('boot')
        if bt:
            for p in bt.get('rtos_packets', []):
                cur.execute("INSERT INTO rtos_objects VALUES(?,?,?,?,?,?,?)", (FW_ID, p['kind'], p['id'], p['pc'], fn_of(p['caller']), json.dumps([hex(x) for x in p['packet']]), 'boot'))
            for fid, pat in bt.get('flags', {}).items():
                cur.execute("INSERT INTO event_flags VALUES(?,?,?,?,?,?)", (FW_ID, int(fid), pat, None, None, 'boot'))
            for i, lm in enumerate(bt.get('landmarks', [])):
                cur.execute("INSERT INTO boot_landmarks VALUES(?,?,?,?,?,?,?)", (FW_ID, 'boot', lm['seq'], lm['site'], lm['target'], lm['name'], lm['insn_index']))
        # tasks: curated + executed acre_tsk packets (entry = packet word 2 in the T_CTSK layout — INFERRED; stored raw)
        for i, t in enumerate(C.TASKS):
            cur.execute("INSERT INTO tasks VALUES(?,?,?,?,?,?,?,?,?,?,?)", (FW_ID, i, t['name'], t['entry'], t['created_by'], t['stack'], t['stack_size'], None, t['evidence'], t['confidence'], t['source']))
        if bt:
            n = len(C.TASKS)
            lms = sorted((lm['insn_index'], lm['name'], lm['target']) for lm in bt.get('landmarks', [])); lm_idx = [x[0] for x in lms]
            for p in bt.get('rtos_packets', []):
                if p['kind'] != 'acre_tsk': continue
                pk = p['packet']; entry = pk[2] if A.CODE_LO <= pk[2] < A.MAIN_END else None
                vt_final = p.get('obj_vtable_final', 0) or 0; body = p.get('body'); cl = C.CLASSES.get(vt_final)
                bname = C.NAMES[body][0] if body in C.NAMES else None
                fnrow = fn_of(body) if body else None
                name = (f"{cl['name']} task" if cl else (f"task body 0x{body:08x}" + (f" {bname}" if bname else "") if body else f"task of object 0x{p.get('obj', 0):08x}"))
                cur.execute("INSERT INTO tasks VALUES(?,?,?,?,?,?,?,?,?,?,?)", (FW_ID, n, name + f" (acre_tsk #{p['id']}, kernel id {p.get('obj_task_id')})", body or entry,
                            f"acre_tsk at 0x{p['pc']:08x}; task object 0x{p.get('obj', 0):08x} (id @+0, vtable @+0x10 = 0x{vt_final:08x}); trampoline 0x101f5944 calls slot1 (vt+0x14) = body, adjustor {p.get('body_adjustor')}, then ext_tsk 0x100f9356",
                            pk[5] if 0x80000000 <= pk[5] < 0xa0000000 else None, pk[4] if pk[4] < 0x100000 else None,
                            json.dumps([hex(x) for x in pk]), 'EXECUTED', 'MEDIUM' if body else 'LOW', 'generated: trace boot (packet {0, task object, trampoline, attr, stack size, stack base, ?, stack size}; body read from the object vtable after boot)')); n += 1
        cur.executemany("INSERT INTO memory_pools VALUES(?,?,?,?,?,?,?)", [(FW_ID, p['index'], p['base'], p['size'], p['blksz'], p['attr'], p['addr']) for p in X['pool_table']])
        cur.executemany("INSERT INTO mmio_registers VALUES(?,?,?,?,?,?,?,?)", [(FW_ID, a, sz, acc, n, e, c, s) for a, sz, acc, n, e, c, s in C.MMIO])
        strong = {int(a) for a, f in X['functions'].items() if f['class'] != 'CANDIDATE'}
        cur.executemany("INSERT INTO io_refs VALUES(?,?,?,?,?,?)", [(FW_ID, r['site'], r['fn'], r['addr'], r['size'], int(r['write'])) for r in X['io_refs'] if r['fn'] in strong])
        cur.executemany("INSERT INTO interrupts VALUES(?,?,?,?,?)", [(FW_ID, v['vector'], v['addr'], v['target'], (C.NAMES.get(v['target']) or ('',))[0]) for v in X['vector_table']])
        cur.executemany("INSERT INTO syscall_table VALUES(?,?,?,?,?,?)", [(FW_ID, r['table_addr'], r['entry'], r['fc'], r['uitron_name'], r['m19_name']) for r in X['syscall_table']])
        cur.executemany("INSERT INTO syscall_wrappers VALUES(?,?,?,?,?)", [(FW_ID, w['wrapper'], w['kernel_entry'], w['fc'], w['uitron_name'] or w['m19_name']) for w in X['syscall_wrappers']])
        cur.executemany("INSERT INTO init_routines VALUES(?,?,?,?,?)", [(FW_ID, r['index'], r['entry'], r['list_addr'], int(r['entry'] in self.exec_pcs)) for r in X['init_routines']])
        cur.executemany("INSERT INTO kernel_config VALUES(?,?,?,?)", [(FW_ID, r['addr'], r['code_ptr'], json.dumps([hex(x) if x is not None else None for x in r['following']])) for r in X['kernel_config']])
        executed_cmds = {'OPEN_DEBUG_MENU': 'EXECUTED (M19: Development menu opened)', 'DEBUG_MODE EN': 'EXECUTED partially (M19: branch entered, stops at UI-task handshake)'}
        cur.executemany("INSERT INTO script_commands VALUES(?,?,?,?,?,?,?)", [(FW_ID, c['index'], c['addr'], c['name'], risk_of(c['name']), 'INFERRED from the name; executor branch not executed unless noted', executed_cmds.get(c['name'], 'not executed')) for c in X['script_commands']])
        cur.executemany("INSERT INTO autorun_commands VALUES(?,?,?,?)", [(FW_ID, c['index'], c['name'], c['handler']) for c in X['autorun_commands']])
        cur.executemany("INSERT INTO static_rows VALUES(?,?,?,?,?)", [(FW_ID, r['row_ram'], r['row_rom'], r['obj'], r['installer']) for r in X['static_rows']])
        # traces
        for tn, t in self.traces.items():
            summ = {k: v for k, v in t.items() if k not in ('executed_pcs', 'edges', 'landmarks', 'services', 'rtos_packets', 'flags', 'steps', 'bring_up', 'boundaries')}
            cur.execute("INSERT INTO execution_traces VALUES(?,?,?,?,?,?,?,?)", (FW_ID, tn, str(t.get('status') or t.get('stop', {}).get('status') or 'ok'), t.get('n_executed_pcs'), t.get('n_edges'),
                        json.dumps(summ, default=str)[:20000], json.dumps(t.get('boundaries', {}), default=str), t['_file']))
        # findings / evidence / unknowns / backlog
        for f in C.FINDINGS:
            cur.execute("INSERT INTO findings VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", (FW_ID, f['id'], f['name'], f['subsystem'], json.dumps([hex(a) for a in f['addresses']]), f['evidence'], f['confidence'], f['summary'],
                        json.dumps(f['rom_refs']), json.dumps(f['traces']), json.dumps(f['tests']), json.dumps([hex(a) for a in f['callers']]), json.dumps([hex(a) for a in f['callees']]), json.dumps(f['dependencies']), json.dumps(f['open_questions']), f['source']))
            for tr in f['traces']: cur.execute("INSERT INTO evidence VALUES(?,?,?,?)", (FW_ID, f['id'], 'trace', tr))
            for te in f['tests']: cur.execute("INSERT INTO evidence VALUES(?,?,?,?)", (FW_ID, f['id'], 'test', te))
            for rr in f['rom_refs']: cur.execute("INSERT INTO evidence VALUES(?,?,?,?)", (FW_ID, f['id'], 'document', rr))
            for a in f['addresses']: cur.execute("INSERT INTO evidence VALUES(?,?,?,?)", (FW_ID, f['id'], 'address', hex(a)))
        cur.executemany("INSERT INTO unknowns VALUES(?,?,?,?,?,?)", [(FW_ID, u['id'], u['subsystem'], u['question'], u['blocking'], u['evidence_so_far']) for u in C.UNKNOWNS])
        for rank, uid, title, imp, dep, ev, lik, rel, eff, why in C.BACKLOG:
            score = (imp * 2 + dep + ev + lik * 2 + rel * 2) / max(eff, 1)
            cur.execute("INSERT INTO backlog VALUES(?,?,?,?,?,?,?,?,?,?,?,?)", (FW_ID, rank, uid, title, imp, dep, ev, lik, rel, eff, round(score, 2), why))
        con.commit()
        self.import_m21(con)
        self.derive(con); self.consistency(con); self.stats(con); self.exports(con)
        cur.executemany("INSERT INTO checks VALUES(?,?,?,?)", [(FW_ID, n, int(ok), d) for n, ok, d in self.checks])
        self.meta.update({'built_at': time.strftime('%Y-%m-%dT%H:%M:%S'), 'rom_sha256': self.fw['sha256'], 'static_log': json.dumps(self.S.log), 'build_seconds': round(time.time() - self.t0, 1),
                          'python': sys.version.split()[0], 'traces': json.dumps(sorted(self.traces))})
        cur.executemany("INSERT OR REPLACE INTO build_meta VALUES(?,?)", [(k, str(v)) for k, v in self.meta.items()])
        con.commit(); con.close()
        self.say(f"database written: {self.db_path} ({self.db_path.stat().st_size/1e6:.1f} MB)")
        return self.db_path

    # ---- 5b. M21 kernel run (strict multi-task execution evidence) ------------------------------------------------
    def import_m21(self, con):
        sp = HERE / 'm21_traces' / 'm21_summary.json'; kp = HERE / 'm21_traces' / 'm21_kernel.json'
        if not (sp.exists() and kp.exists()): self.say("m21 traces missing: skipped"); return
        cur = con.cursor(); S = json.load(open(sp)); K = json.load(open(kp)); fn_of = self.fn_of
        body_of = {int(t['id']): t.get('body') for t in S.get('activation', {}).get('task_table', [])}
        for t in K['summary']['tasks']:
            w = t.get('wait') or {}
            cur.execute("INSERT INTO m21_tasks VALUES(" + ','.join('?' * 18) + ")", (FW_ID, t['id'], t['name'], body_of.get(t['id']) or (t['entry'] if t['entry'] != 0x101f5944 else None), t['pri'], t['state'], t['origin'], t['insns'], t['slices'],
                        w.get('kind'), w.get('fid', w.get('bid', w.get('mid', w.get('sid')))), w.get('ptn'), w.get('mode'), w.get('tmout'), t.get('fault'), t.get('stack'), t.get('stksz'), t.get('exinf')))
        for x in (K.get('sync_log') or K['trace']):           # M23: the uncapped block/wake log (the trace caps these kinds)
            if x['ev'] == 'wake':
                p = x.get('producer') or {}; w = x.get('was') or {}
                cur.execute("INSERT INTO m21_sync VALUES(?,?,?,?,?,?,?,?,?,?,?)", (FW_ID, x['t'], x['tid'], p.get('kind'), p.get('task'), p.get('pc'), p.get('hardware_event') or p.get('origin'), w.get('kind'), w.get('fid', w.get('bid', w.get('mid', w.get('sid')))), w.get('ptn'), x.get('value')))
        for ev, n in K['summary']['events'].items(): cur.execute("INSERT INTO m21_transitions VALUES(?,?,?)", (FW_ID, ev, n))
        for r in S.get('irq_registrations', []): cur.execute("INSERT INTO m21_irq VALUES(?,?,?,?,?,?)", (FW_ID, r['vector'], r['handler_obj'], r['caller'], r['task'], fn_of(r['caller'])))
        for h in S.get('host_steps', []): cur.execute("INSERT INTO m21_host_steps VALUES(?,?,?,?)", (FW_ID, h['step'], h['evidence'], h.get('detail', '')))
        for k_ in ('boot', 'activation', 'ui', 'irq_experiment', 'compat_events', 'trace_events', 'unsupported_kernel_entries', 'strict', 'reset_init', 'cpucom_input', 'firmware_go_signals', 'reset_hw', 'dma_model', 'controller', 'subcpu', 'imgdma', 'm26'):
            if k_ in S: cur.execute("INSERT INTO m21_summary VALUES(?,?,?)", (FW_ID, k_, json.dumps(S[k_], default=str)[:60000]))
        con.commit(); self.check('M21 strict run imported with zero compat events', S.get('compat_events', 1) == 0 and S.get('strict') is True, f"compat={S.get('compat_events')}")
        self.check('M21: every wake-up names its producer', all((x.get('producer') or {}).get('kind') for x in K['trace'] if x['ev'] == 'wake'))

    # ---- 6. derived labels (INFERRED / LOW) -------------------------------------------------------------------
    def derive(self, con):
        cur = con.cursor()
        named = {a: s for a, s in cur.execute("SELECT addr, subsystem FROM functions WHERE subsystem IS NOT NULL")}
        callers = collections.defaultdict(set)
        for frm, to in cur.execute("SELECT from_fn, to_fn FROM call_edges WHERE to_fn IS NOT NULL AND resolved=1"): callers[to].add(frm)
        n = 0
        for a, cs in callers.items():
            if a in named or not cs: continue
            subs = {named.get(c) for c in cs}
            if len(subs) == 1 and None not in subs:
                cur.execute("UPDATE functions SET subsystem=?, subsystem_evidence='INFERRED/LOW: all callers in one subsystem' WHERE addr=? AND fw_id=?", (subs.pop(), a, FW_ID)); n += 1
        # string keywords
        m = 0
        for a, in list(cur.execute("SELECT addr FROM functions WHERE subsystem IS NULL")):
            texts = [t for (t,) in cur.execute("SELECT s.text FROM string_refs r JOIN strings s ON s.addr=r.str_addr WHERE r.fn=?", (a,))]
            if not texts: continue
            hits = collections.Counter()
            for sub, kws in KEYWORDS.items():
                for t in texts:
                    if any(k in t for k in kws): hits[sub] += 1
            if hits:
                sub, c = hits.most_common(1)[0]
                if c >= 2 and (len(hits) == 1 or c >= 2 * hits.most_common(2)[1][1]):
                    cur.execute("UPDATE functions SET subsystem=?, subsystem_evidence='INFERRED/LOW: string keywords' WHERE addr=? AND fw_id=?", (sub, a, FW_ID)); m += 1
        self.meta['subsystem_propagated_by_callers'] = n; self.meta['subsystem_by_keywords'] = m
        for name, scope in C.SUBSYSTEMS.items():
            nn = cur.execute("SELECT COUNT(*) FROM functions WHERE subsystem=? AND subsystem_evidence='curated'", (name,)).fetchone()[0]
            ni = cur.execute("SELECT COUNT(*) FROM functions WHERE subsystem=? AND subsystem_evidence!='curated'", (name,)).fetchone()[0]
            ne = cur.execute("SELECT COUNT(*) FROM functions WHERE subsystem=? AND executed=1", (name,)).fetchone()[0]
            cur.execute("INSERT INTO subsystems VALUES(?,?,?,?,?,?)", (FW_ID, name, scope, nn, ni, ne))
        con.commit(); self.say(f"derived: {n} subsystems by callers, {m} by keywords")

    # ---- 7. checks ------------------------------------------------------------------------------------------------
    def consistency(self, con):
        cur = con.cursor(); q = lambda s, *p: cur.execute(s, p).fetchone()[0]
        self.check('every function lies inside the main image', q("SELECT COUNT(*) FROM functions WHERE addr IS NOT NULL AND (addr < 0x10000100 OR addr >= 0x10a00000)") == 0)
        self.check('no function entry is odd', q("SELECT COUNT(*) FROM functions WHERE addr % 2 = 1") == 0)
        self.check('function extents do not overlap', q("SELECT COUNT(*) FROM functions f JOIN functions g ON g.addr > f.addr AND g.addr < f.end WHERE f.end IS NOT NULL") == 0)
        self.check('call-edge rows are unique per site (no duplicates from overrunning walks)', q("SELECT COUNT(*) FROM (SELECT site FROM call_edges GROUP BY site HAVING COUNT(*)>1)") == 0)
        self.check('CONFIRMED functions are executed or curated EXECUTED', q("SELECT COUNT(*) FROM functions WHERE class='CONFIRMED' AND executed=0 AND NOT (evidence='EXECUTED' AND subsystem_evidence='curated')") == 0)
        self.check('resolved call edges point at functions', q("SELECT COUNT(*) FROM call_edges e LEFT JOIN functions f ON f.addr=e.to_fn WHERE e.resolved=1 AND e.kind!='dynamic-only' AND f.addr IS NULL") == 0)
        self.check('vtable slots point at functions', q("SELECT COUNT(*) FROM vtable_slots s LEFT JOIN functions f ON f.addr=s.fn WHERE f.addr IS NULL") == 0)
        self.check('service ids are 0..255', q("SELECT COUNT(*) FROM services WHERE id < 0 OR id > 255") == 0)
        self.check('curated memory regions do not conflict in kind', q("SELECT COUNT(*) FROM regions a JOIN regions b ON a.rowid<b.rowid AND a.kind=b.kind AND a.kind IN ('pool','framebuffer') AND a.lo<b.hi AND b.lo<a.hi") == 0)
        self.check('pool table has 8 pools with the M19 main pool', q("SELECT COUNT(*) FROM memory_pools") == 8 and q("SELECT COUNT(*) FROM memory_pools WHERE base=0xc0980000") == 1)
        self.check('OSD surface = pool 1 base + 0x19c800', q("SELECT lo FROM regions WHERE lo=0xc0b1c800") == 0xc0980000 + 0x19c800)
        self.check('every finding has at least one evidence row', q("SELECT COUNT(*) FROM findings f WHERE NOT EXISTS (SELECT 1 FROM evidence e WHERE e.finding_id=f.id)") == 0)
        self.check('finding ids unique', q("SELECT COUNT(*) FROM (SELECT id FROM findings GROUP BY id HAVING COUNT(*)>1)") == 0)
        self.check('syscall table: M19 behavioural names agree with the uITRON function codes',
                   all(n is None or u is None or u.startswith(n.split()[0].replace('wai_flg', 'twai_flg')) or n.split()[0] in ('pget_mpl', 'rel_mpl') for u, n in cur.execute("SELECT uitron_name, m19_name FROM syscall_table WHERE m19_name IS NOT NULL")))
        self.check('vector 64 (int #0x40) target is the syscall gate', q("SELECT target FROM interrupts WHERE vector=64") == 0x100f9442)
        self.check('40 init routines, all executed in trace boot', q("SELECT COUNT(*) FROM init_routines") == 40 and q("SELECT COUNT(*) FROM init_routines WHERE executed=1") == 40)
        self.check('56 script commands', q("SELECT COUNT(*) FROM script_commands") == 56)
        self.check('executed boot registered >= 200 services', q("SELECT COUNT(DISTINCT id) FROM service_providers WHERE trace='boot'") >= 200)
        self.check('M19 storage/UI anchors executed in traces', q("SELECT COUNT(*) FROM functions WHERE addr IN (0x1060c212,0x1060c332,0x106114f8,0x1061152a,0x1060f75a,0x10610068,0x106c18d4,0x1058f040) AND executed=1") == 8)

    def stats(self, con):
        cur = con.cursor(); q = lambda s: cur.execute(s).fetchone()[0]
        st = {'functions': q("SELECT COUNT(*) FROM functions"), 'confirmed': q("SELECT COUNT(*) FROM functions WHERE class='CONFIRMED'"), 'probable': q("SELECT COUNT(*) FROM functions WHERE class='PROBABLE'"),
              'candidate': q("SELECT COUNT(*) FROM functions WHERE class='CANDIDATE'"), 'executed_functions': q("SELECT COUNT(*) FROM functions WHERE executed=1"), 'named_functions': q("SELECT COUNT(*) FROM functions WHERE name IS NOT NULL"),
              'call_sites_unique': q("SELECT COUNT(DISTINCT site) FROM call_edges"), 'tiny_functions_le2': q("SELECT COUNT(*) FROM functions WHERE size<=2"),
              'tiny_ret_stubs': q("SELECT COUNT(*) FROM functions WHERE size<=2 AND indicators LIKE '%vtable-slot%'"), 'confirmed_not_executed': q("SELECT COUNT(*) FROM functions WHERE class='CONFIRMED' AND executed=0"),
              'direct_edges': q("SELECT COUNT(*) FROM call_edges WHERE kind='direct'"), 'tail_edges': q("SELECT COUNT(*) FROM call_edges WHERE kind='tail-jump'"),
              'indirect_sites': q("SELECT COUNT(*) FROM call_edges WHERE kind LIKE 'indirect%'"), 'indirect_resolved_static': q("SELECT COUNT(*) FROM call_edges WHERE kind='indirect-ldi32' AND resolved=1"),
              'indirect_resolved_dynamic': q("SELECT COUNT(*) FROM call_edges WHERE kind LIKE 'indirect%' AND dynamic_targets IS NOT NULL"), 'indirect_unresolved': q("SELECT COUNT(*) FROM call_edges WHERE kind IN ('indirect','indirect-indexed') AND dynamic_targets IS NULL"),
              'indexed_sites': q("SELECT COUNT(*) FROM call_edges WHERE kind='indirect-indexed'"), 'dynamic_only_edges': q("SELECT COUNT(*) FROM call_edges WHERE kind='dynamic-only'"),
              'vtables': q("SELECT COUNT(*) FROM vtables"), 'vtable_slots': q("SELECT COUNT(*) FROM vtable_slots"), 'fnptr_tables': q("SELECT COUNT(*) FROM fnptr_tables"), 'classes_curated': q("SELECT COUNT(*) FROM classes"),
              'services': q("SELECT COUNT(*) FROM services"), 'service_providers_executed': q("SELECT COUNT(*) FROM service_providers"), 'service_consumer_sites': q("SELECT COUNT(*) FROM service_consumers"),
              'service_register_sites_static': q("SELECT COUNT(*) FROM service_sites WHERE kind='register'"), 'tasks': q("SELECT COUNT(*) FROM tasks"), 'rtos_objects': q("SELECT COUNT(*) FROM rtos_objects"), 'event_flags': q("SELECT COUNT(*) FROM event_flags"),
              'memory_pools': q("SELECT COUNT(*) FROM memory_pools"), 'regions': q("SELECT COUNT(*) FROM regions"), 'mmio_registers': q("SELECT COUNT(*) FROM mmio_registers"), 'io_refs': q("SELECT COUNT(*) FROM io_refs"),
              'interrupt_vectors_distinct': q("SELECT COUNT(DISTINCT target) FROM interrupts"), 'syscall_entries': q("SELECT COUNT(*) FROM syscall_table"), 'syscall_wrappers': q("SELECT COUNT(*) FROM syscall_wrappers"),
              'strings': q("SELECT COUNT(*) FROM strings"), 'string_refs': q("SELECT COUNT(*) FROM string_refs"), 'data_references': q("SELECT COUNT(*) FROM data_references"),
              'findings': q("SELECT COUNT(*) FROM findings"), 'unknowns': q("SELECT COUNT(*) FROM unknowns"), 'traces': q("SELECT COUNT(*) FROM execution_traces"),
              'subsystem_functions': dict(cur.execute("SELECT subsystem, COUNT(*) FROM functions WHERE subsystem IS NOT NULL GROUP BY subsystem").fetchall()),
              'checks_passed': sum(1 for _, ok, _ in self.checks if ok), 'checks_total': len(self.checks)}
        self.meta['stats'] = json.dumps(st); self.stats_ = st
        self.say("stats:", json.dumps({k: v for k, v in st.items() if k != 'subsystem_functions'}))
        return st

    def exports(self, con):
        self.export_dir.mkdir(exist_ok=True); cur = con.cursor()
        with open(self.export_dir / 'functions.csv', 'w', newline='') as f:
            w = csv.writer(f); w.writerow(['addr', 'end', 'size', 'class', 'name', 'subsystem', 'evidence', 'confidence', 'executed', 'n_callers', 'indicators', 'signature'])
            for r in cur.execute("SELECT addr,end,size,class,name,subsystem,evidence,confidence,executed,n_callers,indicators,signature FROM functions ORDER BY addr"):
                w.writerow([hex(r[0])] + [hex(x) if isinstance(x, int) and i in (1,) and x else x for i, x in enumerate(r[1:], 1)])
        with open(self.export_dir / 'services.csv', 'w', newline='') as f:
            w = csv.writer(f); w.writerow(['id', 'name', 'subsystem', 'evidence', 'confidence', 'n_providers', 'n_consumer_sites', 'provider_obj', 'registering_fn', 'module'])
            for r in cur.execute("SELECT s.id,s.name,s.subsystem,s.evidence,s.confidence,s.n_providers,s.n_consumer_sites,p.obj,p.registering_fn,p.module FROM services s LEFT JOIN service_providers p ON p.id=s.id ORDER BY s.id"):
                w.writerow([hex(r[0]), *r[1:7], hex(r[7]) if r[7] else '', hex(r[8]) if r[8] else '', r[9] or ''])
        with open(self.export_dir / 'memory_regions.csv', 'w', newline='') as f:
            w = csv.writer(f); w.writerow(['lo', 'hi', 'name', 'kind', 'evidence', 'confidence', 'source'])
            for r in cur.execute("SELECT lo,hi,name,kind,evidence,confidence,source FROM regions ORDER BY lo"): w.writerow([hex(r[0]), hex(r[1]), *r[2:]])
        json.dump([dict(zip([d[0] for d in cur.description], r)) for r in cur.execute("SELECT * FROM findings")], open(self.export_dir / 'findings.json', 'w'), indent=1)
        json.dump([dict(zip([d[0] for d in cur.description], r)) for r in cur.execute("SELECT * FROM evidence")], open(self.export_dir / 'evidence_index.json', 'w'), indent=1)
        json.dump({'checks': [{'name': n, 'passed': ok, 'detail': d} for n, ok, d in self.checks], 'meta': {k: v for k, v in self.meta.items() if k != 'static_log'}, 'stats': self.stats_},
                  open(self.export_dir / 'reproducibility_report.json', 'w'), indent=1, default=str)
        for sub in C.SUBSYSTEMS:
            self.export_dot(con, sub, self.export_dir / f'graph_{sub}.dot')
        self.export_dot(con, None, self.export_dir / 'graph_boot_landmarks.dot', boot=True)

    def export_dot(self, con, sub, path, boot=False, max_nodes=160):
        cur = con.cursor()
        if boot:
            lms = cur.execute("SELECT seq, target, name FROM boot_landmarks ORDER BY seq").fetchall()
            lines = ['digraph boot {', '  rankdir=LR; node [shape=box,fontsize=9];']
            prev = None
            for seq, tgt, name in lms:
                node = f'"{seq}: {name}\\n0x{tgt:08x}"'
                if prev: lines.append(f'  {prev} -> {node};')
                prev = node
            lines.append('}'); path.write_text('\n'.join(lines)); return
        nodes = {a: n for a, n in cur.execute("SELECT addr, name FROM functions WHERE subsystem=? AND name IS NOT NULL", (sub,))}
        if not nodes: path.write_text(f'digraph {sub} {{ }}'); return
        edges = set(); extra = {}
        qs = ','.join(str(a) for a in nodes)
        for frm, to in cur.execute(f"SELECT DISTINCT from_fn, to_fn FROM call_edges WHERE resolved=1 AND to_fn IS NOT NULL AND (from_fn IN ({qs}) OR to_fn IN ({qs}))"):
            if frm in nodes and to in nodes: edges.add((frm, to))
            elif len(extra) < max_nodes - len(nodes) and (frm in nodes or to in nodes):
                other = to if frm in nodes else frm
                nm = cur.execute("SELECT name FROM functions WHERE addr=?", (other,)).fetchone()
                extra[other] = (nm[0] if nm and nm[0] else f'0x{other:08x}'); edges.add((frm, to))
        lines = [f'digraph {sub} {{', '  node [shape=box,fontsize=9]; rankdir=LR;']
        for a, n in nodes.items(): lines.append(f'  n{a:x} [label="{n}\\n0x{a:08x}", style=filled, fillcolor=lightyellow];')
        for a, n in extra.items(): lines.append(f'  n{a:x} [label="{n}\\n0x{a:08x}", color=gray];')
        for frm, to in sorted(edges): lines.append(f'  n{frm:x} -> n{to:x};')
        lines.append('}'); path.write_text('\n'.join(lines))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--rom', default=str(HERE / 'k5ii.rom')); ap.add_argument('--strings', default=str(HERE.parent / 'evidence' / 'all_strings.txt'))
    ap.add_argument('--db', default=str(DB_DEFAULT)); ap.add_argument('--retrace', action='store_true', help='regenerate atlas_traces/*.json by executing firmware (minutes)')
    ap.add_argument('--quiet', action='store_true'); a = ap.parse_args()
    b = Builder(a.rom, a.strings, a.db, verbose=not a.quiet); b.build(retrace=a.retrace)
    failed = [n for n, ok, _ in b.checks if not ok]
    print(json.dumps({'db': str(b.db_path), 'checks_passed': len(b.checks) - len(failed), 'checks_failed': failed, 'stats': {k: v for k, v in b.stats_.items() if k != 'subsystem_functions'}}, indent=1))
    return 1 if failed else 0

if __name__ == '__main__':
    sys.exit(main())
