#!/usr/bin/env python3
"""p3ntax_hwmodels.py — M23: labelled hardware models for the reset-time kernel driver path (RECONSTRUCTED, each a stated
hypothesis derived from a firmware poll loop; nothing here is datasheet knowledge).

ResetHwModel hooks the emulator's memory and provides:
  * I/O command blocks 0x40+0x10*k (+0x0 control, +0xe command/status halfword): bit 2 of +0xe reads as set after a
    write ("command accepted") — loops 0x100f0ebc.., 0x100f2086.. (M23).
  * GPIO byte 0x5a8 bit 0 reads 1 (a ready/presence input tested by 0x100f0d50 before the kernel driver init proceeds).
  * unit 0x40070000: the halfword at +0xa echoes bits written to +0x38 (0x2000 polled by 0x100f0304) and +0x30 (0x4000).
  * system timer 0x67000000: status word +0x24 bit 17 reads 1 while control halfword +0x2c bit 0 is set (the boot task's
    poll 0x104a3672 and the kernel's own test 0x100f222e).
Every model keeps a log of the accesses it answered so the trace can show exactly which reads were modelled.
"""
class ResetHwModel:
    # peripheral status bytes the boot task polls for a "ready" bit (byte address -> bit mask); each entry names the firmware
    # poll that found it.  Hypothesis: the bit is a device-ready/acknowledge status that real hardware raises by itself.
    READY_BITS = {0x5c005000: 0x01,   # hal accessor 0x106821bc (obj+0x18 -> 0x5c005000) polled from 0x10489c10/0x10489d96 (boot task, after the timer)
                  0x5ae: 0xf8,        # M25: GPIO port 0x5ae bits 3..7 (pin objects 0xc0401e40..0xc0401f00) polled by the board-test worker 0x105d2964: 'power/device ready' inputs read 1
                  0x5a0: 0x1f,        # M27: GPIO 0x5a0 bits 0..4 = five main-CPU switch inputs (pin objects 0xc04009a0.., ids 0x11..0x15) merged by the input task's record builder 0x104b7cee into the switch image (byte 0 bit 6 and byte 3 bits 0..3 = key 6 and the four-way pad 0x11..0x14, active-low): a high pin = released (M27 run comparison: pins low -> 0xbf/0xf0, pins high -> 0xff/0xff)
                  0x5b0: 0x08}        # M25: board-test strap (pin object 0xc0402140 = test object 0xc0458010+0x20, read by 0x105d254e for the controller 0x105e58d2): 1 = not asserted -> normal power-on path instead of BOARD TEST
    # M26: byte +0x2f of the timer unit is a self-clearing trigger: the system object's delay routine 0x104a2292 sets bit 0 through
    # 0x104a3b9a and spins in 0x104a3bc0 until it reads 0 (the storage server task 5 sat in that loop for 74 M instructions).
    # Hypothesis: a one-shot countdown whose 'running' bit the hardware clears on expiry; the model clears it after ONESHOT_POLLS
    # reads (the real delay is UNKNOWN; the firmware does nothing else while it waits).
    # M27: switch inputs read through the hal pin reader 0x1067d1d0 (pin object +0x10 = port, +0x1c = mask): GPIO 0x5a3 bits 5..7 = pin
    # ids 0x29/0x2b/0x2a at input object +0x80/+0x84/+0x88 -> switch-image byte 11 bits 0..2 (keys 0x2c..0x2e); the input task's
    # builder clears the image bit when the pin reads low and the controller's classification 0x105eafac treats a clear bit of key
    # 0x2d as 'held at power-on' (-> the version-display path).  Hypothesis: these are lever switches idle high.
    PIN_BITS = {0x5a3: 0xa0}     # bits 5 and 7 (pin ids 0x29/0x2b -> keys 0x2c/0x2d) read high; bit 6 (id 0x2a -> key 0x2e) stays low: the reset-time kernel driver (M23, 0x100f0d50) and the CPUCOM bring-up need it low (raising it made the link fail: info byte 0 = 0, 'Handshake NG')
    ONESHOT_POLLS = 8
    gpio_script = ()        # M38: [(t_insns, bits of GPIO 0x5a0 to read low)] — scripted presses of the main-CPU switch pins (RECONSTRUCTED)
    gpio_log = []
    def __init__(self, h, enable=('ioblk', 'gpio5a8', 'u40070000', 'timer', 'ready_bits')):
        import os as _os
        self.h = h; self.enable = set(enable); self.cmd = {}; self.echo = {}; self.log = []; self.answers = {}; self.oneshot = {}; self.oneshots = 0; self.units = set()
        # K-5 IIs hand-off (2026-11-22) §2.4: P3NTAX_RESET_MODELS_OFF="gpio5a8,..." drops named models (gpio5a8 off = 0x5a8 bit 0 reads 0:
        # the raw-sector recovery branch of the reset loader 0x100f0ca4 is skipped by its second condition); every byte/halfword write to the
        # FR low I/O area (< 0x1000) is logged per address for a port-write diff between runs (self.port_writes, summary 'port_writes').
        for name in (_os.environ.get('P3NTAX_RESET_MODELS_OFF') or '').split(','):
            self.enable.discard(name.strip())
        self.port_writes = {}
        orig_rd = h.cpu.mem.rd; orig_wr = h.cpu.mem.wr; m = self
        def rd(a, sz):
            if 'ioblk' in m.enable and sz == 2 and a < 0x100 and (a & 0xf) == 0xe: v = m.cmd.get(a, 0) | 0x4; m._ans('ioblk', a, v); return v
            if 'gpio5a8' in m.enable and a == 0x5a8 and sz == 1: v = orig_rd(a, sz) | 1; m._ans('gpio5a8', a, v); return v
            if 'u40070000' in m.enable and sz == 2 and 0x40060000 <= a < 0x40100000 and (a & 0xffff) == 0xa:
                unit = a & 0xffff0000; v = 0
                for addr, val in m.echo.items():
                    if addr & 0xffff0000 == unit: v |= val
                v &= 0xffff; m._ans('u4000x000a', a, v); return v
            if 'ready_bits' in m.enable and a in m.READY_BITS and sz == 1:
                v = orig_rd(a, sz) | m.READY_BITS[a]
                if a == 0x5a0 and m.gpio_script:                    # M38: scripted main-CPU keys (four-way pad / key 6 are GPIO 0x5a0 pins, M27): bits cleared from instruction count t on
                    kk = getattr(h, '_kernel', None); t = kk.t if kk else 0; clear = 0
                    for t0, mask in m.gpio_script:
                        if (kk.script_due(t0, kk) if (kk is not None and hasattr(kk, 'script_due')) else t >= t0): clear = mask
                    v &= ~clear & 0xff
                    if clear and len(m.gpio_log) < 200: m.gpio_log.append((t, h.cpu.pc, v))
                m._ans('ready_bit', a, v); return v
            if 'ready_bits' in m.enable and a in m.PIN_BITS and sz == 1 and 0x1067d1d0 <= h.cpu.pc < 0x1067d1e4:
                v = orig_rd(a, sz) | m.PIN_BITS[a]; m._ans('pin_bit', a, v); return v        # M27: only through the hal pin reader (the reset-time driver's own test of 0x5a3 bit 6 is untouched)
            if 'timer' in m.enable and a == 0x67000024 and sz == 4:
                ctl = orig_rd(0x6700002c, 2); v = 0x20000 if ctl & 1 else 0; m._ans('timer', a, v); return v
            if 'timer' in m.enable and sz == 1 and (a & 0xff) == 0x2f and (a == 0x6700002f or 0x104a3bc0 <= h.cpu.pc < 0x104a3bd4):
                # M26: one-shot trigger bit of a timer-class unit (base = a - 0x2f), read by the poll accessor 0x104a3bc0 (see ONESHOT_POLLS)
                v = orig_rd(a, 1); left = m.oneshot.get(a, 0)
                if left > 0: m.oneshot[a] = left - 1; v |= 1
                else: v &= 0xfe
                m._ans('timer_oneshot', a, v); return v
            if 'timer' in m.enable and sz == 2 and (a & 0xff) == 0x2c and 0x104a3abc <= h.cpu.pc < 0x104a3ad0:
                # M26: control halfword +0x2c of a timer-class unit polled for bit 1 after bit 0 (enable) was set (0x104a2352 -> 0x104a3abc); hypothesis: bit 1 = 'running' follows bit 0
                v = orig_rd(a, 2); v = (v | 2) if (v & 1) else (v & ~2); m._ans('timer_running', a, v); return v
            if 'timer' in m.enable and sz == 4 and (a & 0xff) == 0x24 and a != 0x67000024 and 0x104a3672 <= h.cpu.pc < 0x104a3690:
                # M26: status word +0x24 bit 17 of another timer-class unit polled by the shared accessor 0x104a3672 (same hypothesis as 0x67000024)
                ctl = orig_rd(a - 0x24 + 0x2c, 2); v = 0x20000 if ctl & 1 else 0; m._ans('timer', a, v); return v
            return orig_rd(a, sz)
        def wr(a, sz, v):
            if a < 0x1000 and sz <= 2:
                lst = m.port_writes.setdefault(a, []); 
                if len(lst) < 64: lst.append((h.cpu.pc, v))
            if 'timer' in m.enable and sz == 1 and (a & 0xff) == 0x2f and (v & 1) and (a == 0x6700002f or 0x104a3b9a <= h.cpu.pc < 0x104a3bc0):
                m.oneshot[a] = m.ONESHOT_POLLS; m.oneshots += 1; m.units.add(a - 0x2f)   # M26: the firmware starts a one-shot (0x104a3b9a) and polls bit 0 until the hardware clears it (0x104a3bc0)
            if sz == 2 and a < 0x100 and (a & 0xf) == 0xe: m.cmd[a] = v
            if 0x40060000 <= a < 0x40100000 and (a & 0xffff) < 0x80 and (a & 0xffff) != 0xa: m.echo[a] = v   # a unit's status +0xa echoes its control writes (hypothesis; units 0x40070000, 0x400e0000, ...)
            return orig_wr(a, sz, v)
        h.cpu.mem.rd = rd; h.cpu.mem.wr = wr
    def _ans(self, model, a, v):
        k = (model, a); self.answers[k] = self.answers.get(k, 0) + 1
    def summary(self): return {f"{m}@0x{a:08x}": n for (m, a), n in sorted(self.answers.items())} | ({'timer_units_started': sorted(hex(u) for u in self.units)} if self.units else {}) | {'models_enabled': sorted(self.enable), 'port_writes': {hex(a): [(hex(pc), hex(v)) for pc, v in lst] for a, lst in sorted(self.port_writes.items())}}


