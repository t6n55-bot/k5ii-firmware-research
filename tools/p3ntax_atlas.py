#!/usr/bin/env python3
"""p3ntax_atlas.py — M20: query interface for the K-5 II 1.04 firmware architecture atlas (p3ntax_atlas.sqlite).

  python3 p3ntax_atlas.py stats                       counts and evidence breakdown
  python3 p3ntax_atlas.py function 0x106114f8         one function: extent, class, evidence, callers/callees, data, strings, vtables, coverage
  python3 p3ntax_atlas.py function devmenu_open       (names work too; substring match)
  python3 p3ntax_atlas.py callers 0x104f786e          who calls it (static + executed)
  python3 p3ntax_atlas.py callees 0x1060c212
  python3 p3ntax_atlas.py services [--all]            service-id map (providers from the executed boot, consumer sites)
  python3 p3ntax_atlas.py service 0xb8
  python3 p3ntax_atlas.py memory 0xc0b1c800           regions / pools / MMIO / functions that reference the address
  python3 p3ntax_atlas.py memory-map                  all regions
  python3 p3ntax_atlas.py subsystem display           named functions of a subsystem (+ inferred counts)
  python3 p3ntax_atlas.py class 0x1079fcf0 | DevMenu1 object layout
  python3 p3ntax_atlas.py object 0xc006c148
  python3 p3ntax_atlas.py tasks | rtos                tasks, kernel objects, flags, pools, syscall table
  python3 p3ntax_atlas.py boot                        executed boot landmark order
  python3 p3ntax_atlas.py vtable 0x1079fcf0
  python3 p3ntax_atlas.py findings [text]  | finding BOOT-004 | evidence BOOT-004
  python3 p3ntax_atlas.py unknowns | backlog | checks | traces
  python3 p3ntax_atlas.py search gain                 names, strings, findings, objects
  python3 p3ntax_atlas.py strings MOVIE
  python3 p3ntax_atlas.py commands                    service-script + AUTORUN command tables
  python3 p3ntax_atlas.py graph display [out.dot]     subsystem call graph (Graphviz)
  python3 p3ntax_atlas.py m21 tasks|sync|irq|steps|transitions|summary   M21 strict multi-task run evidence
  python3 p3ntax_atlas.py sql "SELECT ..."            raw query

Evidence labels: EXECUTED / STATIC / RECONSTRUCTED / INFERRED / UNKNOWN; confidence HIGH / MEDIUM / LOW.
Function classes: CONFIRMED (executed or curated), PROBABLE, CANDIDATE.  Names are analyst-assigned.
"""
import sqlite3, sys, json, argparse
from pathlib import Path

HERE = Path(__file__).resolve().parent
DB = HERE / 'p3ntax_atlas.sqlite'

def H(x): return f"0x{x:08x}" if isinstance(x, int) else ('-' if x is None else str(x))
def parse_addr(s):
    try: return int(s, 0)
    except ValueError: return None

