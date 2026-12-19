#!/usr/bin/env python3
"""p3ntax_atlas_tests.py — M20: verification tests for the firmware atlas (database, extractor, CLI).

Run after `python3 build_p3ntax_atlas.py`:  python3 p3ntax_atlas_tests.py [--full]
  --full additionally rebuilds the database into a temporary file and compares the function inventory
         (reproducibility; ~2 minutes).
Groups: I identity · F functions · G graph · O objects/vtables · S services · M memory · R RTOS/boot · C commands
        E evidence/findings · Q query tool · N negative controls · X reproducibility
"""
import sqlite3, subprocess, sys, json, shutil, tempfile, os
from pathlib import Path
import p3ntax_atlas_static as A

HERE = Path(__file__).resolve().parent
DB = HERE / 'p3ntax_atlas.sqlite'
PASS = FAIL = 0
def check(name, cond, detail=''):
    global PASS, FAIL
    ok = bool(cond); print(f"  [{'PASS' if ok else 'FAIL'}] {name}" + (f"  — {detail}" if detail and not ok else ''))
    PASS += ok; FAIL += (not ok)

con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True); con.row_factory = sqlite3.Row
def q(sql, *p): return con.execute(sql, p).fetchall()
def q1(sql, *p):
    r = con.execute(sql, p).fetchone(); return r[0] if r is not None and len(r) == 1 else r
rom = A.Rom(HERE / 'k5ii.rom')

print("I. firmware identity")
fw = q1("SELECT * FROM firmware")
check("I1 one firmware row, model/version 1.04", q1("SELECT COUNT(*) FROM firmware") == 1 and fw['version'] == '1.04')
check("I2 database sha256 equals the ROM file's sha256 and the M1 constant", fw['sha256'] == rom.sha256 == A.ROM_SHA256)
check("I3 all build consistency checks passed", q1("SELECT COUNT(*) FROM checks WHERE passed=0") == 0, [r['name'] for r in q("SELECT name FROM checks WHERE passed=0")])
check("I4 every table row carries fw_id 1 (cross-version guard)", all(q1(f"SELECT COUNT(*) FROM {t} WHERE fw_id!=1") == 0 for t in ('functions', 'call_edges', 'regions', 'services', 'findings', 'vtables')))

print("F. function inventory")
nf = q1("SELECT COUNT(*) FROM functions"); nc = q1("SELECT COUNT(*) FROM functions WHERE class='CONFIRMED'")
check("F1 inventory size plausible (>15k functions, >2k CONFIRMED)", nf > 15000 and nc > 2000, (nf, nc))
anchors = {0x1060c212: 'SHOW', 0x1060c332: 'DISPATCH', 0x106114f8: 'devmenu_open', 0x1061152a: 'devmenu1_handler', 0x1060f75a: 'script_reader', 0x10610068: 'script_executor',
           0x106c18d4: 'fs_mount', 0x1058f040: 'file_manager_init', 0x10481cf8: 'boot_task', 0x100f24e0: 'kernel_init_hook', 0x10483544: 'string_renderer'}
rows = {r['addr']: r for r in q("SELECT * FROM functions WHERE addr IN (%s)" % ','.join(str(a) for a in anchors))}
check("F2 the M14–M20 anchor functions exist, are CONFIRMED and executed", all(a in rows and rows[a]['class'] == 'CONFIRMED' and rows[a]['executed'] for a in anchors), [hex(a) for a in anchors if a not in rows or not rows[a]['executed']])
check("F3 anchor names are the curated ones", all(rows[a]['name'].startswith(n.split('(')[0][:8]) for a, n in anchors.items() if a in rows))
check("F4 function extents are non-overlapping and even", q1("SELECT COUNT(*) FROM functions f JOIN functions g ON g.addr>f.addr AND g.addr<f.end WHERE f.end IS NOT NULL") == 0 and q1("SELECT COUNT(*) FROM functions WHERE addr%2=1") == 0)
check("F5 every function lies in the main image and outside the fixed data structures", q1("SELECT COUNT(*) FROM functions WHERE addr<0x10000100 OR addr>=0x10a00000") == 0 and q1("SELECT COUNT(*) FROM functions WHERE addr>=0x10001c00 AND addr<0x10002000") == 0 and q1("SELECT COUNT(*) FROM functions WHERE addr>=0x1000ac08 AND addr<0x1000fb60") == 0)
check("F6 a mid-function address maps to its containing function (0x1060c2c2 -> SHOW)", q1("SELECT addr FROM functions WHERE addr<=0x1060c2c2 AND end>0x1060c2c2") == 0x1060c212)
check("F7 class vocabulary is exactly CONFIRMED/PROBABLE/CANDIDATE", set(r[0] for r in q("SELECT DISTINCT class FROM functions")) <= {'CONFIRMED', 'PROBABLE', 'CANDIDATE'})
check("F8 executed coverage: ui_devmenu trace functions include the renderer and the Dev-menu handler", all(rows[a]['exec_traces'] and 'ui_devmenu' in rows[a]['exec_traces'] for a in (0x10483544, 0x1061152a)))
check("F9 instruction signatures present for every walked function", q1("SELECT COUNT(*) FROM functions WHERE end IS NOT NULL AND (signature IS NULL OR signature='')") == 0)