class UartConsoleModel:
    """RECONSTRUCTED device model (M24): the debug console UART at I/O bank 0x60 (output-only console, see
    K5II_DEBUG_UART... notes). The firmware's putc loop (0x101f5a7a..0x101f5a88) waits for bit 10 (0x400) of the status
    halfword at 0x6c = "transmitter ready". Hypothesis: the transmitter is always ready; every halfword/byte written to the
    bank is logged and the data register's low byte is collected as console text (the firmware's own debug output)."""
    def __init__(self, h, data_reg=0x64):
        self.h = h; self.text = bytearray(); self.writes = []; self.data_reg = data_reg; self.answers = 0
        m = self; orig_rd = h.cpu.mem.rd; orig_wr = h.cpu.mem.wr
        def rd(a, sz):
            if a == 0x6c and sz == 2: m.answers += 1; return orig_rd(a, sz) | 0x400
            return orig_rd(a, sz)
        def wr(a, sz, v):
            if 0x60 <= a < 0x70:
                if len(m.writes) < 4000: m.writes.append((a, sz, v, h.cpu.pc))
                if a == m.data_reg: m.text.append(v & 0xff)
            return orig_wr(a, sz, v)
        h.cpu.mem.rd = rd; h.cpu.mem.wr = wr
    def console(self): return self.text.decode('latin1', 'replace')
    def summary(self): return {'tx_ready_answers': self.answers, 'bank_writes': len(self.writes), 'text_bytes': len(self.text)}


