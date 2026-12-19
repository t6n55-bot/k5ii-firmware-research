# K5II — Service registry architecture (M20)

Labels **EXECUTED / STATIC / RECONSTRUCTED / INFERRED / UNKNOWN**. Database: `python3 p3ntax_atlas.py services [--all]`,
`service 0xb8`; tables `services`, `service_providers` (executed registrations with the registering code and the boot
module that was running), `service_consumers` (static lookup sites with a literal id), `service_sites`; export
`atlas_exports/services.csv`; findings SVC-001..003.

## 1. Mechanism (EXECUTED, M16/M20)

* **Registry** `0xc00094e8`: 256 records × 12 bytes `{used, id, obj}` — the first word of `.bss` (zeroed by crt0).
* **Construction**: `registry_create 0x101f3f0e` (123 static references: every module gets the registry pointer).
* **Registration**: `register_service(obj, id) 0x101f3daa` (47 static references) / `0x101f3eaa` (5) →
  `registry_register(reg, id, obj) 0x101f3f40`.
* **Lookup**: `registry_find(reg, id) 0x101f3f7a` (250 static references; 242 sites with a literal id in `service_consumers`).
* **Lifetime**: registered once, never removed in any executed path; **no duplicate registration** in the executed boot
  (checked); ids are plain integers, names are not stored anywhere in ROM.
* A second structure, the **global object registry** `0xc00778cc` (push `0x106f0b6a`, 471 callers; walker `0x106f0b2e`
  dead), lists every framework object (227 pushes during the init routines) and is unrelated to service lookup.

## 2. Executed provider map (trace `boot`, 220 ids)

| ids | registering code | boot module (landmark running) | notes |
|---|---|---|---|
| `0x11..0x93` (131 ids) | loop `0x1067d06e` | hal factory init `0x1067d4c4` | hardware-abstraction objects (GPIO/timer/sensor drivers per M16) |
| `0x00..0x0b` | `0x10682cb0` | module init `0x10683122` | |
| `0x0e, 0x0f, 0x10` | `0x1068350c` | module init `0x10683122` | |
| `0x95, 0x96` / `0x97..0x9a` | `0x1067f7ae` / `0x1067fdd8` | module init `0x106804fe` | 0x95 is a card-insert-handler dependency (M19) |
| `0x9b..0xa6` | `0x10683e9c` | module init `0x106844dc` | |
| `0xa7..0xae` | `0x10681242` | module init `0x10681a1a` | |
| `0xb4` / `0xb5` | `0x10680f46` / `0x10680928` | module init `0x10680dc6` | |
| `0xbf` | `0x10681fb2` | module init `0x1068262c` | |
| `0xc3..0xc7` | `0x10684f76` | module init `0x10685c6a` | |
| `0xc9, 0xca` | `0x106b8f66` | (storage area) | |
| `0xcb..0xcf` / `0xd0, 0xd1` / `0xd2..0xe1` | `0x10698272` / `0x106983d8` / `0x10698470` | driver init `0x10698272` | |
| `0xe7` | `0x1068620e` | module init `0x10686654` | |
| `0xe3` / `0xe5, 0xe6` | `0x1061c8a4` / `0x1061e242` | those inits themselves | |
| `0xb1, 0xe2, 0xb2, 0xb3` | `0x1069f2d8` | LCD driver init | display consumers (slot1) |
| `0xb8` | `0x1069947c` | LCD module init `0x10699d10` | |
| `0xe8` | `0x10621852` | display state init | |
| `0xb0` | `0x104a5162` | card module | **the firmware registers its media-service object at boot** (M19 said "after the SD host controller identifies a card" — corrected: the object exists at boot, readiness is checked at mount); M19 substituted a host object for it |
| `0xe4` | `0x104a528e` | card module | |
| `0xb6` / `0xb9` / `0xc0` | `0x10482d52` / `0x105ee668` / `0x10489946` | | |

Ids with executed providers but no curated role are listed in `services` with evidence EXECUTED and no name — the brief
forbids naming them from the number alone. Ids never registered in the executed boot (e.g. `0x0c, 0x0d, 0x94, 0xaf,
0xb7, 0xba..0xbe, 0xc1, 0xc2, 0xc8, 0xe9..`) are either registered by later phases/tasks or unused: UNKNOWN.

## 3. Consumers (STATIC)

242 lookup sites carry a literal id. Frequently looked-up ids in executed paths: `0xb8, 0xb1, 0xb2, 0xb3, 0xe2, 0xe8, 0x29`
(display slot1 `0x104a8b4c`), `0xb0` (storage init `0x106c1d32`, mount `0x106c18d4`), `0x54, 0x95` (card insert handler
`0x104b3880`), `0x29`. Use `service <id>` to list the sites and `function <fn>` for their callers. Lookups whose id is
computed (not a literal) are recorded in `service_sites` with `service_id = NULL` (count in `stats`).

## 4. Dependency ordering (EXECUTED)

The boot task's phases register providers before the consumers resolve them: display slot1 runs after the LCD module and
driver inits; the file manager init runs after the card module registered `0xb0`. The M16 host order
(`p3ntax_lcd.CHAIN/HOLDERS`, chosen by NULL-lookup logging) matches the firmware's order in every pair the harness needed;
it stays in the code as a documented RECONSTRUCTED fallback for the standalone display harness.

## 5. Missing providers in the emulated paths

SHOW mode 2's `0x1049de88` call goes through a NULL service object (M18) — the id it looks up is registered by a phase the
boot trace does not reach (the task blocks on hardware first), or by a task. `0xb0` in the M19 harness was the host card.

## 6. Priorities

Resolve the roles of the **131 hal-factory ids** (0x11..0x93) by their object vtables (each registered object's class is
visible in the trace: `service_providers.obj` → vtable via `object <addr>`); map the ids the display and storage consumers
request first; then the ids used by the capture/movie code (`callers 0x104f786e` → functions → `service_sites`).