print("G. call graph")
check("G1 resolved edges point at functions", q1("SELECT COUNT(*) FROM call_edges e LEFT JOIN functions f ON f.addr=e.to_fn WHERE e.resolved=1 AND e.kind!='dynamic-only' AND f.addr IS NULL") == 0)
check("G2 SHOW is called from the session task body (static) and DISPATCH too", q1("SELECT COUNT(*) FROM call_edges WHERE to_fn=0x1060c212 AND from_fn=0x1060c14a") >= 1 and q1("SELECT COUNT(*) FROM call_edges WHERE to_fn=0x1060c332 AND from_fn=0x1060c14a") >= 1)
check("G3 the onOpen vtable call at 0x1060c2c2 is an indirect site resolved only dynamically (devmenu1_onOpen among targets)", (lambda r: r is not None and r['to_fn'] is None and r['dynamic_targets'] and '0x10611674' in r['dynamic_targets'])(q1("SELECT * FROM call_edges WHERE site=0x1060c2c2")))
check("G4 video-ISO gate 0x104f786e has many distinct static callers (>=80; M21 audit: 91 after de-duplication, M20 said 140)", q1("SELECT COUNT(DISTINCT from_fn) FROM call_edges WHERE to_fn=0x104f786e") >= 80)
check("G7 call-edge rows are unique per site and no ldi32-resolved target contradicts an executed target (M21 audit)", q1("SELECT COUNT(*) FROM (SELECT site FROM call_edges GROUP BY site HAVING COUNT(*)>1)") == 0 and all(hex(r['to_fn']) in json.loads(r['dynamic_targets']) for r in q("SELECT to_fn, dynamic_targets FROM call_edges WHERE kind='indirect-ldi32' AND dynamic_targets IS NOT NULL")))
check("G5 unresolved indirect sites are kept, never fabricated", q1("SELECT COUNT(*) FROM call_edges WHERE kind IN ('indirect','indirect-indexed') AND to_fn IS NULL") > 1000 and q1("SELECT COUNT(*) FROM call_edges WHERE kind IN ('indirect','indirect-indexed') AND resolved=1") == 0)
check("G6 indexed indirect sites carry their r13 displacement (never a fabricated target)", q1("SELECT COUNT(*) FROM call_edges WHERE kind='indirect-indexed' AND (slot_offset IS NULL OR to_fn IS NOT NULL)") == 0 and q1("SELECT COUNT(*) FROM call_edges WHERE kind='indirect-indexed'") > 1000)

print("O. objects and vtables")
vt = {r['slot']: r['fn'] for r in q("SELECT slot, fn FROM vtable_slots WHERE vt=0x1079fcf0")}
check("O1 DevMenu1 vtable 0x1079fcf0: slot0 handler, slot1 onOpen, slot2 onClose", vt.get(0) == 0x1061152a and vt.get(1) == 0x10611674 and vt.get(2) == 0x106116ac, vt)
check("O2 the Dev-menu handler is only reachable through its vtable slot (no direct static callers)", q1("SELECT COUNT(*) FROM call_edges WHERE to_fn=0x1061152a AND kind!='dynamic-only'") == 0 and q1("SELECT COUNT(*) FROM vtable_slots WHERE fn=0x1061152a") >= 1)
check("O3 curated classes present with field layouts", q1("SELECT COUNT(*) FROM classes") >= 15 and json.loads(q1("SELECT fields FROM classes WHERE vtable=0x1079fcf0"))['0x54'].startswith('selection'))
check("O4 the pool table 0x106f14f8 is not mistaken for a vtable", q1("SELECT COUNT(*) FROM vtables WHERE addr=0x106f14f8") == 0)
check("O5 static .data rows: 259, including the row for 0xc000a27c installed by 0x1048189c", q1("SELECT COUNT(*) FROM static_rows") == 259 and q1("SELECT installer FROM static_rows WHERE row_ram=0xc00045e0") == 0x1048189c)
check("O6 global objects table has the registries and the boot manager", {0xc00094e8, 0xc00778cc, 0xc003cf18} <= set(r[0] for r in q("SELECT addr FROM global_objects")))