class SubCpuModel:
    """RECONSTRUCTED device model (M25): the sub-CPU side of the CPUCOM link as seen through the main CPU's serial unit at
    I/O 0x80 (register object 0xc0404480: control 0x80, data 0x84, status 0x8c, 0x8e, port enable 0x544), the REQUEST
    output GPIO 0x5a7 bit 6 and the ACK input GPIO 0x5a7 bit 2 (object 0xc0401390; its edge interrupt is vector 2, handler
    object 0xc0402598 whose listener is the CPUCOM hal object).  Facts from execution (K5II_CPUCOM_LINK_INVESTIGATION.md): the
    firmware preloads a 16-byte frame (command, header, byte-sum checksum) into the data register, raises REQUEST and waits up
    to 50 ms on flag 20; the vector-2 handler sets that flag only when it reads ACK high.  Then it exchanges single bytes:
    write data, raise REQUEST, wait for the unit, read data, wait ACK low; drop REQUEST; wait ACK high before the next byte.
    Hypothesis (minimal, consistent with those waits): ACK high = sub-CPU ready; a REQUEST rising edge makes the sub-CPU ready
    (ACK high + interrupt); reading the data register ("byte taken") makes it busy (ACK low) until REQUEST is dropped.  Each
    data transfer returns a reply byte for the byte just written (`reply`: 'echo' = the same byte).  Whatever the firmware
    does with the bytes is original code; the firmware's own validation and console are the oracle."""
    DATA = 0x84; STATUS = 0x82; DONE = 0x04;   # status bit 2 = transfer complete, bit 3 = error (from the handler 0x106850ac)
    REQ = 0x5a7; REQ_MASK = 0x40; ACK_MASK = 0x04; ALIVE_MASK = 0x01; VECTOR = 13; ACK_VECTOR = 2
    frame_len = 16                                   # protocol 1 (table 0x1077b674: 1, 16, 24, 32, 48)
    POLL = 0x01                                      # cmd 1 = poll (task 9, body 0x104927e6, sends it when its flag is set by the attention listener 0x104927d0)
    IDLE = 0xee                                      # In.Cmd 0xee = "nothing to report" (the handler 0x10491cd4 treats any other In.Cmd as a message from the sub-CPU)
    # M26: the sub-CPU's power-up reports.  The controller's init (0x105e7d42) sends its identity command and then waits, 1 s each,
    # for three InformationData ids: 0xd0004, 0xa0009 (store index 8 <- message cmd 0x4a, 77 bytes) and 0xa0015 (index 18 <- cmd 0x41,
    # the switch image, 11 bytes); without the switch image the startup handshake is classified NG ("[Scheduler] Handshake NG!!",
    # 0x105e81b4: byte 1 of the info block, set by the switch-info listener 0x105e7ccc, stays 0).  Hypothesis: the real sub-CPU
    # reports these after the main CPU's first command.  Contents are UNKNOWN: zeros for 0x4a, all-ones (switches open) for 0x41.
    POWERUP_TRIGGER = 0x04
    # M27: index 8 (id 0xa0009, the report the controller's init waits for) is message 0x46 (91 bytes), not 0x4a (index 9, id 0xa000a);
    # the input task's record builder 0x104b7cee derives switch-image bytes 11..16 (keys 0x2c..0x35: dials, levers) from that
    # 91-byte record, so an absent/zero report made key 0x2d read 'held' -> the version-display path.  Contents RECONSTRUCTED:
    # all ones = every switch released (the store's listener semantics: a clear bit is a pressed key).
    POWERUP_MESSAGES = ((0x46, [0xff] * 91), (0x4a, [0] * 77), (0x41, [0xff] * 11))
    # M27: the power-on cause.  The power manager's listener 0x105d18d8 takes InformationData 0xa0014 (store index 17 <- message
    # cmd 0x58, 2 bytes; field table 0x1077cde4: byte0 bits 0-3 = field 0, byte0 bit 5 = field 1, byte1 = field 2 = the cause),
    # stores them in its object (+0x1c/+0x20/+0x28) and publishes 0xd0004; the controller's init copies them to its information
    # block (+0x4c/+0x50/+0x54) and 0x105e8a6e classifies the cause (0..11, table 0x1079adf8) into the first mode state.
    # Experiment hook: P3NTAX_POWERON_CAUSE="<byte0>,<byte1>" adds the 0x58 report (contents RECONSTRUCTED; default: none).
    import os as _os
    if _os.environ.get('P3NTAX_POWERON_CAUSE'):
        POWERUP_MESSAGES = POWERUP_MESSAGES + ((0x58, [int(x, 0) & 0xff for x in _os.environ['P3NTAX_POWERON_CAUSE'].split(',')]),)
    MSG_LEN = {0x40: 5, 0x41: 11, 0x42: 22, 0x43: 25, 0x44: 19, 0x45: 26, 0x46: 91, 0x47: 8, 0x4a: 77, 0x4b: 77, 0x4c: 77, 0x4d: 77, 0x4e: 12, 0x4f: 166, 0x54: 166, 0x50: 26, 0x51: 39, 0x53: 3, 0x56: 4, 0x57: 5, 0x58: 2, 0x59: 6, 0x5a: 6, 0x5b: 8, 0x5d: 8, 0x5c: 2, 0x5e: 11}   # fixed message lengths (M25 notes; 0x46 = 91 per M27)
    @staticmethod
    def parse_reply_rules(spec):
        rules = []
        for part in (spec or '').split(';'):
            if not part.strip(): continue
            lhs, rhs = part.split('>'); msg, _, pl = rhs.partition(':')
            cmd, _, sub_ = lhs.partition('.'); msg = int(msg, 0)
            payload = [int(x, 0) & 0xff for x in pl.split(',') if x.strip()]
            rules.append((int(cmd, 0), int(sub_, 0) if sub_ else None, msg, payload, SubCpuModel.MSG_LEN.get(msg, max(len(payload), 1))))
        return rules
    def __init__(self, h, reply='idle', powerup=True):
        self.reply_rules = SubCpuModel.parse_reply_rules(__import__('os').environ.get('P3NTAX_SUB_REPLY_MSGS')); self.rule_hits = []
        _e = __import__('os').environ; self.ack_echo = bool(_e.get('P3NTAX_SUB_ACK_ECHO')); self.reply_frames = []
        for part in (_e.get('P3NTAX_SUB_REPLY_FRAMES') or '').split(';'):
            if part.strip(): c, _, pl = part.partition('>'); self.reply_frames.append((int(c, 0), [int(x, 0) & 0xff for x in pl.split(',') if x.strip()]))
        self.h = h; self.reply = reply; self.powerup = powerup; self.powerup_sent = False; self.hal = None; self.in_sizes = {}; self.xlog = []; self.last_tx = 0; self.tx = []; self.frames = []; self.done_pending = False; self.attn_pending = False; self.req_high = False
        self.requests = 0; self.irqs = 0; self.reads = 0; self.log = []; self.ack_high = False; self.alive_high = True; self.alive_reads = 1; self.alive_ready = False; self.status = 0; self.rx = []
        self.outbox = []; self.delivered = []; self.attention_sent = False; self.first_tx = None   # sub-CPU messages to deliver as reply frames: (cmd, data bytes)
        m = self; orig_rd = h.cpu.mem.rd; orig_wr = h.cpu.mem.wr
        def rd(a, sz):
            if a == m.DATA: m.reads += 1; return m.reply_byte()
            if a == m.STATUS and sz == 1: return m.status                      # the model owns the status byte (W1C; stale firmware writes are not echoed)
            if a == m.REQ and sz == 1:
                v = (orig_rd(a, 1) & ~(m.ACK_MASK | m.ALIVE_MASK)) | (m.ACK_MASK if m.ack_high else 0) | (m.ALIVE_MASK if m.alive_high else 0)
                if 0x1067d1d0 <= h.cpu.pc < 0x1067d1f8:                   # the pin readers sample the ALIVE/READY line (bit 0, pin object 0xc0401330)
                    if m.alive_high and not m.alive_ready:              # power-up pulse: high until the bring-up has sampled it, then low
                        m.alive_reads -= 1
                        if m.alive_reads <= 0: m.alive_high = False
                    elif not m.alive_high and m.requests > 0:           # after the power-on command exchanges the sub-CPU reports ready: the line goes high again
                        m.alive_high = True; m.alive_ready = True; v |= m.ALIVE_MASK
                return v
            return orig_rd(a, sz)
        def wr(a, sz, v):
            if h.cpu.pc == 0x10490778 and m.hal is None: m.hal = h.cpu.r[4]     # M27: the exchange routine's `this` (its +0x90 = reply size class)
            if a == m.DATA:
                if not m.tx: m.first_tx = (h.cpu.pc, h.cpu.rp, sz, v)        # M29: who writes the first byte of a frame (a stray byte before the frame was seen)
                m.last_tx = v & 0xff; m.tx.append(v & 0xff)
            elif a == m.STATUS and sz == 1: m.status &= ~v & 0xff          # write-1-to-clear (hypothesis)
            elif a == m.REQ and sz == 1:
                prev = orig_rd(a, 1); rising = (v & m.REQ_MASK) and not (prev & m.REQ_MASK); falling = (prev & m.REQ_MASK) and not (v & m.REQ_MASK)
                if rising:
                    m.requests += 1; m.done_pending = True; m.ack_high = True; m.req_high = True; m.status |= m.DONE   # the transfer completes: status bit 2, serial-unit interrupt (vector 13)
                    if m.tx:
                        m.frames.append(list(m.tx)); m.rx = m.reply_frame(list(m.tx))
                        if len(m.xlog) < 400: m.xlog.append((h.cpu.pc, [hex(b) for b in m.tx[:4]], len(m.tx), [hex(b) for b in m.rx[:4]], len(m.rx), m.hal and m.h.rd(m.hal + 0x90), getattr(m, 'first_tx', None)))
                        m.tx = []
                if falling:
                    m.ack_high = False; m.req_high = False          # request released -> ACK idle (low); a high ACK while idle means 'attention' (the firmware then polls)
                    if m.outbox and not m.attention_sent: m.attn_pending = True   # a queued message is announced only between exchanges
                v = (v & ~(m.ACK_MASK | m.ALIVE_MASK)) | (m.ACK_MASK if m.ack_high else 0) | (m.ALIVE_MASK if m.alive_high else 0)
            return orig_wr(a, sz, v)
        h.cpu.mem.rd = rd; h.cpu.mem.wr = wr
    @staticmethod
    def make_frame(cmd, data, length):
        """frame layout from the firmware's builder 0x1049125a / parser 0x104912da: [cmd][data, zero-filled][byte-sum checksum]"""
        body = [cmd & 0xff] + [b & 0xff for b in data][:length - 2]
        body += [0] * (length - 1 - len(body)); return body + [sum(body) & 0xff]
    def reply_frame(self, frame):
        """the sub-CPU's reply to a completed transfer, as the bytes the firmware will read back (FIFO order)"""
        if callable(self.reply): return [b & 0xff for b in self.reply(frame)]
        if self.reply == 'echo': return list(frame)             # the sub-CPU returns the frame it received (rejected at the application level: looks like a message)
        if frame and frame[0] not in (0, self.POLL):            # a command: the response echoes the command byte (response matching), payload zeros
            for rule in getattr(self, 'reply_rules', ()):           # M50: P3NTAX_SUB_REPLY_MSGS="cmd[.sub]>msg:b0,b1,..;..." — a command answered later by a sub-CPU MESSAGE (RECONSTRUCTED)
                c, sub_, msg, payload, length = rule
                if frame[0] == c and (sub_ is None or (len(frame) > 2 and frame[2] == sub_)):
                    data = (list(payload) + [0] * length)[:length]; self.post(msg, data); self.rule_hits = getattr(self, 'rule_hits', []) + [(c, sub_, msg)]
            if self.powerup and not self.powerup_sent and frame[0] == self.POWERUP_TRIGGER:
                self.powerup_sent = True
                for cmd, data in self.POWERUP_MESSAGES: self.post(cmd, data)
            n = self.in_size()                                   # M27: the firmware reads back the reply length of its own size class (hal+0x90 -> table 0x1077b674)
            for c, payload in getattr(self, 'reply_frames', ()):     # M51: P3NTAX_SUB_REPLY_FRAMES="cmd>b0,b1,..;..." — the immediate reply's payload for a command (RECONSTRUCTED)
                if frame[0] == c:
                    self.frame_rule_hits = getattr(self, 'frame_rule_hits', 0) + 1
                    if n == 1: return [payload[0] & 0xff] if payload else [frame[0]]
                    return self.make_frame(frame[0], list(payload), n or len(frame))
            if n == 1: return [frame[0]] if getattr(self, 'ack_echo', False) else [0x00]   # a 1-byte reply (size class 0): M27 answered 0x00; M51 (P3NTAX_SUB_ACK_ECHO=1) echoes the command byte, which is what the request completion matches
            return self.make_frame(frame[0], [], n or len(frame))
        if self.outbox:                                          # a poll (cmd 1, sent by task 9 when the ACK line signals attention): the next message chunk
            cmd, seq, chunk = self.outbox.pop(0); self.delivered.append((cmd, seq, list(chunk)))
            if __import__('os').environ.get('P3NTAX_DEBUG_PERIODIC') and cmd == 0x41: print(f'[deliver] 0x41 seq {seq} chunk={[hex(b) for b in chunk]}', flush=True)
            if self.outbox: self.attention_sent = False            # more chunks/messages: announce again after this exchange
            return self.make_frame(cmd, [seq] + chunk, len(frame))
        return self.make_frame(self.IDLE, [], len(frame))        # poll with nothing to report
    SIZE_TABLE = 0x1077b674                                     # protocol size classes: 1, 16, 24, 32, 48 (M25)
    def in_size(self):
        """the reply length the firmware will read: the frame's size class at hal+0x90 (0x10490ff6); the hal object is found once by
        its registry pointer (*(hal+0x13c) == 0xc005c434, M26)"""
        if self.hal is None: return None                       # captured at the exchange routine's entry (0x10490778, r4 = the CPUCOM hal object)
        cls = self.h.rd(self.hal + 0x90)
        n = self.h.rd(self.SIZE_TABLE + cls, 1) if 0 <= cls < 8 else None
        self.in_sizes[n] = self.in_sizes.get(n, 0) + 1; return n
    def reply_byte(self):
        if self.rx: return self.rx.pop(0)
        return self.last_tx
    def take_irq(self):
        """called by the runner when it may inject: the vectors to raise now. The serial unit's completion (13) follows every
        request edge; the ACK-line interrupt (2, 'attention') is raised only when the sub-CPU has a message waiting, because
        the firmware answers it by polling (kind-2 path 0x1049277c -> 0x104927d0 queues a poll command)."""
        v = []
        if self.done_pending: self.done_pending = False; self.irqs += 1; v.append(self.VECTOR)
        elif self.attn_pending: self.attn_pending = False; self.attention_sent = True; self.ack_high = True; self.irqs += 1; v.append(self.ACK_VECTOR)
        return v
    @property
    def irq_pending(self): return self.done_pending or self.attn_pending
    # M32: periodic switch report (hypothesis: the sub-CPU reports its switch image on its own schedule; the firmware's key handler
    # needs such reports to restart the auto power-off timer and to feed the display manager's settle step).  Enabled by the runner
    # with switch_period_ms; the image bytes are RECONSTRUCTED (all switches open) unless set.
    switch_period_ms = 0; switch_image = None; _next_report = None; reports_sent = 0
    switch_script = ()      # M34: [(t_insns, image bytes)] — the image reported from instruction count t on (a scripted key press/release); RECONSTRUCTED
    key_log = []
    switch_stop_t = 0; _last_image = None   # M35: P3NTAX_SWITCH_STOP_T
    dial_script = ()                          # M55: [(time, {byte_index: value})] overlays on every switch image from that camera time on (e-dial counters = bytes 9/10, M54)
    def _dial(self, kern, image):
        for t0, ov in self.dial_script:
            if (kern.script_due(t0, kern) if hasattr(kern, 'script_due') else getattr(kern, 't', 0) >= t0):
                for i, v in ov.items(): image[i] = v
        return image
    def periodic(self, kern):
        """called by the runner's drive loop (stop_when); queues one switch image per period of the kernel's virtual clock"""
        if not self.switch_period_ms or not self.powerup_sent: return False
        now = getattr(kern, 'now', 0)
        if self._next_report is None: self._next_report = now + self.switch_period_ms; return False
        t = getattr(kern, 't', 0)
        if self.switch_stop_t and t >= self.switch_stop_t:                 # M35: after switch_stop_t no periodic reports; a scripted change is reported once (edge-triggered)
            image = list(self.switch_image) if self.switch_image else [0xff] * 11
            for t0, img in self.switch_script:
                if (kern.script_due(t0, kern) if hasattr(kern, 'script_due') else t >= t0): image = list(img)
            image = self._dial(kern, image)                         # M55: e-dial bytes ride on the image, so a counter change is an edge like a key
            gmask = 0                                                   # M40: a main-CPU pin edge (GPIO 0x5a0 key script) also produces one report, so the input task rebuilds its record (hypothesis: the pins raise their own interrupt in the camera; here the sub-CPU report stands in for it)
            for t0, mk in getattr(self.h, '_gpio_script', None) or ():
                if (kern.script_due(t0, kern) if hasattr(kern, 'script_due') else t >= t0): gmask = mk
            if gmask != getattr(self, '_last_gmask', 0) and not self.outbox:
                self._last_gmask = gmask; self.post(0x41, image); self.reports_sent += 1; self._last_image = list(image)
                if len(self.key_log) < 100: self.key_log.append((t, 'gpio-edge', hex(gmask)))
                if __import__('os').environ.get('P3NTAX_DEBUG_PERIODIC'): print(f'[gpio-edge] t={t} mono={getattr(kern, "mono", None)} mask={gmask:#x} outbox={len(self.outbox)} req_high={self.req_high} attn={self.attn_pending}', flush=True)
                return False
            if (image != self._last_image or gmask != getattr(self, '_last_gmask', 0)) and self.outbox and __import__('os').environ.get('P3NTAX_DEBUG_PERIODIC'): print(f'[edge-blocked] t={t} outbox={len(self.outbox)} attn={self.attn_pending} sent={self.attention_sent} req_high={self.req_high}', flush=True)
            if image != self._last_image and not self.outbox:
                self.post(0x41, image); self.reports_sent += 1; self._last_image = list(image)
                if len(self.key_log) < 100: self.key_log.append((t, [hex(b) for b in image]))
            return False
        if __import__('os').environ.get('P3NTAX_EDGE_REPORTS') and (not self.outbox or __import__('os').environ.get('P3NTAX_EDGE_QUEUE')):      # M59: P3NTAX_EDGE_QUEUE=1 queues an edge report behind a pending reply message instead of dropping it until the outbox empties (M58 artefact)  # M46: besides the periodic image, one report per key change (sub-CPU image or main-CPU pin edge) — hypothesis: the sub-CPU reports switch changes at once
            image = list(self.switch_image) if self.switch_image else [0xff] * 11
            for t0, img in self.switch_script:
                if (kern.script_due(t0, kern) if hasattr(kern, 'script_due') else t >= t0): image = list(img)
            image = self._dial(kern, image)                         # M55: e-dial bytes ride on the image, so a counter change is an edge like a key
            gmask = 0
            for t0, mk in getattr(self.h, '_gpio_script', None) or ():
                if (kern.script_due(t0, kern) if hasattr(kern, 'script_due') else t >= t0): gmask = mk
            if __import__('os').environ.get('P3NTAX_DEBUG_PERIODIC') and (image != self._last_image or gmask != getattr(self, '_last_gmask', 0)): print(f'[edge?] t={t} mono={getattr(kern, "mono", None)} image={[hex(b) for b in image[:2]]} last={[hex(b) for b in (self._last_image or [])[:2]]} gmask={gmask:#x} outbox={len(self.outbox)}', flush=True)
            if (self._last_image is not None and image != self._last_image) or gmask != getattr(self, '_last_gmask', 0):
                self._last_gmask = gmask; self.post(0x41, image); self.reports_sent += 1; self._last_image = list(image)
                if len(self.key_log) < 100: self.key_log.append((t, 'edge', hex(gmask), [hex(b) for b in image[:4]]))
                return False
        if now >= self._next_report and not self.outbox:
            image = list(self.switch_image) if self.switch_image else [0xff] * 11
            for t0, img in self.switch_script:
                if (kern.script_due(t0, kern) if hasattr(kern, 'script_due') else t >= t0): image = list(img)
            image = self._dial(kern, image)                         # M55: e-dial bytes ride on the image, so a counter change is an edge like a key
            self.post(0x41, image); self.reports_sent += 1; self._next_report = now + self.switch_period_ms; self._last_image = list(image)
            if image != ([0xff] * 11) and len(self.key_log) < 100: self.key_log.append((t, [hex(b) for b in image]))
            import os as _os_
            if _os_.environ.get('P3NTAX_DEBUG_PERIODIC'): print(f'[periodic] report #{self.reports_sent} now={now} t={getattr(kern, "t", None)} outbox={len(self.outbox)} requests={self.requests} image={[hex(b) for b in image]} script={[(t0, [hex(b) for b in img][:4]) for t0, img in self.switch_script]}', flush=True)
        return False
    def post(self, cmd, data=()):
        """queue a message from the sub-CPU: announced by the ACK-line attention interrupt when the link is idle; delivered as the
        reply to the firmware's poll command (task 9 sends cmd 1 when its flag is set by the attention listener 0x104927d0)"""
        # packet format from the firmware's assembler 0x106698b0: In frame = [cmd][seq][payload chunk][sum]; seq 0 starts a message,
        # following frames carry seq 1, 2, ...; each 16-byte frame holds 13 payload bytes; the message length per cmd is fixed (table)
        data = [b & 0xff for b in data]; per = self.frame_len - 3; chunks = [data[i:i + per] for i in range(0, max(len(data), 1), per)] or [[]]
        for seq, ch in enumerate(chunks): self.outbox.append((cmd & 0xff, seq, ch))
        self.attention_sent = False
        if not self.req_high and self.powerup_sent: self.attn_pending = True      # M34: an asynchronous report raises the attention line at once when the link is idle (before: only after the next exchange)
        if not self.req_high: self.attn_pending = True
    def summary(self): return {'requests': self.requests, 'irqs_injected': self.irqs, 'data_reads': self.reads, 'frames_sent': len(self.frames), 'powerup_messages_sent': self.powerup_sent, 'reply_sizes': {str(k): v for k, v in self.in_sizes.items()}, 'exchanges': self.xlog[-40:], 'first_frames': [[hex(b) for b in f[:20]] for f in self.frames[:6]]}