class Atlas:
    def __init__(self, db=DB):
        if not Path(db).exists(): raise SystemExit(f"database not found: {db} — run build_p3ntax_atlas.py first")
        self.con = sqlite3.connect(f"file:{db}?mode=ro", uri=True); self.con.row_factory = sqlite3.Row
    def q(self, sql, *p): return self.con.execute(sql, p).fetchall()
    def q1(self, sql, *p): return self.con.execute(sql, p).fetchone()
    def fn_of(self, pc):
        return self.q1("SELECT addr FROM functions WHERE addr<=? AND end>? ORDER BY addr DESC LIMIT 1", pc, pc)
    def resolve_function(self, key):
        a = parse_addr(key)
        if a is not None:
            r = self.q1("SELECT * FROM functions WHERE addr=?", a)
            if r: return r
            f = self.fn_of(a)
            if f: return self.q1("SELECT * FROM functions WHERE addr=?", f['addr'])
            return None
        rows = self.q("SELECT * FROM functions WHERE name LIKE ? ORDER BY addr", f"%{key}%")
        if len(rows) > 1: print("matches:", ", ".join(f"{H(r['addr'])} {r['name']}" for r in rows[:20]))
        return rows[0] if rows else None

    # --- commands ----------------------------------------------------------------------------------
    def stats(self):
        meta = json.loads(self.q1("SELECT value FROM build_meta WHERE key='stats'")['value'])
        fw = self.q1("SELECT * FROM firmware")
        print(f"firmware: {fw['model']} v{fw['version']}  sha256 {fw['sha256']}  size {fw['size']} bytes  built {fw['built_at']}")
        for k, v in meta.items():
            if k != 'subsystem_functions': print(f"  {k:32} {v}")
        print("  functions per subsystem (named + inferred):", meta['subsystem_functions'])
        print("evidence of named functions:", dict(self.q("SELECT evidence, COUNT(*) FROM functions WHERE name IS NOT NULL GROUP BY evidence")))
        print("findings by evidence:", dict(self.q("SELECT evidence, COUNT(*) FROM findings GROUP BY evidence")), "by confidence:", dict(self.q("SELECT confidence, COUNT(*) FROM findings GROUP BY confidence")))

    def function(self, key):
        f = self.resolve_function(key)
        if not f: print("not a known function:", key); return
        a = f['addr']
        print(f"function {H(a)}  name={f['name'] or '(unnamed)'}  subsystem={f['subsystem'] or '-'} ({f['subsystem_evidence'] or '-'})")
        print(f"  extent {H(a)}..{H(f['end'])} size={f['size']} insns={f['insns']} prologue={f['prologue']} class={f['class']} evidence={f['evidence']} confidence={f['confidence']}")
        print(f"  indicators={f['indicators']}  callers={f['n_callers']}  executed={bool(f['executed'])} exec_pcs={f['exec_pcs']} traces={f['exec_traces'] or '-'}  source={f['source']}  signature={f['signature']}")
        cs = self.q("SELECT e.site, e.from_fn, e.kind, e.exec_count, g.name FROM call_edges e LEFT JOIN functions g ON g.addr=e.from_fn WHERE e.to_fn=? ORDER BY e.exec_count DESC, e.site LIMIT 40", a)
        print(f"  callers ({len(cs)} shown):"); [print(f"    {H(c['site'])} in {H(c['from_fn'])} {c['name'] or ''} [{c['kind']}{', executed x'+str(c['exec_count']) if c['exec_count'] else ''}]") for c in cs]
        ce = self.q("SELECT e.site, e.to_fn, e.kind, e.slot_offset, e.dynamic_targets, e.exec_count, g.name FROM call_edges e LEFT JOIN functions g ON g.addr=e.to_fn WHERE e.from_fn=? ORDER BY e.site", a)
        print(f"  callees ({len(ce)}):")
        for c in ce[:60]:
            tgt = H(c['to_fn']) + (' ' + c['name'] if c['name'] else '')
            if c['to_fn'] is None: tgt = f"indirect{' (indexed, r13 disp +0x%x)' % c['slot_offset'] if c['slot_offset'] is not None else ''}" + (f" -> executed {c['dynamic_targets']}" if c['dynamic_targets'] else ' (unresolved)')
            print(f"    {H(c['site'])} {c['kind']:14} {tgt}{' x'+str(c['exec_count']) if c['exec_count'] else ''}")
        dr = self.q("SELECT value, class, COUNT(*) n FROM data_references WHERE fn=? GROUP BY value, class ORDER BY class, value", a)
        if dr: print("  data references:", ", ".join(f"{H(d['value'])}({d['class']})" for d in dr[:40]))
        ss = self.q("SELECT s.text FROM string_refs r JOIN strings s ON s.addr=r.str_addr WHERE r.fn=?", a)
        if ss: print("  strings:", [s['text'][:40] for s in ss[:12]])
        vs = self.q("SELECT v.addr, s.slot, v.class_name FROM vtable_slots s JOIN vtables v ON v.addr=s.vt WHERE s.fn=?", a)
        if vs: print("  vtable slots:", ", ".join(f"{H(v['addr'])}[{v['slot']}]{' '+v['class_name'] if v['class_name'] else ''}" for v in vs))
        io = self.q("SELECT addr, size, write FROM io_refs WHERE fn=?", a)
        if io: print("  direct I/O:", ", ".join(f"{'w' if r['write'] else 'r'}{r['size']*8} @{H(r['addr'])}" for r in io[:20]))
        sv = self.q("SELECT kind, service_id, site FROM service_sites WHERE fn=?", a)
        if sv: print("  service sites:", ", ".join(f"{s['kind']} id={H(s['service_id']) if s['service_id'] is not None else '?'} @{H(s['site'])}" for s in sv))
        fi = self.q("SELECT id, name FROM findings WHERE addresses LIKE ?", f"%{hex(a)}%")
        if fi: print("  findings:", ", ".join(f"{r['id']} ({r['name']})" for r in fi))

    def callers(self, key):
        f = self.resolve_function(key)
        if not f: print("unknown"); return
        for c in self.q("SELECT e.site, e.from_fn, e.kind, e.exec_count, g.name, g.subsystem FROM call_edges e LEFT JOIN functions g ON g.addr=e.from_fn WHERE e.to_fn=? ORDER BY e.from_fn", f['addr']):
            print(f"{H(c['site'])}  {H(c['from_fn'])}  {c['name'] or '':40} {c['subsystem'] or '':10} {c['kind']}{' x'+str(c['exec_count']) if c['exec_count'] else ''}")
    def callees(self, key):
        f = self.resolve_function(key)
        if not f: print("unknown"); return
        for c in self.q("SELECT e.site, e.to_fn, e.kind, e.slot_offset, e.dynamic_targets, e.exec_count, g.name FROM call_edges e LEFT JOIN functions g ON g.addr=e.to_fn WHERE e.from_fn=? ORDER BY e.site", f['addr']):
            print(f"{H(c['site'])}  {H(c['to_fn'])}  {c['name'] or '':40} {c['kind']:14} slot={c['slot_offset']} dyn={c['dynamic_targets'] or '-'}{' x'+str(c['exec_count']) if c['exec_count'] else ''}")

    def services(self, all_=False):
        rows = self.q("SELECT * FROM services ORDER BY id")
        print(f"{len(rows)} service ids ({sum(1 for r in rows if r['n_providers'])} with an executed provider)")
        for r in rows:
            if not all_ and not r['n_providers'] and not r['name']: continue
            p = self.q1("SELECT obj, registering_fn, module FROM service_providers WHERE id=? AND trace='boot'", r['id'])
            print(f"  {H(r['id'])}  {r['name'] or '':46} {r['evidence']:13} {r['confidence']:6} providers={r['n_providers']} consumers={r['n_consumer_sites']}"
                  + (f"  obj={H(p['obj'])} by {H(p['registering_fn'])} in {p['module'] or '?'}" if p else ''))
    def service(self, key):
        sid = parse_addr(key); r = self.q1("SELECT * FROM services WHERE id=?", sid)
        if not r: print("unknown service id"); return
        print(f"service {H(sid)}  {r['name'] or '(no curated role)'}  subsystem={r['subsystem'] or '-'} evidence={r['evidence']} confidence={r['confidence']} source={r['source']}")
        for p in self.q("SELECT * FROM service_providers WHERE id=?", sid):
            fn = self.q1("SELECT name FROM functions WHERE addr=?", p['registering_fn']) if p['registering_fn'] else None
            print(f"  provider (trace {p['trace']}): obj={H(p['obj'])} registered at {H(p['registering_pc'])} in {H(p['registering_fn'])} {fn['name'] if fn and fn['name'] else ''} insn#{p['insn_index']}  module: {p['module'] or '?'}")
        for s in self.q("SELECT s.*, f.name FROM service_sites s LEFT JOIN functions f ON f.addr=s.fn WHERE s.service_id=? ORDER BY s.kind, s.site", sid):
            print(f"  static {s['kind']:8} site {H(s['site'])} in {H(s['fn'])} {s['name'] or ''}")

    def memory(self, key):
        a = parse_addr(key)
        if a is None: print("address expected"); return
        print(f"address {H(a)}")
        for r in self.q("SELECT * FROM regions WHERE lo<=? AND ?<hi ORDER BY hi-lo", a, a): print(f"  region  {H(r['lo'])}..{H(r['hi'])} {r['kind']:12} {r['name']}  [{r['evidence']}/{r['confidence']} {r['source']}]")
        for p in self.q("SELECT * FROM memory_pools WHERE base<=? AND ?<base+size", a, a): print(f"  pool {p['idx']} base {H(p['base'])} size {H(p['size'])} blksz {H(p['blksz'])}  offset in pool {H(a-p['base'])}")
        for m in self.q("SELECT * FROM mmio_registers WHERE addr<=? AND ?<addr+size", a, a): print(f"  mmio    {H(m['addr'])} {m['access']} {m['name']} [{m['evidence']}/{m['confidence']} {m['source']}]")
        o = self.q1("SELECT * FROM global_objects WHERE addr=?", a)
        if o: print(f"  object  {o['name']} [{o['evidence']}/{o['confidence']} {o['source']}]")
        f = self.fn_of(a)
        if f: print(f"  inside function {H(f['addr'])} {self.q1('SELECT name FROM functions WHERE addr=?', f['addr'])['name'] or ''}")
        refs = self.q("SELECT d.fn, d.site, f.name FROM data_references d LEFT JOIN functions f ON f.addr=d.fn WHERE d.value=? LIMIT 30", a)
        if refs: print("  referenced by:", ", ".join(f"{H(r['fn'])}{' '+r['name'] if r['name'] else ''}" for r in refs))
        io = self.q("SELECT fn, site, write FROM io_refs WHERE addr=? LIMIT 20", a)
        if io: print("  direct I/O access from:", ", ".join(f"{H(r['fn'])}({'w' if r['write'] else 'r'})" for r in io))
        s = self.q1("SELECT text FROM strings WHERE addr=?", a)
        if s: print(f"  string: {s['text']!r}")
    def memory_map(self):
        for r in self.q("SELECT * FROM regions ORDER BY lo, hi"): print(f"{H(r['lo'])}..{H(r['hi'])} {r['kind']:13} {r['evidence']:13} {r['confidence']:6} {r['name']}")

    def subsystem(self, name):
        s = self.q1("SELECT * FROM subsystems WHERE name=?", name)
        if not s: print("subsystems:", [r['name'] for r in self.q("SELECT name FROM subsystems")]); return
        print(f"subsystem {name}: {s['scope']}\n  named {s['n_named']}  inferred {s['n_inferred']}  executed {s['n_executed']}")
        for f in self.q("SELECT addr, name, class, evidence, confidence, executed, n_callers FROM functions WHERE subsystem=? AND name IS NOT NULL ORDER BY addr", name):
            print(f"  {H(f['addr'])} {f['name']:60} {f['class']:9} {f['evidence']:13} {f['confidence']:6} exec={f['executed']} callers={f['n_callers']}")
        for o in self.q("SELECT addr, name FROM global_objects WHERE subsystem=?", name): print(f"  object {H(o['addr'])} {o['name']}")
        for fi in self.q("SELECT id, name, evidence, confidence FROM findings WHERE subsystem=?", name): print(f"  finding {fi['id']} {fi['name']} [{fi['evidence']}/{fi['confidence']}]")

    def klass(self, key):
        a = parse_addr(key)
        r = self.q1("SELECT * FROM classes WHERE vtable=?", a) if a is not None else self.q1("SELECT * FROM classes WHERE name LIKE ?", f"%{key}%")
        if not r: print("unknown class; known:", [c['name'] for c in self.q("SELECT name FROM classes")]); return
        print(f"class {r['name']} vtable {H(r['vtable'])} base={H(r['base'])} ctor={H(r['ctor'])} size={H(r['size']) if r['size'] else '-'} vptr@+{H(r['vptr_offset'])} [{r['evidence']}/{r['confidence']} {r['source']}]")
        for k, v in json.loads(r['fields']).items(): print(f"  +{k:8} {v}")
        print("  curated slots:", json.loads(r['slots']))
        self.vtable(hex(r['vtable']))
    def vtable(self, key):
        a = parse_addr(key); v = self.q1("SELECT * FROM vtables WHERE addr=?", a)
        if not v: print("not a vtable in the atlas"); return
        print(f"vtable {H(a)} slots={v['n_slots']} offset_to_top={v['offset_to_top']} rtti={H(v['rtti'])} class={v['class_name'] or '-'}")
        for s in self.q("SELECT s.*, f.name, f.executed FROM vtable_slots s LEFT JOIN functions f ON f.addr=s.fn WHERE s.vt=? ORDER BY s.slot", a):
            print(f"  slot[{s['slot']:2}] +0x{s['offset']:02x} adj={s['adjustor']:3} fn={H(s['fn'])} {s['name'] or ''}{' (executed)' if s['executed'] else ''}")
        ct = self.q("SELECT fn FROM data_references WHERE value=? GROUP BY fn", a)
        if ct: print("  installed/referenced by:", ", ".join(H(c['fn']) for c in ct[:10]))
    def obj(self, key):
        a = parse_addr(key); o = self.q1("SELECT * FROM global_objects WHERE addr=?", a)
        if o: print(f"object {H(a)}: {o['name']} subsystem={o['subsystem']} [{o['evidence']}/{o['confidence']} {o['source']}]")
        for p in self.q("SELECT id FROM service_providers WHERE obj=?", a): print(f"  registered as service {H(p['id'])}")
        for r in self.q("SELECT * FROM static_rows WHERE obj=?", a): print(f"  static row at RAM {H(r['row_ram'])} installer {H(r['installer'])}")
        refs = self.q("SELECT d.fn, f.name FROM data_references d LEFT JOIN functions f ON f.addr=d.fn WHERE d.value=? GROUP BY d.fn LIMIT 30", a)
        if refs: print("  referenced by:", ", ".join(f"{H(r['fn'])}{' '+r['name'] if r['name'] else ''}" for r in refs))

    def tasks(self):
        for t in self.q("SELECT * FROM tasks ORDER BY idx"):
            print(f"  [{t['idx']:3}] {t['name'][:70]:70} entry={H(t['entry'])} stack={H(t['stack'])} size={H(t['stack_size']) if t['stack_size'] else '-'} [{t['evidence']}/{t['confidence']}] {t['created_by'][:60]}")
    def rtos(self):
        print("kernel service-call table:")
        for r in self.q("SELECT * FROM syscall_table ORDER BY table_addr"): print(f"  {H(r['entry'])} fc={r['fc']:5} ({'-0x%02x' % -r['fc']}) {r['uitron_name'] or '?':10} {('M19: '+r['m19_name']) if r['m19_name'] else ''}")
        print("objects created in the executed boot:", dict(self.q("SELECT kind, COUNT(*) FROM rtos_objects GROUP BY kind")), " event flags:", self.q1("SELECT COUNT(*) FROM event_flags")[0])
        print("memory pools:"); [print(f"  pool {p['idx']} base {H(p['base'])} size {H(p['size'])} blksz {H(p['blksz'])}") for p in self.q("SELECT * FROM memory_pools ORDER BY idx")]
        print("wrappers:", self.q1("SELECT COUNT(*) FROM syscall_wrappers")[0], "named:", dict(self.q("SELECT name, COUNT(*) FROM syscall_wrappers WHERE name IS NOT NULL GROUP BY name")))
        print("interrupt vectors (non-default):"); [print(f"  vec {v['vector']:3} -> {H(v['target'])} {v['name']}") for v in self.q("SELECT * FROM interrupts WHERE target!=0x100fa348 ORDER BY vector")]
    def boot(self):
        for lm in self.q("SELECT * FROM boot_landmarks ORDER BY seq"): print(f"  {lm['seq']:3} insn#{lm['insn_index']:>9}  {H(lm['site'])} -> {H(lm['target'])}  {lm['name']}")
        t = self.q1("SELECT summary FROM execution_traces WHERE name='boot'")
        if t:
            s = json.loads(t['summary']); print("  stop:", {k: v for k, v in s.get('stop', {}).items() if k != 'regs'}); print("  rtos:", s.get('rtos_counts'), "services:", s.get('n_services'))

    def findings(self, text=None):
        rows = self.q("SELECT * FROM findings WHERE name LIKE ? OR summary LIKE ? OR subsystem LIKE ? ORDER BY id", f"%{text or ''}%", f"%{text or ''}%", f"%{text or ''}%")
        for f in rows: print(f"  {f['id']:9} {f['evidence']:13} {f['confidence']:6} {f['subsystem']:9} {f['name']}")
    def finding(self, fid):
        f = self.q1("SELECT * FROM findings WHERE id=?", fid)
        if not f: print("unknown finding"); return
        for k in f.keys():
            if k != 'fw_id': print(f"  {k:15} {f[k]}")
    def evidence(self, fid):
        for e in self.q("SELECT * FROM evidence WHERE finding_id=? ORDER BY kind", fid): print(f"  {e['kind']:9} {e['ref']}")
    def unknowns(self):
        for u in self.q("SELECT * FROM unknowns ORDER BY id"): print(f"  {u['id']} [{u['subsystem']}] {u['question']}\n       blocks: {u['blocking']}\n       so far: {u['evidence_so_far']}")
    def backlog(self):
        for b in self.q("SELECT * FROM backlog ORDER BY rank"): print(f"  #{b['rank']:2} score {b['score']:5}  {b['unknown_id']}  {b['title']}  (imp {b['importance']} dep {b['dependents']} ev {b['evidence']} lik {b['likelihood']} rel {b['relevance']} eff {b['effort']}) — {b['rationale']}")
    def checks(self):
        for c in self.q("SELECT * FROM checks"): print(f"  [{'PASS' if c['passed'] else 'FAIL'}] {c['name']} {c['detail']}")
    def traces(self):
        for t in self.q("SELECT * FROM execution_traces"): print(f"  {t['name']:12} status={t['status']:12} pcs={t['n_pcs']} edges={t['n_edges']} file={t['file']}\n     boundaries: {t['boundaries'][:300]}")
    def search(self, text):
        for f in self.q("SELECT addr, name, subsystem FROM functions WHERE name LIKE ? ORDER BY addr LIMIT 40", f"%{text}%"): print(f"  function {H(f['addr'])} {f['name']} [{f['subsystem']}]")
        for o in self.q("SELECT addr, name FROM global_objects WHERE name LIKE ? LIMIT 20", f"%{text}%"): print(f"  object   {H(o['addr'])} {o['name']}")
        for s in self.q("SELECT addr, text, n_refs FROM strings WHERE text LIKE ? ORDER BY n_refs DESC LIMIT 25", f"%{text}%"): print(f"  string   {H(s['addr'])} refs={s['n_refs']} {s['text'][:70]!r}")
        for fi in self.q("SELECT id, name FROM findings WHERE name LIKE ? OR summary LIKE ? LIMIT 20", f"%{text}%", f"%{text}%"): print(f"  finding  {fi['id']} {fi['name']}")
    def strings(self, text):
        for s in self.q("SELECT s.addr, s.text, s.n_refs FROM strings s WHERE text LIKE ? ORDER BY n_refs DESC, addr LIMIT 60", f"%{text}%"):
            refs = self.q("SELECT r.fn, f.name FROM string_refs r LEFT JOIN functions f ON f.addr=r.fn WHERE r.str_addr=? LIMIT 6", s['addr'])
            print(f"  {H(s['addr'])} {s['text'][:60]!r:62} <- {', '.join(H(r['fn'])+(' '+r['name'] if r['name'] else '') for r in refs)}")
    def commands(self):
        print("service-script commands (table 0x1079f6b8):")
        for c in self.q("SELECT * FROM script_commands ORDER BY idx"): print(f"  [{c['idx']:2}] {H(c['addr'])} {c['name']:26} risk={c['risk']:42} {c['executed']}")
        print("AUTORUN $ commands (0x1079e73c):")
        for c in self.q("SELECT * FROM autorun_commands ORDER BY idx"): print(f"  [{c['idx']:2}] {c['name']:8} handler {H(c['handler'])}")
    def graph(self, sub, out=None):
        import build_p3ntax_atlas as B
        path = Path(out) if out else HERE / 'atlas_exports' / f'graph_{sub}.dot'
        con = sqlite3.connect(str(DB)); B.Builder.export_dot(B.Builder.__new__(B.Builder), con, sub, path); print("written", path)
    def m21(self, what='tasks'):
        if what == 'tasks':
            for t in self.q("SELECT * FROM m21_tasks ORDER BY id"):
                w = f"{t['wait_kind']} obj={t['wait_obj']} ptn={H(t['wait_ptn']) if t['wait_ptn'] is not None else '-'} tmout={t['wait_tmout']}" if t['wait_kind'] else '-'
                b = self.q1("SELECT name FROM functions WHERE addr=?", t['body']) if t['body'] else None
                print(f"  [{t['id']:3}] pri {t['pri']:2} {t['state']:10} body={H(t['body'])} {(b['name'] if b and b['name'] else ''):28} insns={t['insns']:9} wait={w}  {t['origin'][:48]}")
        elif what == 'sync':
            for x in self.q("SELECT * FROM m21_sync ORDER BY t"): print(f"  t={x['t']:>10} task {x['task']:3} woke from {x['was_kind']} obj {x['was_obj']} ptn {H(x['was_ptn']) if x['was_ptn'] is not None else '-'} value {x['value']}  <- {x['producer_kind']} task {x['producer_task']} pc {H(x['producer_pc'])} {x['hardware_event'] or ''}")
        elif what == 'irq':
            for x in self.q("SELECT * FROM m21_irq ORDER BY vector"): print(f"  vector {x['vector']:3} handler obj {H(x['handler_obj'])} registered by {H(x['caller'])} in fn {H(x['caller_fn'])} (task {x['registering_task']})")
        elif what == 'steps':
            for x in self.q("SELECT * FROM m21_host_steps"): print(f"  {x['step']:40} {x['evidence'][:60]:60} {x['detail'][:80]}")
        elif what == 'transitions':
            for x in self.q("SELECT * FROM m21_transitions ORDER BY count DESC"): print(f"  {x['ev']:24} {x['count']}")
        else:
            for x in self.q("SELECT key, value FROM m21_summary"): print(f"  {x['key']}: {x['value'][:600]}")
    def sql(self, query):
        for r in self.q(query)[:200]: print(tuple(r))


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('cmd'); ap.add_argument('args', nargs='*'); ap.add_argument('--db', default=str(DB)); ap.add_argument('--all', action='store_true')
    a = ap.parse_args(argv); at = Atlas(a.db); c = a.cmd; x = a.args
    table = {'stats': lambda: at.stats(), 'function': lambda: at.function(x[0]), 'fn': lambda: at.function(x[0]), 'callers': lambda: at.callers(x[0]), 'callees': lambda: at.callees(x[0]),
             'services': lambda: at.services(a.all), 'service': lambda: at.service(x[0]), 'memory': lambda: at.memory(x[0]), 'memory-map': lambda: at.memory_map(),
             'subsystem': lambda: at.subsystem(x[0] if x else ''), 'class': lambda: at.klass(x[0]), 'vtable': lambda: at.vtable(x[0]), 'object': lambda: at.obj(x[0]),
             'tasks': lambda: at.tasks(), 'rtos': lambda: at.rtos(), 'boot': lambda: at.boot(), 'findings': lambda: at.findings(x[0] if x else None), 'finding': lambda: at.finding(x[0]),
             'evidence': lambda: at.evidence(x[0]), 'unknowns': lambda: at.unknowns(), 'backlog': lambda: at.backlog(), 'checks': lambda: at.checks(), 'traces': lambda: at.traces(),
             'search': lambda: at.search(x[0]), 'strings': lambda: at.strings(x[0]), 'commands': lambda: at.commands(), 'graph': lambda: at.graph(x[0], x[1] if len(x) > 1 else None),
             'm21': lambda: at.m21(x[0] if x else 'tasks'), 'sql': lambda: at.sql(' '.join(x))}
    if c not in table: print(__doc__); return 1
    table[c](); return 0

if __name__ == '__main__':
    sys.exit(main())