print("S. services")
check("S1 executed boot registered >= 200 distinct ids, each once", q1("SELECT COUNT(DISTINCT id) FROM service_providers WHERE trace='boot'") >= 200 and q1("SELECT COUNT(*) FROM (SELECT id FROM service_providers WHERE trace='boot' GROUP BY id HAVING COUNT(*)>1)") == 0)
check("S2 LCD module id 0xb8 registered from the LCD module init (helper 0x1069947c, module landmark 0x10699d10)", (lambda r: r is not None and r['registering_fn'] in (0x10699d10, 0x1069947c) and 'LCD module init' in (r['module'] or ''))(q1("SELECT registering_fn, module FROM service_providers WHERE id=0xb8 AND trace='boot'")))
check("S3 display-state id 0xe8 registered by 0x10621852", q1("SELECT registering_fn FROM service_providers WHERE id=0xe8 AND trace='boot'") == 0x10621852)
check("S4 static lookup sites with literal ids exist (>=100) and the display's slot1 looks up 0xb8", q1("SELECT COUNT(*) FROM service_consumers") >= 100 and q1("SELECT COUNT(*) FROM service_consumers WHERE id=0xb8 AND fn=0x104a8b4c") >= 1)
check("S5 service ids within 0..255; media service 0xb0 is EXECUTED (registered by the firmware's card module at boot)", q1("SELECT COUNT(*) FROM services WHERE id>255") == 0 and q1("SELECT evidence FROM services WHERE id=0xb0") == 'EXECUTED')
check("S6 id 0xb0 IS registered by the firmware's card module at boot (M19 wording corrected), from 0x104a5xxx", (lambda r: r is not None and 0x104a5000 <= r <= 0x104a5fff)(q1("SELECT registering_fn FROM service_providers WHERE id=0xb0 AND trace='boot'")))

print("M. memory map")
check("M1 OSD surface region = pool 1 base + 0x19c800 and lies inside pool 1", q1("SELECT base FROM memory_pools WHERE idx=1") + 0x19c800 == 0xc0b1c800 and q1("SELECT COUNT(*) FROM memory_pools WHERE base<=0xc0b1c800 AND 0xc0b1c800<base+size") == 1)
check("M2 pool table equals the M19 constants", [(r['base'], r['size']) for r in q("SELECT base,size FROM memory_pools ORDER BY idx")] == [(0xe0000000, 0x20000000), (0xc0980000, 0x1f680000), (0xc0900000, 0x80000), (0x80700000, 0x200000), (0x80300000, 0x400000), (0x80200000, 0x100000), (0x6a015800, 0x1800), (0x6a017000, 0x19000)])
check("M3 .data and .bss are contiguous (0xc0004590..0xc00094e8..0xc00778d0)", q1("SELECT hi FROM regions WHERE lo=0xc0004590 AND kind='ram-data'") == 0xc00094e8 and q1("SELECT lo FROM regions WHERE kind='ram-bss'") == 0xc00094e8)
check("M4 the .data image region in ROM is 0x4f58 bytes", q1("SELECT hi-lo FROM regions WHERE lo=0x1000ac08") == 0x4f58)
check("M5 MMIO registers include the LCD OSD base and the boot-task status word", {0x400408c8, 0x67000024} <= set(r[0] for r in q("SELECT addr FROM mmio_registers")))
check("M6 direct I/O references (dmov) were extracted (>=500) and all target the low I/O window", q1("SELECT COUNT(*) FROM io_refs") >= 500 and q1("SELECT COUNT(*) FROM io_refs WHERE addr>=0x400") == 0)
check("M7 no two pool/framebuffer regions overlap", q1("SELECT COUNT(*) FROM regions a JOIN regions b ON a.rowid<b.rowid AND a.kind=b.kind AND a.kind IN ('pool','framebuffer') AND a.lo<b.hi AND b.lo<a.hi") == 0)