class DisplayUnitModel:
    """RECONSTRUCTED device model (M26): one display-class transfer unit of the family served by the display DMA driver
    0x1051e0c4 (vectors 18..29 -> shared ISR 0x1051e2a6 -> group status words I/O 0x580..0x594 (bits 8..25) -> dispatcher
    0x1052010c -> one handler per unit, table below).  Every handler follows the same template: test bit 15 of the unit's status
    halfword, clear it by writing 0x8000, check bit 15 of the unit's enable halfword, notify the driver (0x10520208) which sets
    the waiting worker's flag.  Facts from execution (task 15 on unit 0x40090000, M26): the firmware programs the unit, sets the
    enable bit (0x1051e374 case -> hal accessor), starts the transfer (a unit-specific control bit) and waits for its flag.
    Hypotheses: the transfer completes once the firmware has started it (or, when no start bit is known, enabled its interrupt)
    and the scheduler next runs; completion sets the status bit, clears the start bit, raises the unit's group-status bit and
    vector VECTOR (which of the six group words carries each unit is UNKNOWN; all six dispatch identically).
    Unit table (status/enable offsets from the handlers' accessors, STATIC): see UNITS."""
    VECTOR = 24; GROUP_REG = 0x580
    # base: (enable offset, status offset, group-status bit, handler) — from the dispatcher 0x1052010c and the hal accessors
    UNITS = {0x40020000: (0x0a, 0x0c, 11, 0x1051f4e8), 0x400f0000: (0x0a, 0x0c, 12, 0x1051f53e), 0x40090000: (0x04, 0x06, 13, 0x1051fdde),
             0x400d0000: (0x04, 0x06, 14, 0x1051f5ec), 0x400c0000: (0x04, 0x06, 21, 0x1051f79c), 0x40040000: (0x04, 0x06, 18, 0x10520038),
             0x40040800: (0x04, 0x06, 17, 0x1051ffe6)}
    START = {0x40090000: (0x02, 0x4000), 0x400f0000: (0x02, 0x4000), 0x40020000: (0x02, 0x4000)}   # start bit in the control halfword +0x02 (0x40090000: accessor 0x10694b10 by task 15; 0x400f0000: 0x10695088 by task 23, M26 run 12); units without a known start bit arm on the enable write
    DONE = {}          # M57: per-unit completion / interrupt-enable bit when it is not bit 15 (unit 0x400c0000: bit 14 — its enable accessor 0x1068f0ae keeps 0xc000, the enable call 0x1051e4ac ORs 0x4000, the handler 0x1051f79c matches status & enable in 0xc000); filled by the opt-in card-DMA model (p3ntax_m57)
    ON_START = {}      # M57: base -> callable(unit, orig_rd) run at the start write (observers / data models of the opt-in modules)
    def __init__(self, h, base):
        self.h = h; self.base = base; self.enable_off, self.status_off, self.group_bit, self.handler = self.UNITS[base]; self.start = self.START.get(base); self.done_bit = self.DONE.get(base, 0x8000)
        self.enable = 0; self.status = 0; self.ctrl = 0; self.armed = False; self.done = False; self.started = 0; self.fired = 0; self.log = []
        orig_rd = h.cpu.mem.rd; orig_wr = h.cpu.mem.wr; m = self; B = base
        def rd(a, sz):
            if a == B + m.status_off and sz == 2: return m.status
            if a == B + m.enable_off and sz == 2: return m.enable
            if m.start and a == B + m.start[0] and sz == 2: return (m.ctrl & ~(m.start[1] | 1)) if m.done else m.ctrl
            if a == m.GROUP_REG and sz == 4: return orig_rd(a, sz) | ((1 << m.group_bit) if (m.status & m.done_bit) else 0)
            return orig_rd(a, sz)
        def wr(a, sz, v):
            if a == B + m.enable_off and sz == 2:
                m.enable = v & 0xffff; m.log.append(('enable', v, h.cpu.pc))
                if m.start is None and (v & m.done_bit): m.started += 1; m.done = False; m.armed = True
            elif a == B + m.status_off and sz == 2: m.status &= ~v & 0xffff; m.log.append(('clear', v, h.cpu.pc))
            elif m.start and a == B + m.start[0] and sz == 2:
                m.ctrl = v & 0xffff
                if v & m.start[1]:
                    m.started += 1; m.done = False; m.log.append(('start', v, h.cpu.pc)); m.armed = bool(m.enable & m.done_bit)
                    if m.copy_model and B == 0x40090000: m.perform_copy(orig_rd)
                    cb = m.ON_START.get(B)
                    if cb is not None: cb(m, orig_rd)
            return orig_wr(a, sz, v)
        h.cpu.mem.rd = rd; h.cpu.mem.wr = wr
    # M32 (opt-in, P3NTAX_UNIT_COPY=1): unit 0x40090000 as programmed by task 15 — +0x10 source, +0x14 destination (physical, RAM at
    # +0xc0000000), +0x0c byte count, +0x08/+0x0a zero in every observed operation (linear).  HYPOTHESIS: a plain memory copy at start.
    copy_model = False; copies = []; copied_bytes = 0
    # M33: the unit is the icon codec's second stage — a JPEG-DC-style category/delta Huffman decoder (p3ntax_icon_codec.stage2,
    # verified against the battery icons): code table +0x18.. (16-bit, index 1.. = symbol 0..), code lengths +0x38.., source +0x10
    # (the zero-run expanded stream), destination +0x14, output byte count +0x0c.  When a length table is programmed the model
    # decodes; otherwise (or on a decode error) it copies (the M32 hypothesis), and the log says which.
    def perform_copy(self, orig_rd):
        h = self.h; B = self.base
        src = orig_rd(B + 0x10, 4); dst = orig_rd(B + 0x14, 4); n = orig_rd(B + 0x0c, 4); x8 = orig_rd(B + 0x08, 2); xa = orig_rd(B + 0x0a, 2)
        lens = [orig_rd(B + 0x38 + 2 * i, 2) & 0xff for i in range(15)]; codes = [orig_rd(B + 0x1a + 2 * i, 2) for i in range(15)]
        nsym = next((i for i in range(15) if lens[i] == 0), 15)
        rec = {'src': hex(src), 'dst': hex(dst), 'n': n, 'x8': x8, 'xa': xa, 'nsym': nsym, 'lens': lens[:nsym], 'codes': [hex(c) for c in codes[:nsym]], 'done': False, 'mode': None, 'ctrl': hex(self.ctrl), 'r04': hex(orig_rd(B + 0x04, 2)), 'r06': hex(orig_rd(B + 0x06, 2)), 'r58': hex(orig_rd(B + 0x58, 4)), 'r5c': hex(orig_rd(B + 0x5c, 4)), 'r60': hex(orig_rd(B + 0x60, 4)), 'tail_codes': [hex(c) for c in codes[nsym:]], 'tail_lens': lens[nsym:]}   # M37: control/mode registers per job
        if 0 < n <= 0x200000 and src and dst and x8 == 0 and xa == 0:
            mem = h.cpu.mem; ov = mem.ov; rom = mem.rom
            s_ = src + 0xc0000000 if src < 0x10000000 else src; d = dst + 0xc0000000 if dst < 0x10000000 else dst
            def rdb(a):
                if 0x10000000 <= a < 0x10000000 + len(rom): return rom[a - 0x10000000]
                return ov.get(a, 0)
            out = None
            _mx = int(__import__('os').environ.get('P3NTAX_UNIT_COPY_MAX', '0'), 0)
            if _mx and n > _mx: rec['mode'] = 'copy (above P3NTAX_UNIT_COPY_MAX)'; nsym = 0
            if nsym >= 2:
                try:
                    import p3ntax_icon_codec as C
                    data = bytes(rdb(s_ + i) for i in range(min(n * 2 + 256, 0x80000)))
                    out, bits = C.stage2(data, n, codes=codes[:nsym], lens=lens[:nsym]); rec['mode'] = 'decode'; rec['bits'] = bits
                    rec['levels'] = len(set(out)); rec['vmax'] = max(out) if out else None
                    if lens[:nsym] == list(C.ATLAS_LENS) and not __import__('os').environ.get('P3NTAX_UNIT_NO_SCALE'):
                        # M37 (RECONSTRUCTED): the UI font atlas (the job programmed with the glyph-code tables 0x101f3400) decodes to the
                        # levels 0/1/2 (outline / transparent / body) while the glyph blit 0x1020190a expects 0x00 / 0x7f / 0xff, so the
                        # unit's output for this job is scaled v -> v*255/2.  Which register selects the scaling is UNKNOWN: control bit 7
                        # (0x40a8 vs 0x4028) also marks 13 icon jobs whose values are 8-bit indexes (up to 202), so the job is identified
                        # by its code tables here.  Rendered menus/screens read correctly with this mapping (K5II_M37_REPORT.md).
                        out = bytes((v * 255) // 2 if v <= 2 else v for v in out); rec['mode'] = 'decode+scale3'
                except Exception as e: rec['decode_error'] = repr(e)[:120]
            if out is None:
                out = bytes(rdb(s_ + i) for i in range(n)); rec['mode'] = 'copy'
            ov.update(zip(range(d, d + n), out)); self.copied_bytes += n; rec['done'] = True; rec['first16'] = out[:16].hex(); rec['non_bg'] = sum(1 for b in out if b not in (0, 0x7f))
        if len(self.copies) < 200: self.copies.append(rec)
        if __import__('os').environ.get('P3NTAX_UNIT_DEBUG'): print(f"[unit {B:#x}] copy job n={n} src={src:#x} dst={dst:#x} nsym={nsym} mode={rec.get('mode')} done={rec.get('done')} err={rec.get('decode_error')}", flush=True)
    def complete(self):
        """the modelled completion: status bit 15, start/busy bits clear, group status bit; the firmware's handler does the rest"""
        self.status |= self.done_bit; self.done = True; self.armed = False; self.fired += 1; self.log.append(('complete', self.status, None)); return self.status
    def summary(self): return {'base': hex(self.base), 'started': self.started, 'fired': self.fired, 'enable': self.enable, 'status': self.status, 'log': self.log[-8:]} | ({'copies': len(self.copies), 'copied_bytes': self.copied_bytes, 'copy_log': self.copies[:12]} if self.copy_model else {})


class DisplayUnitsModel:
    """all modelled display-class units (one DisplayUnitModel each) behind one 'armed' / 'complete' interface for the runner"""
    VECTOR = DisplayUnitModel.VECTOR
    def __init__(self, h, bases=None):
        self.units = [DisplayUnitModel(h, b) for b in (bases or DisplayUnitModel.UNITS)]
        import os as _o
        if _o.environ.get('P3NTAX_UNIT_COPY'):
            for u in self.units:
                if u.base == 0x40090000: u.copy_model = True; u.copies = []
    @property
    def armed(self): return any(u.armed for u in self.units)
    def complete(self):
        u = next(u for u in self.units if u.armed); st = u.complete(); self.last = u; return st
    def summary(self): return {hex(u.base): u.summary() for u in self.units if u.started or u.enable}


ImageDmaModel = DisplayUnitsModel     # M26 first version modelled unit 0x40090000 only
