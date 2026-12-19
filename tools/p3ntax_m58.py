"""M58 — items 3 and 4 of the M58 backlog: the page dial's reference (runs `_m58d1..d4`, p3ntax_m57 runner) and the
second FR image's channel-0xb byte-exchange sequencer (STATIC, from the code alone).

Everything here is read from the ROM image or from recorded run summaries; nothing is executed on hardware.

Second FR image (region linked at 0x80000, file offset 0xa00000):
  * `0xdfacc`  first exchange: own frame length from `0xef7f4+phase` when phase>>4 == 15 else 13 (`0xdfcec`), sent on
               channel 0xb (`0x851a8(0xb)` -> unit base 0x100, `0x853e6` send / `0x853ec` receive) with the handshake line
               `0x8a3ec(1/0)` (port 0x4 bit 1); the partner's length comes back (0xff = none); N = min(own, partner) -> 0x342c0.
  * `0xdfb6c`  the byte loop: for i < N send 0x34404[i] (0 beyond the own length), receive into 0x34344[i] (within the
               partner length), then call the reply-code handler `0xefc04[0x342ce]`; `0xef804[0x342d4]` prepared the TX bytes.
  * `0xdfc4e`  the same loop without the handshake per byte (helper `0xdfcb4`).
  * `0xdd814(n)` zero-fills 0x34404[n..12]: the data part of a frame is 13 bytes.
  * RAM: 0x342c0 N, 0x342c4 partner length, 0x342c8 own length, 0x342cd abort flag, 0x342ce reply code, 0x342d4 command
    code, 0x34404 TX bytes, 0x34344 RX bytes.
"""
import os, json, struct

HERE = os.path.dirname(os.path.abspath(__file__))
R2_BASE, R2_FILE = 0x80000, 0xa00000
PRE_TABLE, POST_TABLE, LEN_TABLE = 0xef804, 0xefc04, 0xef7f4
PRE_DEFAULT, POST_DEFAULT = 0xd5386, 0xd7d2a
SEQ_FIRST, SEQ_LOOP, SEQ_LOOP2, PAD13 = 0xdfacc, 0xdfb6c, 0xdfc4e, 0xdd814
RAM = {'N': 0x342c0, 'partner_len': 0x342c4, 'own_len': 0x342c8, 'abort': 0x342cd, 'reply_code': 0x342ce, 'cmd_code': 0x342d4,
       'tx': 0x34404, 'rx': 0x34344}
# the main firmware's sub-CPU message set (K5II_CPUCOM_LINK_INVESTIGATION.md: fixed lengths per code)
MAIN_MESSAGE_CODES = sorted(set(range(0x40, 0x48)) | set(range(0x4a, 0x50)) | {0x50, 0x51, 0x53, 0x54} | set(range(0x56, 0x5f)))


def _rom():
    return open(os.path.join(HERE, 'k5ii.rom'), 'rb').read()


def r2_word(rom, link_addr):
    f = R2_FILE + (link_addr - R2_BASE)
    return struct.unpack('>I', rom[f:f + 4])[0]


def r2_bytes(rom, link_addr, n):
    f = R2_FILE + (link_addr - R2_BASE)
    return rom[f:f + n]


def sequencer_tables(rom=None):
    """The two 256-entry handler tables indexed by the command / reply code, the length table and the frame-pad routine."""
    rom = rom or _rom()
    pre = [r2_word(rom, PRE_TABLE + 4 * i) for i in range(256)]
    post = [r2_word(rom, POST_TABLE + 4 * i) for i in range(256)]
    return {
        'pre': pre, 'post': post,
        'pre_codes': [i for i, v in enumerate(pre) if v != PRE_DEFAULT],
        'post_codes': [i for i, v in enumerate(post) if v != POST_DEFAULT],
        'pre_default_n': sum(1 for v in pre if v == PRE_DEFAULT), 'post_default_n': sum(1 for v in post if v == POST_DEFAULT),
        'len_table': list(r2_bytes(rom, LEN_TABLE, 16)),
        'pad13_head': r2_bytes(rom, PAD13, 8).hex(),
        'seq_first_head': r2_bytes(rom, SEQ_FIRST, 4).hex(), 'seq_loop_head': r2_bytes(rom, SEQ_LOOP, 4).hex(),
    }


def dial_pages(summary):
    """(anchor-relative camera ms, display_on, first text row) of every page flip after the power-on screens of a dial run."""
    fr = ((summary.get('m26') or {}).get('m47') or {}).get('frames', [])
    out = []
    for f in fr:
        if f.get('mono_ms', 0) <= 40000: continue
        rows = f.get('rows') or []
        out.append((f['mono_ms'] - 2367, f.get('display_on'), rows[0][1] if rows else None))
    return out


def load_summary(tag):
    p = os.path.join(HERE, 'm21_traces', f'm21_summary{tag}.json')
    return json.load(open(p)) if os.path.exists(p) else None


if __name__ == '__main__':
    t = sequencer_tables()
    print('pre codes', [hex(c) for c in t['pre_codes']]); print('post codes', [hex(c) for c in t['post_codes']])
    print('len table', t['len_table'], 'pad13', t['pad13_head'])
    for tag in ('_m58d1', '_m58d2', '_m58d3', '_m58d4'):
        s = load_summary(tag)
        if s: print(tag, dial_pages(s))