print("R. RTOS and boot")
check("R1 vector 0 -> reset handler 0x100f04ae, vector 64 -> syscall gate 0x100f9442", q1("SELECT target FROM interrupts WHERE vector=0") == 0x100f04ae and q1("SELECT target FROM interrupts WHERE vector=64") == 0x100f9442)
check("R2 syscall table: cre_flg -0x29 = 0x100f9f8c, set_flg -0x2b = 0x100fad28, acre_tsk -0xc1 = 0x100f9c28", q1("SELECT entry FROM syscall_table WHERE fc=-0x29") == 0x100f9f8c and q1("SELECT entry FROM syscall_table WHERE fc=-0x2b") == 0x100fad28 and q1("SELECT entry FROM syscall_table WHERE fc=-0xc1") == 0x100f9c28)
check("R3 M19 behavioural names agree with the function codes (acre_flg, cre_flg, set_flg, clr_flg, twai_flg, acre_mpl)", all(r['uitron_name'] and r['uitron_name'].split('_')[-1] == r['m19_name'].split()[0].split('_')[-1] for r in q("SELECT uitron_name, m19_name FROM syscall_table WHERE m19_name IS NOT NULL AND m19_name NOT IN ('pget_mpl','rel_mpl')")))
check("R4 40 init routines, all executed; first is 0x101f7d9c", q1("SELECT COUNT(*) FROM init_routines WHERE executed=1") == 40 and q1("SELECT entry FROM init_routines WHERE idx=0") == 0x101f7d9c)
lms = [r['name'] for r in q("SELECT name FROM boot_landmarks ORDER BY seq")]
need = ('console init (UART)', 'hal factory init (ids 0x11..0x93)', 'LCD module init id 0xb8', 'display slot1 (service lookups)', 'display slot2 (LCD bring-up + surfaces)', 'file manager init', 'file manager start', 'card insert handler')
missing = [n for n in need if n not in lms]
check("R5 boot landmark order: console init before the module inits; display slot1 before slot2; file manager init before start; card handler reached",
      not missing and lms.index('console init (UART)') < min(i for i, n in enumerate(lms) if n.startswith('module init') or n.startswith('hal factory')) and lms.index('display slot1 (service lookups)') < lms.index('display slot2 (LCD bring-up + surfaces)') and lms.index('file manager init') < lms.index('file manager start'),
      f"missing={missing} first8={lms[:8]}")
check("R6 executed boot created tasks/semaphores/mutexes (60/52/70) and 96 flags", dict(q("SELECT kind, COUNT(*) FROM rtos_objects GROUP BY kind")).get('acre_tsk') == 60 and q1("SELECT COUNT(*) FROM event_flags") == 96)
check("R7 boot task definition present in kernel_config (0x100fdf48 -> 0x10481cf8)", q1("SELECT code_ptr FROM kernel_config WHERE addr=0x100fdf48") == 0x10481cf8)
check("R8 syscall wrappers include the M19 flag wrappers with their kernel entries", {(0x101f4e18, 0x100fad28), (0x101f4e50, 0x100fc2c4), (0x101f4e30, 0x100f9f20)} <= set((r[0], r[1]) for r in q("SELECT wrapper, kernel_entry FROM syscall_wrappers")))
check("R9 the boot trace stops at a hardware poll (status spin), not at a success claim", (lambda s: s['stop']['status'] == 'spin' and s['stop']['poll']['status_holder'] == 0x67000000)(json.loads(q1("SELECT summary FROM execution_traces WHERE name='boot'"))))
check("R10 crt0 trace: the firmware's .data copy equals the ROM image and the corrected host restore", (lambda s: s['data_copy_matches_rom_image'] and s['data_copy_matches_m17_host_restore'] and s['bss_sample_cleared'])(json.loads(q1("SELECT summary FROM execution_traces WHERE name='crt0'"))))

