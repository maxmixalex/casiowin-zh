# SPDX-License-Identifier: GPL-3.0-only
"""Native rendering fixture; never a whole-machine or physical writer test."""

from pathlib import Path
import argparse
import subprocess, concurrent.futures, json
import tempfile
from casiowin_zh.portable_menu import build_menu_experiment, discover_menu, menu_candidate_base
from casiowin_zh.portable_raw_menu import add_raw_menu, resolve_sources, load_sources
from casiowin_zh.bitmap import menu_icon
from casiowin_zh.porting import discover_tables, english_table
from casiowin_zh.native import HEADER_SIZE
from casiowin_zh.catalog import CONTEXT_GAP_WIDTH, mixed_script_boundary, load_glyphs, load_object, LOCALE, TARGET, load_int_list, text_width, load_raw_menus
from casiowin_zh.renderer import BASE
parser = argparse.ArgumentParser(description='SH3 native CPU rendering fixture; not whole-machine emulation')
parser.add_argument('--harness', type=Path, required=True)
parser.add_argument('images', type=Path, nargs='+')
args = parser.parse_args()
h = str(args.harness.resolve())
glyphs = load_glyphs()
texts = {**load_object(LOCALE / 'messages.json'), **load_object(LOCALE / 'messages-portable.json')}
ids = load_int_list(load_object(TARGET)['active_ids'])

def pixel(b, x, y):
    return bool(b[y * 16 + x // 8] & 128 >> x % 8)

def verify_sample(p, work):
    b = p.read_bytes().ljust(4194304, b'\xff')
    m = build_menu_experiment(b)
    mb = menu_candidate_base(b, m.base)
    rr = add_raw_menu(b, m, mb + 4096)
    r = rr.render
    a = r.abi
    t = english_table(discover_tables(b), 'message')
    dest = 2555904
    raw = r.language[HEADER_SIZE:]
    zh = bytearray(r.image)
    zh[dest:dest + len(raw)] = raw
    (work / 'stock.bin').write_bytes(b)
    (work / 'ported.bin').write_bytes(r.image)
    (work / 'zh.bin').write_bytes(zh)
    states = [('stock', 'stock.bin', BASE + t.offset, b[t.offset:t.end]), ('en', 'ported.bin', BASE + t.offset, b[t.offset:t.end]), ('zh', 'zh.bin', 2684354560 + dest, raw)]

    def check(tup):
        i, mode = tup
        frames = []
        for tag, f, table_addr, table_raw in states:
            off = 14 + 2 * len(t.entries) + int.from_bytes(table_raw[14 + 2 * i:16 + 2 * i], 'big')
            ptr = table_addr + off
            out = work / f'{tag}-{i}-{mode}.vram'
            cmd = [h, 'grid', str(work / f), *map(hex, [BASE + a.grid, 3735879680, a.active, table_addr, a.cursor, a.vram, ptr, mode, 21]), str(out)]
            z = subprocess.run(cmd, capture_output=True, text=True)
            if z.returncode:
                raise ValueError((p.name, i, mode, tag, z.stdout, z.stderr))
            frames.append(out.read_bytes())
        stock, en, localized = frames
        if stock != en:
            raise ValueError((p.name, i, mode, 'English mismatch'))
        if stock[:16 * 16] != localized[:16 * 16] or stock[24 * 16:] != localized[24 * 16:]:
            raise ValueError((p.name, i, mode, 'outside row mismatch'))
        x = count = 0
        for index, ch in enumerate(texts[str(i)]):
            if index and mixed_script_boundary((texts[str(i)])[index - 1], ch):
                x += CONTEXT_GAP_WIDTH
            if ch in glyphs:
                for y in range(7):
                    for dx in range(8):
                        expect = bool(glyphs[ch].rows[y] & 128 >> dx) != bool(mode & 8)
                        if pixel(localized, x + dx, 16 + y) != expect:
                            raise ValueError((p.name, i, mode, ch, x + dx, y, 'glyph mismatch'))
                        count += 1
            x += text_width(ch)
        return count
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as e:
        counts = list(e.map(check, ((i, mode) for i in ids for mode in (0, 10))))
    ma = discover_menu(b)

    def check_bitmap(kind, entry, stop, addr, source, cells, expected):
        frames = []
        for tag, f, table_addr, _ in states:
            out = work / f'{kind}-{tag}.bin'
            subprocess.run([h, kind, str(work / f), *map(hex, [entry, stop, a.active, table_addr, 0, addr, source, 0, cells]), str(out)], check=True, capture_output=True, timeout=20)
            frames.append(out.read_bytes())
        if frames[0] != frames[1] or frames[2] != expected:
            raise ValueError((p.name, kind, source, 'bitmap mismatch'))
    check_bitmap('header', BASE + ma.header_hook, BASE + ma.header_hook + 24, a.vram, 0, 0, r.image[mb + 512:mb + 624] + b'U' * 912)
    for i in range(16):
        ptr = int.from_bytes(r.image[mb + 768 + 16 * i:mb + 772 + 16 * i], 'big') - BASE
        check_bitmap('icon', BASE + ma.icon_hook, BASE + ma.icon_hook + 34, a.vram, i, 0, r.image[ptr:ptr + 68])
    positions = resolve_sources(b, load_sources())
    entries = load_raw_menus(LOCALE / 'raw-menus.tsv')
    for e in entries:
        pos = positions[e.index]
        img = menu_icon(b[pos:pos + 24], e.translation, glyphs)
        slot = e.index % 24 + 1
        off = (slot - 1) * 24
        check_bitmap('raw', BASE + rr.abi.hook - 10, 3735879680, rr.abi.ram, BASE + pos, slot, b'U' * off + img + b'U' * (1000 - off))
    restored = bytearray(r.image)
    for off, orig, after in r.ranges:
        if restored[off:off + len(after)] != after:
            raise ValueError('inverse range mismatch')
        restored[off:off + len(orig)] = orig
    if bytes(restored) != b:
        raise ValueError('inverse image mismatch')
    return {'sample': p.name, 'routes': len(counts), 'glyph_pixels': sum(counts), 'header': 1, 'icons': 16, 'raw': 34, 'reversible': True, 'whole_machine_boot_tested': False}
for p in args.images:
    with tempfile.TemporaryDirectory(prefix='csw-sh3-') as folder:
        print(json.dumps(verify_sample(p, Path(folder))), flush=True)