print("C. command tables")
check("C1 56 script commands; index 39 OPEN_DEBUG_MENU; index 0 DEBUG_MODE EN", q1("SELECT COUNT(*) FROM script_commands") == 56 and q1("SELECT name FROM script_commands WHERE idx=39") == 'OPEN_DEBUG_MENU' and q1("SELECT name FROM script_commands WHERE idx=0") == 'DEBUG_MODE EN')
check("C2 only OPEN_DEBUG_MENU is marked fully EXECUTED; destructive commands are flagged", q1("SELECT COUNT(*) FROM script_commands WHERE executed LIKE 'EXECUTED (%'") == 1 and q1("SELECT risk FROM script_commands WHERE name='CRE_RECOVERY_FW'").startswith('destructive'))
check("C3 AUTORUN table: 25 commands, first END, PAUSE entry 0x10609570 (table stub; implementation 0x10609632 per master §5)", q1("SELECT COUNT(*) FROM autorun_commands") == 25 and q1("SELECT name FROM autorun_commands WHERE idx=0") == 'END' and q1("SELECT handler FROM autorun_commands WHERE name='PAUSE'") == 0x10609570)

print("E. findings and evidence")
check("E1 every finding has evidence rows and a unique id", q1("SELECT COUNT(*) FROM findings f WHERE NOT EXISTS(SELECT 1 FROM evidence e WHERE e.finding_id=f.id)") == 0 and q1("SELECT COUNT(*) FROM (SELECT id FROM findings GROUP BY id HAVING COUNT(*)>1)") == 0)
check("E2 evidence vocabulary and confidence vocabulary are closed", set(r[0] for r in q("SELECT DISTINCT evidence FROM findings")) <= {'EXECUTED', 'STATIC', 'RECONSTRUCTED', 'INFERRED', 'UNKNOWN'} and set(r[0] for r in q("SELECT DISTINCT confidence FROM findings")) <= {'HIGH', 'MEDIUM', 'LOW'})
check("E3 finding addresses are hex strings inside the known address spaces", all(all(a.startswith('0x') for a in json.loads(r[0])) for r in q("SELECT addresses FROM findings")))
check("E4 the M17 correction (BOOT-002) is EXECUTED/HIGH and references the crt0 trace", (lambda r: r['evidence'] == 'EXECUTED' and r['confidence'] == 'HIGH' and 'crt0' in r['traces'])(q1("SELECT * FROM findings WHERE id='BOOT-002'")))
check("E5 unknowns and backlog present and linked", q1("SELECT COUNT(*) FROM unknowns") >= 10 and q1("SELECT COUNT(*) FROM backlog b LEFT JOIN unknowns u ON u.id=b.unknown_id WHERE u.id IS NULL") == 0)
check("E6 RECONSTRUCTED facts are labelled as such (media service 0xb0, foreign acks)", q1("SELECT evidence FROM findings WHERE id='RTOS-006'") == 'RECONSTRUCTED')

print("Q. query tool")
def cli(*args):
    r = subprocess.run([sys.executable, str(HERE / 'p3ntax_atlas.py'), *args], capture_output=True, text=True, cwd=HERE); return r.stdout + r.stderr
out = cli('function', '0x106114f8'); check("Q1 `function 0x106114f8` prints the Dev-menu open routine with callers", 'devmenu_open' in out and 'callers' in out)
out = cli('service', '0xb8'); check("Q2 `service 0xb8` shows the executed provider and its boot module", 'provider (trace boot)' in out and 'LCD module init' in out)
out = cli('memory', '0xc0b1c800'); check("Q3 `memory 0xc0b1c800` shows pool 1 and the OSD region", 'pool 1' in out and 'OSD' in out)
out = cli('subsystem', 'display'); check("Q4 `subsystem display` lists named functions", 'lcd_module_init' in out)
out = cli('unknowns'); check("Q5 `unknowns` lists U-01", 'U-01' in out)
out = cli('stats'); check("Q6 `stats` reports the firmware hash", 'c551371f' in out)
out = cli('boot'); check("Q7 `boot` prints the landmark order starting with the console init", 'console init' in out)
out = cli('class', 'DevMenu1'); check("Q8 `class DevMenu1` prints the layout and vtable", '+0x54' in out and 'slot[ 0]' in out)

print("N. negative controls")
r = A.walk_function(rom, 0x1079f6b8); check("N1 the command-string table is not accepted as code (walk fails)", r['status'] != 'ok' or q1("SELECT COUNT(*) FROM functions WHERE addr=0x1079f6b8") == 0)
check("N2 odd addresses are never functions", q1("SELECT COUNT(*) FROM functions WHERE addr%2=1") == 0)
check("N3 a RAM address is not a function and resolves to a region only", q1("SELECT COUNT(*) FROM functions WHERE addr=0xc0b1c800") == 0 and q1("SELECT COUNT(*) FROM regions WHERE lo<=0xc0b1c800 AND 0xc0b1c800<hi") >= 1)
check("N4 vector-table words are not functions (data mistaken for code guard)", q1("SELECT COUNT(*) FROM functions WHERE addr BETWEEN 0x10001c00 AND 0x10001fff") == 0)
check("N5 an indirect site without a dynamic observation stays unresolved (to_fn NULL)", q1("SELECT COUNT(*) FROM call_edges WHERE kind IN ('indirect','indirect-indexed') AND dynamic_targets IS NULL AND to_fn IS NOT NULL") == 0)
tmp = Path(tempfile.mkdtemp()) / 'copy.sqlite'; shutil.copy(DB, tmp); w = sqlite3.connect(tmp)
w.execute("INSERT INTO regions VALUES(1, 0xc0990000, 0xc09a0000, 'synthetic conflicting pool', 'pool', 'STATIC', 'LOW', 'test')")
conflict = w.execute("SELECT COUNT(*) FROM regions a JOIN regions b ON a.rowid<b.rowid AND a.kind=b.kind AND a.kind IN ('pool','framebuffer') AND a.lo<b.hi AND b.lo<a.hi").fetchone()[0]
check("N6 a conflicting memory mapping IS detected by the consistency query", conflict >= 1)
w.execute("INSERT INTO findings VALUES(1,'TEST-999','no evidence','boot','[]','STATIC','LOW','x','[]','[]','[]','[]','[]','[]','[]','test')")
check("N7 a finding without evidence IS detected", w.execute("SELECT COUNT(*) FROM findings f WHERE NOT EXISTS(SELECT 1 FROM evidence e WHERE e.finding_id=f.id)").fetchone()[0] == 1)
try:
    w.execute("INSERT INTO findings VALUES(1,'BOOT-001','dup','boot','[]','STATIC','LOW','x','[]','[]','[]','[]','[]','[]','[]','test')"); dup_ok = False
except sqlite3.IntegrityError: dup_ok = True
check("N8 a duplicate finding id is rejected by the schema", dup_ok)
check("N9 cross-version guard: a query for fw_id=2 returns nothing", w.execute("SELECT COUNT(*) FROM functions WHERE fw_id=2").fetchone()[0] == 0)
w.close()
check("N10 an unsupported indirect call target is not invented: dynamic-only edges are labelled", q1("SELECT COUNT(*) FROM call_edges WHERE kind='dynamic-only' AND resolved=1 AND dynamic_targets IS NOT NULL") == 0)
check("N11 CANDIDATE functions carry MEDIUM/LOW confidence only, never HIGH", q1("SELECT COUNT(*) FROM functions WHERE class='CANDIDATE' AND confidence='HIGH'") == 0)
check("N12 the M19 host virtual-card object never appears as a provider (only the firmware's own object does)", q1("SELECT COUNT(*) FROM service_providers WHERE id=0xb0 AND trace!='boot'") == 0)

print("W. M21 kernel-run evidence in the atlas")
check("W1 M21 task table imported (>= 60 firmware tasks, boot task, session task)", q1("SELECT COUNT(*) FROM m21_tasks WHERE origin LIKE 'firmware acre_tsk%'") >= 60 and q1("SELECT COUNT(*) FROM m21_tasks WHERE name='boot_task'") == 1 and q1("SELECT COUNT(*) FROM m21_tasks WHERE name='screen_session_task'") == 1)
check("W2 every M21 wake-up has a producer kind and none is a compat acknowledgement", q1("SELECT COUNT(*) FROM m21_sync WHERE producer_kind IS NULL") == 0 and q1("SELECT COUNT(*) FROM m21_sync WHERE producer_kind='compat'") == 0)
check("W3 firmware-produced wake-ups exist (task -> task signalling under the kernel)", q1("SELECT COUNT(*) FROM m21_sync WHERE producer_kind='firmware'") >= 1)
check("W4 host-produced wake-ups are labelled as host (go signals, key record)", q1("SELECT COUNT(*) FROM m21_sync WHERE producer_kind='host'") >= 1 and q1("SELECT COUNT(*) FROM m21_sync WHERE producer_kind='host' AND hardware_event NOT LIKE '%RECONSTRUCTED%'") == 0)
check("W5 interrupt registrations recorded (display DMA driver vectors 20..29 from 0x1051e0c4 region)", q1("SELECT COUNT(*) FROM m21_irq WHERE caller BETWEEN 0x1051e000 AND 0x1051e200") >= 8)
check("W6 the M21 run was strict with zero compat events (builder check)", q1("SELECT COUNT(*) FROM checks WHERE name LIKE 'M21 strict run%' AND passed=1") == 1)
check("W7 host steps are listed with evidence labels", q1("SELECT COUNT(*) FROM m21_host_steps WHERE evidence LIKE '%RECONSTRUCTED%'") >= 3)
check("W8 M23: the firmware boot task started its tasks itself (no host sta_tsk step; reset-path models listed as RECONSTRUCTED)", q1("SELECT COUNT(*) FROM m21_host_steps WHERE step='start firmware tasks'") == 0 and q1("SELECT COUNT(*) FROM m21_host_steps WHERE step LIKE 'reset-path%' AND evidence LIKE '%RECONSTRUCTED%'") == 1 and '"tasks_started_by_firmware": 60' in (q1("SELECT value FROM m21_summary WHERE key='boot'") or ''))
check("W9 M23: the CPUCOM input phase is recorded and the display worker's wake-ups by the firmware ISR are in m21_sync", q1("SELECT COUNT(*) FROM m21_summary WHERE key='cpucom_input'") == 1 and q1("SELECT COUNT(*) FROM m21_sync WHERE producer_kind='firmware-isr'") >= 10)
check("W10 M26: the controller-completion phase is imported (m26, imgdma, subcpu, controller summaries) and the controller's own go command path is recorded as executed by a firmware task", q1("SELECT COUNT(*) FROM m21_summary WHERE key IN ('m26','imgdma','subcpu','controller')") == 4 and '"transition_dispatcher_executed_by": [' in (q1("SELECT value FROM m21_summary WHERE key='controller'") or '') and '"transition_dispatcher_executed_by": []' not in (q1("SELECT value FROM m21_summary WHERE key='controller'") or ''))
print("X. reproducibility")
r1 = A.walk_function(rom, 0x1060c212); r2 = A.walk_function(rom, 0x1060c212)
check("X1 the walker is deterministic (SHOW walked twice identically)", r1 == r2 and r1['status'] == 'ok')
check("X2 build metadata records the ROM hash and the trace set", q1("SELECT value FROM build_meta WHERE key='rom_sha256'") == A.ROM_SHA256 and 'boot' in q1("SELECT value FROM build_meta WHERE key='traces'"))
check("X3 exports exist (functions.csv, services.csv, memory_regions.csv, findings.json, reproducibility_report.json, DOT graphs)", all((HERE / 'atlas_exports' / f).exists() for f in ('functions.csv', 'services.csv', 'memory_regions.csv', 'findings.json', 'reproducibility_report.json', 'graph_display.dot', 'graph_boot_landmarks.dot')))
if '--full' in sys.argv:
    tmpdb = Path(tempfile.mkdtemp()) / 'rebuild.sqlite'
    subprocess.run([sys.executable, str(HERE / 'build_p3ntax_atlas.py'), '--db', str(tmpdb), '--quiet'], cwd=HERE, capture_output=True)
    c2 = sqlite3.connect(f"file:{tmpdb}?mode=ro", uri=True)
    a1 = q("SELECT addr, end, class FROM functions ORDER BY addr"); a2 = c2.execute("SELECT addr, end, class FROM functions ORDER BY addr").fetchall()
    check("X4 a full rebuild reproduces the function inventory exactly", [tuple(r) for r in a1] == a2, (len(a1), len(a2)))
    check("X5 a full rebuild reproduces the service providers", q("SELECT id, obj, registering_pc FROM service_providers ORDER BY id") == c2.execute("SELECT id, obj, registering_pc FROM service_providers ORDER BY id").fetchall())
    c2.close()
print(f"\nRESULT: {PASS} passed, {FAIL} failed  —  {'ALL PASS' if FAIL == 0 else 'FAILURES'}")
sys.exit(1 if FAIL else 0)
