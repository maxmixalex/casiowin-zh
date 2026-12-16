# SPDX-License-Identifier: GPL-3.0-only
import json
import os
import shutil
import tempfile
import unittest
from dataclasses import replace
from itertools import pairwise
from pathlib import Path

from casiowin_zh.bitmap import Bitmap, menu_icon
from casiowin_zh.build import (
    LANG_SHA256,
    MANIFEST_SHA256,
    MENU_SHA256,
    ROM_SIZE,
    build_localization,
    require_rom,
)
from casiowin_zh.catalog import (
    CONTEXT_GAP_CODE,
    CONTEXT_GAP_WIDTH,
    CONTEXT_GROUP,
    CONTEXT_GROUP_LIMIT,
    CONTEXT_POOL_LIMIT,
    CONTEXT_RECORD,
    CONTEXT_RECORD_LIMIT,
    GLYPH_EXTENSION_CAPACITY,
    GLYPH_EXTENSION_LIMIT,
    GLYPH_PRIMARY_CAPACITY,
    GLYPH_RECORD_SIZE,
    GLYPH_TABLE_LIMIT,
    LOCALE,
    PIXEL_RECORD,
    PROGRAM_COMMAND_MENU_IDS,
    TARGET,
    ContextRule,
    compile_context,
    compile_context_pool,
    compile_glyphs,
    compile_pixel_labels,
    context_leading_padding,
    context_text_width,
    encode_context_field,
    encode_text,
    load_context,
    load_glyphs,
    load_menus,
    load_object,
    load_pixel_labels,
    load_portable_glyphs,
    load_raw_menus,
    mixed_script_boundary,
    native_centered_dialog,
    pack_context_pattern,
    portable_context_label,
    text_width,
)
from casiowin_zh.native import COUNTS, OFFSETS, read_native, sha256, unpack_resource


class BuildTest(unittest.TestCase):
    def test_menu_catalog(self) -> None:
        catalog = load_menus()
        self.assertEqual(len(catalog), 638)
        self.assertEqual(len({row.index for row in catalog}), 638)
        glyphs = load_glyphs()
        self.assertTrue(all(c in glyphs for row in catalog for c in row.translation))
        by_id = {row.index: row.translation for row in catalog}
        self.assertEqual(by_id[755], "坐标")
        self.assertEqual(by_id[757], "轴")
        self.assertEqual(by_id[816], "期初")
        self.assertEqual(by_id[817], "期末")
        self.assertEqual(by_id[697], "每年")
        self.assertEqual(by_id[707], "半年")
        self.assertEqual(by_id[708], "交集")
        self.assertEqual(by_id[709], "并集")
        self.assertEqual(by_id[1106], "切换")
        self.assertEqual(by_id[1112], "点积")
        self.assertEqual(by_id[1111], "叉积")
        self.assertEqual(by_id[142], "发送")
        self.assertEqual(by_id[966], "列首")
        self.assertEqual(by_id[967], "行首")
        self.assertEqual(by_id[968], "列尾")
        self.assertEqual(by_id[969], "行尾")
        self.assertEqual(by_id[1000], "主储")
        self.assertEqual(by_id[309], "符号")
        self.assertEqual(by_id[1042], "类别")
        for first, second in ((8, 461), (9, 462), (21, 455), (22, 456), (26, 443), (30, 432)):
            self.assertEqual(by_id[first], by_id[second])

    def test_raw_menu_catalog(self) -> None:
        catalog = load_raw_menus()
        self.assertEqual(len(catalog), 34)
        by_offset = {entry.index: entry.translation for entry in catalog}
        self.assertEqual(by_offset[0x1F988F], "实时")
        self.assertEqual(by_offset[0x1F98A7], "快速")
        self.assertEqual(by_offset[0x1DD072], "帮助")
        self.assertEqual(by_offset[0x1F4557], "校准")
        self.assertTrue({0x1F9A0F, 0x1F9A27, 0x1F9AB7, 0x1F9847}.isdisjoint(by_offset))
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "raw-menus.tsv"
            path.write_text("offset\tsource\ttranslation\n123456\tTEST\t测试\n", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "raw menu offset"):
                load_raw_menus(path)

    def test_channel_values_precede_generic_fields(self) -> None:
        rules = load_context()
        values = {
            b"Voltage": "电压",
            b"Temperature": "温度",
            b"Optical": "光学",
            b"Barometer": "气压计",
        }
        for caller in (0x800CEEB0, 0x800CEEBC):
            for channel in range(1, 4):
                prefix = f" CH {channel}  :".encode()
                matching = [r for r in rules if r.caller == caller and r.pattern.startswith(prefix)]
                self.assertEqual(matching[-1].pattern, prefix + b"\x02")
                self.assertEqual(
                    {r.pattern[len(prefix) : -1]: r.secondary_translation for r in matching[:-1]},
                    values,
                )
                for rule in matching[:-1]:
                    self.assertEqual((rule.secondary_start, rule.secondary_end), (8, 21))

    def test_message_inventory(self) -> None:
        glyphs = load_glyphs()
        self.assertEqual(len(load_object(LOCALE / "messages.json")), 80)
        self.assertEqual(
            sum(g.code is not None and g.scope != "help" for g in glyphs.values()), 464
        )
        self.assertEqual(sum(g.scope == "context" for g in glyphs.values()), 280)
        self.assertEqual(sum(g.scope == "help" for g in glyphs.values()), 102)

    def test_sh3_glyph_supplement(self) -> None:
        stock = load_glyphs()
        sh3 = load_glyphs(supplement=LOCALE / "glyphs-sh3.json")
        self.assertNotIn("继", stock)
        self.assertEqual(sh3["继"].scope, "context")
        self.assertEqual(sh3["继"].rows, bytes.fromhex("5a945e94da10de00"))
        self.assertEqual({k: sh3[k] for k in stock}, stock)
        self.assertEqual(len(sh3), len(stock) + 2)
        self.assertNotIn("母", stock)
        self.assertEqual(sh3["母"].rows, bytes.fromhex("3c3424fe547e0c00"))
        self.assertEqual(sh3["母"].scope, "context")
        with self.assertRaisesRegex(ValueError, "Supplement redefines"):
            load_glyphs(supplement=LOCALE / "glyphs.json")

    def test_context_tables(self) -> None:
        rules = load_context()
        glyphs = load_glyphs()
        self.assertEqual(len(rules), 1696)
        self.assertEqual(sum(bool(r.secondary_translation) for r in rules), 343)
        records, pool, directory = compile_context(rules, glyphs)
        self.assertEqual(len(records), 12864)
        self.assertEqual(len(directory), 2992)
        self.assertEqual(len(pool), 18966)
        primary, extension = compile_glyphs(glyphs)
        self.assertEqual((len(primary), len(extension)), (4090, 570))

    def test_stat_graph_switch_preserves_colon_and_states(self) -> None:
        callers = {0x80187C0A, 0x80187C16}
        rules = [rule for rule in load_context() if rule.caller in callers]
        self.assertEqual(len(rules), 12)
        expected = {
            (caller, f"StatGraph{number}  :{state}".encode() + b"\0"): (
                f"统计图{number}",
                label,
            )
            for caller in callers
            for number in range(1, 4)
            for state, label in (("DrawOn", "开"), ("DrawOff", "关"))
        }
        for rule in rules:
            self.assertEqual((rule.x, rule.bound, rule.start, rule.end), (0, 21, 0, 12))
            self.assertEqual((rule.secondary_start, rule.secondary_end), (13, 21))
            self.assertEqual(
                (rule.translation, rule.secondary_translation),
                expected.pop((rule.caller, rule.pattern)),
            )
        self.assertFalse(expected)

    def test_exam_confirmation_and_sensor_padding(self) -> None:
        rules = load_context()
        for caller in (0x801B36AE, 0x801B36CE):
            for name, translated in (
                (b"UVA", "UVA 紫外线"),
                (b"UVB", "UVB 紫外线"),
                (b"pH", "pH 值"),
            ):
                rule = next(
                    r for r in rules if r.caller == caller and r.pattern[1:].startswith(name)
                )
                self.assertEqual(rule.translation, translated)
        exam = {r.caller: r for r in rules if 0x8014DEF6 <= r.caller <= 0x8014DF3A}
        self.assertEqual(len(exam), 5)
        self.assertEqual(exam[0x8014DEF6].translation.strip(), "确定重置?")
        self.assertEqual(exam[0x8014DF1A].translation.strip(), "考试模式")
        self.assertEqual(exam[0x8014DF2A].translation.strip(), "是:[F1]")
        self.assertEqual(exam[0x8014DF3A].translation.strip(), "否:[F6]")

    def test_eactivity_capacity_preserves_numeric_fields(self) -> None:
        rules = {rule.caller: rule for rule in load_context()}
        for caller in (0x800D7206, 0x800D72BE):
            rule = rules[caller]
            self.assertEqual(rule.pattern, b"\xf9\xc9" * 12 + b" Bytes \0")
            self.assertEqual((rule.x, rule.bound, rule.start, rule.end), (0, 0, 12, 19))
            self.assertEqual(rule.translation, " 字节")
        self.assertEqual(rules[0x800D71C6].translation, "数据总量")
        self.assertEqual(rules[0x800D721A].translation, "可用空间")
        self.assertEqual(rules[0x800D6BC4].translation, "删除行?")

    def test_picture_dialog_preserves_native_input_field(self) -> None:
        rules = load_context()
        for caller in (0x80136DCC, 0x80169C3A):
            rule = next(r for r in rules if r.caller == caller and b"Pict[" in r.pattern)
            self.assertEqual(rule.pattern, b"  Pict[1~20]:    \0")
            self.assertEqual((rule.x, rule.bound, rule.start, rule.end), (2, 0, 4, 15))
            self.assertEqual(rule.translation, " 图片[1~20]:")
            self.assertLessEqual(text_width(rule.translation), (rule.end - rule.start) * 6)
        glyphs = load_glyphs()
        self.assertEqual(glyphs["片"].scope, "context")
        self.assertEqual(glyphs["片"].rows, bytes.fromhex("48487e407c448400"))

    def test_setup_digit_fields_preserve_original_digit(self) -> None:
        rules = load_context()
        for caller in (0x8016AB2A, 0x8016AB56):
            for prefix, translation in ((b"Fix", "定点"), (b"Sci", "科学")):
                matching = [
                    rule
                    for rule in rules
                    if rule.caller == caller and rule.pattern.startswith(prefix)
                ]
                self.assertEqual(len(matching), 1)
                rule = matching[0]
                self.assertEqual(rule.pattern, prefix + b"\x01\0")
                self.assertEqual((rule.x, rule.bound, rule.start, rule.end), (13, 20, 13, 16))
                self.assertEqual(rule.translation, translation)

    def test_statistics_fields_preserve_values(self) -> None:
        rules = load_context()
        labels = {
            (b"Data    :\x02", 8, "数据"),
            (b"List\x02", 4, "列表"),
            (b"Freq\x02", 4, "频数"),
            (b"Save Res:\x02", 8, "保存结果"),
            (b"C-Level :\x02", 8, "置信水平"),
            (b"Execute".ljust(21) + b"\0", 20, "执行"),
        }
        for caller in (0x8006F884, 0x8006F890):
            actual = {
                (rule.pattern, rule.end, rule.translation)
                for rule in rules
                if rule.caller == caller and (rule.x, rule.bound, rule.start) == (0, 20, 0)
            }
            self.assertLessEqual(labels, actual)

    def test_central_tail_precedes_generic_rule(self) -> None:
        menus = {row.index: row.translation for row in load_menus()}
        self.assertEqual(menus[91], "中心")
        self.assertEqual(menus[566], "倍率")
        self.assertEqual(menus[574], "倍率")
        self.assertEqual(menus[588], "横倍")
        self.assertEqual(menus[589], "纵倍")
        self.assertEqual(menus[1080], "上页")
        self.assertEqual(menus[1081], "下页")
        rules = load_context()
        for caller in (0x8006F884, 0x8006F890):
            matching = [
                rule for rule in rules if rule.caller == caller and rule.pattern.startswith(b"Tail")
            ]
            exact = next(rule for rule in matching if rule.pattern == b"Tail    :Central\0")
            generic = next(rule for rule in matching if rule.pattern == b"Tail    :\x02")
            self.assertLess(matching.index(exact), matching.index(generic))
            self.assertEqual(exact.translation, "区域")
            self.assertEqual(exact.secondary_translation, "中间")
            self.assertEqual((exact.secondary_start, exact.secondary_end), (9, 20))

    def test_open_frame_descenders(self) -> None:
        glyphs = load_glyphs()
        stock = bytes.fromhex("ffffe08000009f0000800000800000800000800000818080")
        rendered = menu_icon(stock, "上页", glyphs)
        self.assertEqual(rendered[:3], stock[:3])
        self.assertEqual(rendered, menu_icon(stock[:-3] + bytes.fromhex("800000"), "上页", glyphs))
        for y in range(1, 8):
            self.assertEqual(rendered[3 * y] & 0x80, stock[3 * y] & 0x80)
            self.assertEqual(rendered[3 * y + 2] & 31, stock[3 * y + 2] & 31)
        # A graphic or an unknown frame must not be treated as a plain label.
        graphic = bytearray(stock)
        graphic[3] |= 0x40
        with self.assertRaises(ValueError):
            menu_icon(bytes(graphic), "上页", glyphs)

    def assert_menu_padding(self, original: bytes, rendered: bytes) -> None:
        top = int.from_bytes(original[:3], "big")
        shape = int.from_bytes(original[-3:], "big") & 0xFFFFE0
        filled = shape in (0xFFFF00, 0xFFFFE0, 0xFFFF80)
        right = 18 if top == 0xFFFFC0 else 19
        image = Bitmap(24, 8, rendered)
        self.assertEqual(rendered[:3], original[:3])
        for y in range(8):
            self.assertEqual(rendered[y * 3 + 2] & 31, original[y * 3 + 2] & 31)
        if filled:
            self.assertEqual(rendered[-3] & 128, original[-3] & 128)
            self.assertEqual(
                int.from_bytes(rendered[-3:], "big") & ~int.from_bytes(original[-3:], "big"),
                0,
            )
            for y in range(1, 7):
                edge = right
                if shape != 0xFFFFE0:
                    edge -= max(0, y - (3 if shape == 0xFFFF80 else 4))
                self.assertTrue(image.get(0, y))
                self.assertTrue(image.get(edge - 1, y))
        elif top:
            self.assertFalse(any(image.get(x, 1) for x in range(1, right)))
            for y in range(1, 8):
                self.assertTrue(image.get(0, y))
                self.assertFalse(image.get(1, y))
                self.assertFalse(image.get(right - 1, y))

    def test_inverse_menu_retains_seven_rows(self) -> None:
        glyphs = load_glyphs()
        original = bytes.fromhex("ffffe0" * 7 + "ffff00")
        rendered = menu_icon(original, "全删", glyphs)
        image = Bitmap(24, 8, rendered)
        self.assert_menu_padding(original, rendered)
        self.assertNotEqual(rendered[-3:], original[-3:])
        for index, char in enumerate("全删"):
            for y, row in enumerate(glyphs[char].rows[:7]):
                for x in range(7):
                    self.assertEqual(
                        image.get(1 + index * 8 + x, y + 1), not bool(row & (128 >> x))
                    )

    def test_menu_frame_padding(self) -> None:
        glyphs = load_glyphs()
        originals = (
            bytes.fromhex("ffffe0" + "800000" * 7),
            bytes.fromhex("ffffe0" * 8),
            bytes.fromhex("ffffe0" * 7 + "ffff00"),
            bytes.fromhex("ffffe0" * 7 + "ffff80"),
        )
        for original in originals:
            for label in ("切换", "矩阵", "计算", "向量", "深"):
                self.assert_menu_padding(original, menu_icon(original, label, glyphs))

    def test_contrast_endpoint_spacing(self) -> None:
        rule = next(rule for rule in load_context() if rule.caller == 0x80191CD6)
        self.assertEqual((rule.start, rule.end, rule.translation), (0, 6, "    浅"))
        self.assertEqual(text_width(rule.translation), 32)
        self.assertEqual((rule.secondary_start, rule.secondary_translation), (16, "深"))

    @staticmethod
    def expand_pattern(packed: bytes) -> bytes:
        """Independent test decoder for the V6 match-only run tokens."""
        expanded = bytearray()
        pos = 0
        while pos < len(packed):
            op = packed[pos]
            pos += 1
            if op in (4, 5):
                count = packed[pos]
                pos += 1
                if count == 0:
                    raise ValueError("Zero-length context run")
                expanded.extend((b" " if op == 4 else b"\xf9\xc9") * count)
            else:
                expanded.append(op)
        return bytes(expanded)

    def test_parametric_mode_titles_preserve_native_fields(self) -> None:
        group = [rule for rule in load_context() if rule.caller == 0x80168356]
        self.assertEqual(len(group), 6)
        for rule, prefix in zip(group[:3], group[3:], strict=True):
            self.assertEqual(rule.pattern, prefix.pattern[:-1] + b"Param\0")
            self.assertEqual(rule.translation, prefix.translation)
            self.assertEqual((rule.x, rule.bound, rule.start, rule.end), (0, 21, 0, 12))
            self.assertEqual((rule.secondary_start, rule.secondary_end), (13, 21))
            self.assertEqual(rule.secondary_translation, "参数")

    def test_context_pattern_run_encoding(self) -> None:
        examples = (
            (b"  \0", b"  \0"),
            (b"   X\0", b"\x04\x03X\0"),
            (b"\xf9\xc9\xf9\xc9 X\x02", b"\x05\x02 X\x02"),
            (b" " * 256 + b"\0", b"\x04\xff \0"),
            (b"\xf9\xc9" * 256 + b"\x01\x03\0", b"\x05\xff\xf9\xc9\x01\x03\0"),
        )
        for original, expected in examples:
            with self.subTest(original=original):
                packed = pack_context_pattern(original)
                self.assertEqual(packed, expected)
                self.assertEqual(self.expand_pattern(packed), original)
        for op in (4, 5, 6):
            with self.assertRaisesRegex(ValueError, "Reserved context pattern"):
                pack_context_pattern(bytes((op, 0)))

    @classmethod
    def decode_context_pattern(cls, pool: bytes, offset: int) -> bytes:
        """Independent decoder; reject forward/nested links and truncated tokens."""
        packed = bytearray()
        linked = False
        while 0 < offset < len(pool):
            op = pool[offset]
            offset += 1
            if op == 6:
                if linked or offset + 2 > len(pool):
                    raise ValueError("Invalid context suffix")
                target = int.from_bytes(pool[offset : offset + 2], "big")
                if not 0 < target < offset - 1:
                    raise ValueError("Non-backward context suffix")
                offset = target
                linked = True
                continue
            packed.append(op)
            if op in (0, 2):
                return cls.expand_pattern(bytes(packed))
            if op in (4, 5):
                if offset >= len(pool) or not pool[offset]:
                    raise ValueError("Truncated context run")
                packed.append(pool[offset])
                offset += 1
        raise ValueError("Unterminated context pattern")

    def test_context_suffix_interning(self) -> None:
        patterns = {b"ABC-common-tail\0", b"XYZ-common-tail\0", b"common-tail\0"}
        pool, offsets, text = compile_context_pool(patterns, {b"native text\0"})
        self.assertLess(len(pool), 1 + sum(map(len, patterns)) + len(b"native text\0"))
        for pattern, offset in offsets.items():
            self.assertEqual(self.decode_context_pattern(pool, offset), pattern)
        start = text[b"native text\0"]
        self.assertEqual(pool[start : start + 12], b"native text\0")
        self.assertEqual(pool[offsets[b"XYZ-common-tail\0"] + 3], 6)
        # A run count is not a token start, even if equal to a valid opcode.
        packed = {b"AA\x04\x06tail\0", b"BB\x04\x06tail\0", b"tail\0"}
        pool, offsets, _ = compile_context_pool(packed, set())
        for pattern, offset in offsets.items():
            self.assertEqual(
                self.decode_context_pattern(pool, offset), self.expand_pattern(pattern)
            )
        with self.assertRaisesRegex(ValueError, "Non-backward"):
            self.decode_context_pattern(b"\0\x06\x00\x01", 1)
        with self.assertRaisesRegex(ValueError, "Invalid context suffix"):
            self.decode_context_pattern(b"\0\x06\x00\x00\x06\x00\x01", 4)

    def test_context_mixed_script_spacing(self) -> None:
        glyphs = load_glyphs(supplement=LOCALE / "glyphs-sh3.json")
        token = CONTEXT_GAP_CODE.to_bytes(2, "big")
        rule = ContextRule(0x80012340, 0, 21, 0, 21, b"Row m\0", "交换m行与n行", 0, 0, "")
        native = encode_text(rule.translation, glyphs, context=True)
        spaced = encode_context_field(rule, glyphs, mixed_spacing=True)
        self.assertEqual(spaced.count(token), 4)
        self.assertEqual(spaced.replace(token, b""), native)
        self.assertEqual(
            context_text_width(rule.translation, True),
            text_width(rule.translation) + 4 * CONTEXT_GAP_WIDTH,
        )
        self.assertEqual(encode_context_field(rule, glyphs), native)
        records, pool, _ = compile_context([rule], glyphs, mixed_spacing=True)
        _, start, *_ = CONTEXT_RECORD.unpack_from(records)
        self.assertEqual(pool[start : start + len(spaced)], spaced)
        with self.assertRaisesRegex(ValueError, "exceeds its native field"):
            compile_context([replace(rule, end=9)], glyphs, mixed_spacing=True)
        for text in ("矩阵", "Mat Ans", "按 EXE", "是:[F1]", "列表[1~26]"):
            r = replace(rule, translation=text)
            self.assertEqual(
                encode_context_field(r, glyphs, mixed_spacing=True),
                encode_text(text, glyphs, context=True),
            )
        self.assertEqual(context_text_width("X最小", True), 24)
        self.assertEqual(context_text_width("通道1", True), 24)
        self.assertTrue(all(g.code != CONTEXT_GAP_CODE for g in glyphs.values()))

    def test_global_spacing_policy(self) -> None:
        glyphs = load_glyphs(supplement=LOCALE / "glyphs-sh3.json")
        portable_glyphs = load_portable_glyphs(LOCALE, "sh4a")
        token = CONTEXT_GAP_CODE.to_bytes(2, "big")
        checked = 0
        for path in sorted(LOCALE.glob("context*.tsv")):
            field_glyphs = (
                portable_glyphs
                if path.name in ("context-portable.tsv", "context-legacy.tsv")
                else glyphs
            )
            for rule in load_context(path):
                for field in (rule.translation, rule.secondary_translation):
                    if not field:
                        continue
                    joins = sum(mixed_script_boundary(a, b) for a, b in pairwise(field))
                    plain = encode_text(field, field_glyphs, context=True)
                    spaced = encode_text(field, field_glyphs, context=True, mixed_spacing=True)
                    self.assertEqual(spaced.replace(token, b""), plain)
                    self.assertEqual(spaced.count(token), joins)
                    self.assertEqual(context_text_width(field, True), text_width(field) + 2 * joins)
                    checked += joins
        self.assertGreater(checked, 100)
        self.assertEqual(encode_text("X最小", glyphs, context=True, mixed_spacing=True)[1:3], token)
        self.assertEqual(encode_text("通道1", glyphs, context=True, mixed_spacing=True)[4:6], token)
        # Current bitmap-only menus contain no mixed-script joins.
        for menu in (*load_menus(), *load_menus(LOCALE / "menus-portable.tsv"), *load_raw_menus()):
            self.assertEqual(
                context_text_width(menu.translation, True), text_width(menu.translation)
            )

    def test_compact_context_round_trip(self) -> None:
        rules = load_context()
        glyphs = load_glyphs()
        records, pool, directory = compile_context(rules, glyphs)
        self.assertEqual(CONTEXT_RECORD.size, 12)
        self.assertEqual(CONTEXT_GROUP.size, 8)
        self.assertEqual(records[-CONTEXT_RECORD.size :], bytes(CONTEXT_RECORD.size))
        self.assertEqual(directory[-CONTEXT_GROUP.size :], bytes(CONTEXT_GROUP.size))
        callers = sorted({rule.caller for rule in rules})
        referenced: set[int] = set()
        for group_index, expected_caller in enumerate(callers):
            caller, begin, end = CONTEXT_GROUP.unpack_from(
                directory, group_index * CONTEXT_GROUP.size
            )
            self.assertEqual(caller, expected_caller)
            self.assertEqual(begin % CONTEXT_RECORD.size, 0)
            self.assertLess(begin, end)
            self.assertLessEqual(end, len(records) - CONTEXT_RECORD.size)
            referenced.update(range(begin, end, CONTEXT_RECORD.size))
            expected = [rule for rule in rules if rule.caller == caller]
            self.assertEqual(end - begin, len(expected) * CONTEXT_RECORD.size)
            for index, rule in enumerate(expected):
                pattern, first, x, bound, start, stop, second, s_start, s_end = (
                    CONTEXT_RECORD.unpack_from(records, begin + index * CONTEXT_RECORD.size)
                )
                self.assertEqual(
                    (x, bound, start, stop, s_start, s_end),
                    (
                        rule.x,
                        rule.bound,
                        rule.start
                        | (0x80 if rule.date_layout else 0x40 if rule.duration_layout else 0),
                        rule.end,
                        rule.secondary_start | (0x80 if rule.numeric_unit_gap else 0),
                        rule.secondary_end,
                    ),
                )
                self.assertGreater(pattern, 0)
                self.assertEqual(self.decode_context_pattern(pool, pattern), rule.pattern)
                text = encode_text(rule.translation, glyphs, context=True)
                self.assertGreater(first, 0)
                self.assertEqual(pool[first : first + len(text)], text)
                if rule.secondary_translation:
                    text = encode_text(rule.secondary_translation, glyphs, context=True)
                    self.assertGreater(second, 0)
                    self.assertEqual(pool[second : second + len(text)], text)
                else:
                    self.assertEqual(second, 0)
        self.assertEqual(
            referenced, set(range(0, len(records) - CONTEXT_RECORD.size, CONTEXT_RECORD.size))
        )
        self.assertEqual(compile_context(rules, glyphs), (records, pool, directory))

    def test_context_directory_capacity_and_precedence(self) -> None:
        glyphs = load_glyphs()
        rule = load_context()[0]
        capacity = CONTEXT_GROUP_LIMIT // CONTEXT_GROUP.size - 1
        self.assertEqual(capacity, 511)
        groups = [replace(rule, caller=0x80010000 + i * 2) for i in range(capacity)]
        _, _, directory = compile_context(groups, glyphs)
        self.assertEqual(len(directory), CONTEXT_GROUP_LIMIT)
        with self.assertRaisesRegex(ValueError, "caller directory"):
            compile_context([*groups, replace(rule, caller=0x80020000)], glyphs)
        # Interleaving other callers must not change same-caller match precedence.
        first = replace(rule, caller=0x80010000, pattern=b"Tail:Central\0")
        generic = replace(first, pattern=b"Tail:\x02")
        other = replace(first, caller=0x80020000)
        records, pool, directory = compile_context([first, other, generic], glyphs)
        caller, begin, end = CONTEXT_GROUP.unpack_from(directory)
        self.assertEqual((caller, begin, end), (first.caller, 0, 2 * CONTEXT_RECORD.size))
        for i, expected in enumerate((first, generic)):
            offset = CONTEXT_RECORD.unpack_from(records, i * CONTEXT_RECORD.size)[0]
            self.assertEqual(self.decode_context_pattern(pool, offset), expected.pattern)

    def test_context_group_interning_and_subranges(self) -> None:
        glyphs = load_glyphs()
        rule = load_context()[0]
        a = replace(rule, pattern=b"EXACT\0")
        b = replace(rule, pattern=b"EX\x02")
        c = replace(rule, pattern=b"OTHER\0")
        callers = [0x80010000 + i * 2 for i in range(511)]
        groups = [replace(row, caller=caller) for caller in callers for row in (a, b, c)]
        # 1,533 logical records share three physical records, without widening
        # any caller's scan range or changing its first-match precedence.
        records, _, directory = compile_context(groups, glyphs)
        self.assertEqual(len(records), 4 * CONTEXT_RECORD.size)
        for i, caller in enumerate(callers):
            self.assertEqual(
                CONTEXT_GROUP.unpack_from(directory, i * CONTEXT_GROUP.size),
                (caller, 0, 3 * CONTEXT_RECORD.size),
            )
        sub = [replace(row, caller=callers[1]) for row in (b, c)]
        rev = [replace(row, caller=callers[2]) for row in (c, b)]
        full = [replace(row, caller=callers[0]) for row in (a, b, c)]
        records, _, directory = compile_context([*full, *sub, *rev], glyphs)
        self.assertEqual(len(records), 6 * CONTEXT_RECORD.size)
        self.assertEqual(
            CONTEXT_GROUP.unpack_from(directory, CONTEXT_GROUP.size),
            (callers[1], CONTEXT_RECORD.size, 3 * CONTEXT_RECORD.size),
        )
        self.assertEqual(
            CONTEXT_GROUP.unpack_from(directory, 2 * CONTEXT_GROUP.size),
            (callers[2], 3 * CONTEXT_RECORD.size, 5 * CONTEXT_RECORD.size),
        )

    def test_audited_groups_share_physical_records(self) -> None:
        _, _, directory = compile_context(load_context(), load_glyphs())
        ranges = {
            caller: (begin, end) for caller, begin, end in CONTEXT_GROUP.iter_unpack(directory)
        }
        for first, second in ((0x801B36AE, 0x801B36CE), (0x8006F884, 0x8006F890)):
            self.assertEqual(ranges[first], ranges[second])
        for subset, superset in ((0x800CEEB0, 0x800CEEBC), (0x8019D378, 0x800B540E)):
            start, end = ranges[subset]
            outer_start, outer_end = ranges[superset]
            self.assertLessEqual(outer_start, start)
            self.assertLessEqual(end, outer_end)

    def test_sensor_chooser_preserves_selection_geometry(self) -> None:
        rules = load_context()
        selected, unselected = (
            [r for r in rules if r.caller == caller] for caller in (0x801B36AE, 0x801B36CE)
        )
        self.assertEqual(len(selected), 61)
        self.assertEqual([replace(r, caller=0x801B36CE) for r in selected[:49]], unselected[:49])
        self.assertCountEqual(
            [replace(r, caller=0x801B36CE) for r in selected[49:]], unselected[49:]
        )
        for rule in selected:
            start = 10 if rule.translation == "(差分)" else 3
            self.assertEqual((rule.x, rule.bound, rule.start, rule.end), (2, 0, start, 18))
            self.assertFalse(rule.secondary_translation)
        self.assertIn("二氧化碳", {r.translation for r in selected})
        self.assertIn("热电偶", {r.translation for r in selected})

    def test_compact_glyph_round_trip(self) -> None:
        glyphs = load_glyphs()
        primary, extension = compile_glyphs(glyphs)
        encoded = primary[:-GLYPH_RECORD_SIZE] + extension
        self.assertEqual(GLYPH_RECORD_SIZE, 10)
        expected = []
        for _, glyph in sorted(glyphs.items()):
            if glyph.code is not None and glyph.scope != "help":
                expected.append(
                    glyph.code.to_bytes(2, "big")
                    + glyph.rows[:7]
                    + bytes([int(glyph.scope == "context")])
                )
        self.assertEqual(encoded, b"".join(expected) + bytes(GLYPH_RECORD_SIZE))
        self.assertLessEqual(len(primary), GLYPH_TABLE_LIMIT)
        self.assertLessEqual(len(extension), GLYPH_EXTENSION_LIMIT)

    def test_glyph_bank_capacity_and_termination(self) -> None:
        glyph = next(g for g in load_glyphs().values() if g.code is not None and g.scope != "help")
        capacity = GLYPH_PRIMARY_CAPACITY + GLYPH_EXTENSION_CAPACITY
        self.assertEqual(capacity, 560)
        synthetic = {chr(0x4E00 + i): replace(glyph, code=0xE521 + i) for i in range(capacity)}
        primary, extension = compile_glyphs(synthetic)
        self.assertEqual(len(primary), (GLYPH_PRIMARY_CAPACITY + 1) * GLYPH_RECORD_SIZE)
        self.assertEqual(len(extension), (GLYPH_EXTENSION_CAPACITY + 1) * GLYPH_RECORD_SIZE)
        for bank in (primary, extension):
            self.assertEqual(bank[-GLYPH_RECORD_SIZE:], bytes(GLYPH_RECORD_SIZE))
        synthetic[chr(0x4E00 + capacity)] = replace(glyph, code=0xE521 + capacity)
        with self.assertRaisesRegex(ValueError, "Glyph table"):
            compile_glyphs(synthetic)

    def test_compact_capacity_and_overflow(self) -> None:
        rules = load_context()
        glyphs = load_glyphs()
        rule = rules[0]
        capacity = CONTEXT_RECORD_LIMIT // CONTEXT_RECORD.size - 1
        self.assertEqual(capacity, 1172)
        synthetic = [
            replace(rule, pattern=f"UNIQUE-FIELD-{i:04d}-END".encode() + b"\0") for i in range(750)
        ]
        records, pool, directory = compile_context(synthetic, glyphs)
        self.assertLessEqual(len(directory), CONTEXT_GROUP_LIMIT)
        self.assertLessEqual(len(records), CONTEXT_RECORD_LIMIT)
        self.assertGreater(len(pool), 0x3000)
        self.assertLessEqual(len(pool), CONTEXT_POOL_LIMIT)
        with self.assertRaisesRegex(ValueError, "rule table"):
            compile_context([rule] * (capacity + 1), glyphs)
        with self.assertRaisesRegex(ValueError, "text pool"):
            compile_context([replace(rule, pattern=b"A" * CONTEXT_POOL_LIMIT + b"\0")], glyphs)

    def test_statistics_catalog(self) -> None:
        rules = load_context()
        headings = [rule for rule in rules if rule.caller == 0x8006EECA]
        self.assertEqual(len(headings), 41)
        self.assertEqual(len({rule.pattern for rule in headings}), 41)
        menus = {row.index: row.translation for row in load_menus()}
        self.assertEqual(menus[824], "方差")
        self.assertEqual(menus[831], "单样")
        self.assertEqual(menus[836], "密度")
        self.assertEqual(menus[846], "累计")
        self.assertEqual(menus[1082], "拟合")

    def test_setup_fields_and_list_bank_digits(self) -> None:
        rules = load_context()
        fields = {
            b"Dynamic Type\0": "动态类型",
            b"Locus\0": "轨迹",
            b"Auto Calc\0": "自动计算",
            b"Show Cell\0": "单元格显示",
            b"Q1Q3 Type\0": "四分位算法",
        }
        for caller in (0x8016AADA, 0x8016AAE8):
            actual = {
                rule.pattern: rule.translation
                for rule in rules
                if rule.caller == caller and (rule.x, rule.bound) == (0, 12)
            }
            for pattern, translation in fields.items():
                self.assertEqual(actual[pattern], translation)
        for caller in (0x8016AB2A, 0x8016AB56):
            matching = [
                rule for rule in rules if rule.caller == caller and rule.pattern.startswith(b"File")
            ]
            self.assertEqual(len(matching), 6)
            for digit, rule in enumerate(matching, 1):
                self.assertEqual(rule.pattern, f"File{digit}".encode() + b"\0")
                self.assertEqual((rule.x, rule.bound, rule.start, rule.end), (13, 20, 13, 20))
                self.assertEqual(rule.translation, f"文件{digit}")
        self.assertFalse(any(rule.pattern.startswith(b"List\x01") for rule in rules))

    def test_extended_context_codes_are_scoped(self) -> None:
        glyphs = load_glyphs()
        extra = [
            glyph
            for glyph in glyphs.values()
            if glyph.code is not None and 0xE6C0 <= glyph.code <= 0xE6DE
        ]
        self.assertEqual(len(extra), 31)
        self.assertTrue(all(glyph.scope == "context" for glyph in extra))

    def test_matrix_and_vector_wildcards(self) -> None:
        rules = load_context()
        wildcards = [rule for rule in rules if b"\x03" in rule.pattern]
        self.assertEqual(len(wildcards), 4)
        for caller in (0x8014FD9A, 0x8014FDA4):
            for name in (b"Mat", b"Vct"):
                for variable in (b"\x03       ", b"Ans     "):
                    pattern = name + b" " + variable + b":None\x02"
                    matching = [
                        rule for rule in rules if rule.caller == caller and rule.pattern == pattern
                    ]
                    self.assertEqual(len(matching), 1)
                    self.assertEqual(matching[0].translation, "未定义")
                    self.assertEqual((matching[0].start, matching[0].end), (13, 21))

    def test_portable_dimension_label_is_mode_neutral(self) -> None:
        rules = load_context()
        dimension = [r for r in rules if r.pattern.startswith(b"\xf9\xc9\xf9\xc9Dimension m")]
        self.assertEqual(len(dimension), 1)
        rule = dimension[0]
        self.assertEqual(rule.translation, "矩阵维数")
        portable = portable_context_label(rule)
        self.assertEqual(portable.translation, "维数")
        self.assertEqual(portable.pattern, rule.pattern)
        self.assertEqual((portable.start, portable.end), (rule.start, rule.end))
        self.assertEqual(rule.translation, "矩阵维数")

    def test_portable_dialog_centering(self) -> None:
        glyphs = load_glyphs()
        rules = load_context() + load_context(LOCALE / "context-legacy.tsv")
        count = 0
        for original in rules:
            portable = portable_context_label(original)
            if not portable.centered:
                continue
            count += 1
            self.assertFalse(original.centered)
            self.assertEqual(portable.pattern, original.pattern)
            self.assertEqual((portable.start, portable.end), (2, 19))
            self.assertEqual(portable_context_label(portable), portable)
            self.assertTrue(
                original.start <= 3
                or native_centered_dialog(portable.pattern, 0, 0)
                or portable.pattern[4:-1].strip()
                in (
                    b"Store In",
                    b"Recall From",
                    b"Graph Memory",
                    b"V-Win Memory",
                    b"Picture Memory",
                )
            )
            padding = context_leading_padding(portable, mixed_spacing=True)
            self.assertLessEqual(
                abs(2 * padding + context_text_width(portable.translation, True) - 102), 2
            )
            self.assertEqual(
                encode_context_field(portable, glyphs, mixed_spacing=True),
                b" " * (padding // 6)
                + CONTEXT_GAP_CODE.to_bytes(2, "big") * ((padding % 6) // 2)
                + encode_text(portable.translation, glyphs, context=True, mixed_spacing=True),
            )
            self.assertEqual(
                encode_context_field(original, glyphs),
                encode_text(original.translation, glyphs, context=True),
            )
            with self.assertRaisesRegex(ValueError, "portable spacing"):
                encode_context_field(portable, glyphs)
            self.assertFalse(portable_context_label(replace(original, x=2)).centered)
            self.assertFalse(portable_context_label(replace(original, end=14)).centered)
        self.assertGreaterEqual(count, 30)
        for body in (
            b" Syntax ERROR    ",
            b" Ma ERROR        ",
            b"     No Card    ",
            b" Storage Memory  ",
            b" Initialize All  ",
            b"  DataTrans:[F1] ",
            b" Complex Number  ",
            b"   In Matrix or  ",
        ):
            self.assertFalse(native_centered_dialog(b"\xf9\xc9\xf9\xc9" + body + b"\0", 0, 0))
        self.assertFalse(native_centered_dialog(b"\xf9\xc9\xf9\xc9   Press:[EXIT]  \0", 0, 21))

    def test_pixel_label_table(self) -> None:
        rules = load_pixel_labels()
        glyphs = load_glyphs()
        base = 0x8022B000
        table, pool = compile_pixel_labels(rules, glyphs, base)
        self.assertEqual(len(rules), 10)
        self.assertEqual(len(table), (len(rules) + 1) * PIXEL_RECORD.size)
        self.assertEqual(table[-PIXEL_RECORD.size :], bytes(PIXEL_RECORD.size))
        for index, rule in enumerate(rules):
            caller, x, y, draw_x, source, translation = PIXEL_RECORD.unpack_from(
                table, index * PIXEL_RECORD.size
            )
            self.assertEqual((caller, x, y), (rule.caller, rule.x, rule.y))
            self.assertEqual(draw_x, rule.draw_x)
            self.assertEqual(rule.align, "right")
            self.assertEqual(draw_x + text_width(rule.translation), x + 6 * (len(rule.source) - 1))
            self.assertEqual(pool[source - base : source - base + len(rule.source)], rule.source)
            encoded = encode_text(rule.translation, glyphs, context=True)
            self.assertEqual(pool[translation - base : translation - base + len(encoded)], encoded)
        self.assertEqual(len(pool), 58)

    def test_pixel_catalog_rejects_duplicate_or_oversized_labels(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "labels.tsv"
            header = "caller\tx\ty\tsource_hex\ttranslation\talign\n"
            entry = "800EF1F0\t0\t0\t45713a00\t式:\tright\n"
            path.write_text(header + entry + entry, encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "duplicate pixel label"):
                load_pixel_labels(path)
            path.write_text(header + entry.replace("right", "unknown"), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "pixel label"):
                load_pixel_labels(path)
            path.write_text(header + entry.replace("right", "left"), encoding="utf-8")
            self.assertEqual(load_pixel_labels(path)[0].draw_x, 0)
            path.write_text(header + entry.replace("式:", "方程求解"), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "pixel label"):
                load_pixel_labels(path)

    def test_catalog_category_fields(self) -> None:
        rules = load_context()
        for caller in (0x80092A54, 0x80092A60):
            categories = [rule for rule in rules if rule.caller == caller]
            self.assertEqual(len(categories), 13)
            for digit, rule in enumerate(categories, 1):
                self.assertTrue(rule.pattern.startswith(f"{digit:2}:".encode()))
                self.assertEqual((rule.x, rule.bound, rule.start, rule.end), (0, 21, 3, 21))

    def test_solver_labels_follow_tall_formula(self) -> None:
        rules = load_pixel_labels()
        for rule in rules:
            if rule.y in (4, 20, 28):
                self.assertIn(replace(rule, y=rule.y - 4), rules)
        self.assertEqual(sum(rule.y in (4, 20, 28) for rule in rules), 4)

    def test_spreadsheet_fields_preserve_references(self) -> None:
        rules = load_context()
        for caller in (0x801B86E6, 0x801B86F2):
            for pattern, label in (
                (b" Expr   :\x02", "算式"),
                (b" Var    :\x02", "变量"),
                (b" Start  :\x02", "起始"),
                (b" End    :\x02", "终止"),
                (b" Incre  :\x02", "步长"),
                (b"1st Cell:\x02", "起始单元格"),
            ):
                rule = next(r for r in rules if r.caller == caller and r.pattern == pattern)
                self.assertEqual(rule.translation, label)
                self.assertEqual((rule.x, rule.bound, rule.end), (0, 21, 8))
                self.assertFalse(rule.secondary_translation)
        for caller in (0x80187FA4, 0x80187FBC):
            matching = [
                rule
                for rule in rules
                if rule.caller == caller and rule.pattern.startswith(b"Graph Type:")
            ]
            self.assertEqual(len(matching), 10)
            self.assertEqual(matching[-1].pattern, b"Graph Type:\x02")
            for rule in matching[:-1]:
                self.assertEqual((rule.start, rule.end), (0, 10))
                self.assertEqual((rule.secondary_start, rule.secondary_end), (11, 21))
                self.assertTrue(rule.secondary_translation)

    def test_reset_confirmations_preserve_key_binding(self) -> None:
        rules = load_context()
        pairs = (
            (0x801929DE, 0x801929EE),
            (0x80192AF8, 0x80192B08),
            (0x80192C10, 0x80192C20),
            (0x80192D6E, 0x80192D7E),
            (0x80192EDA, 0x80192EEA),
            (0x80193030, 0x80193040),
            (0x80193196, 0x801931A6),
            (0x80193410, 0x80193420),
        )
        for yes, no in pairs:
            for caller, key, label in ((yes, b"[F1]", "是:[F1]"), (no, b"[F6]", "否:[F6]")):
                rule = next(r for r in rules if r.caller == caller and key in r.pattern)
                self.assertEqual(rule.translation.strip(), label)
                self.assertEqual((rule.x, rule.bound, rule.start, rule.end), (0, 0, 2, 19))

    def test_native_program_command_labels_are_protected(self) -> None:
        translated = {row.index for row in load_menus()}
        self.assertTrue(PROGRAM_COMMAND_MENU_IDS.isdisjoint(translated))
        self.assertIn(517, PROGRAM_COMMAND_MENU_IDS)
        self.assertIn(520, PROGRAM_COMMAND_MENU_IDS)
        self.assertIn(534, PROGRAM_COMMAND_MENU_IDS)
        self.assertTrue({507, 508, 509, 512, 513, 514, 515} <= translated)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "menus.tsv"
            path.write_text("id\tsource\ttranslation\n517\tIf\t若\n", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "BASIC command menu"):
                load_menus(path)

    def test_weekday_fields_preserve_date_and_punctuation(self) -> None:
        rules = load_context()
        weekdays = (b"MON", b"TUE", b"WED", b"THU", b"FRI", b"SAT", b"SUN")
        for caller, prefixes in (
            (0x800B540E, (b"d1 =", b"d2 =")),
            (0x8019D378, (b"d1 =", b"d2 =")),
            (0x800B5F38, (b"d+D=", b"d-D=")),
        ):
            for prefix in prefixes:
                for weekday, han in zip(weekdays, "一二三四五六日", strict=True):
                    pattern = prefix + b"\x01\x01M\x01\x01D\x01\x01\x01\x01Y(" + weekday + b")\0"
                    rule = next(r for r in rules if r.caller == caller and r.pattern == pattern)
                    self.assertEqual((rule.x, rule.bound, rule.start, rule.end), (0, 21, 16, 19))
                    self.assertEqual(rule.translation, "周" + han)
                    self.assertEqual(text_width(rule.translation), 16)
                    self.assertFalse(rule.secondary_translation)
                    self.assertTrue(rule.date_layout)
                    self.assertFalse(replace(rule, caller=0x80010000).date_layout)
                    relocated = replace(rule, caller=0x80010000, date_origin=caller)
                    self.assertTrue(relocated.date_layout)
                    self.assertFalse(replace(relocated, date_origin=0x80010000).date_layout)

    def test_date_dialog_subtitles_share_right_alignment(self) -> None:
        rules = load_context()
        for caller, label in ((0x800B55FA, "月份"), (0x800B5680, "日期"), (0x800B56F4, "年份")):
            rule = next(r for r in rules if r.caller == caller)
            self.assertEqual((rule.start, rule.end), (11, 19))
            self.assertEqual(rule.translation, "     " + label)

    def test_overlay_identity(self) -> None:
        recipe = load_object(TARGET)
        self.assertIs(recipe["simulation_only"], True)
        self.assertIs(recipe["mini_experiment"], False)
        self.assertEqual(recipe["dynamic_rule_count"], 1696)
        self.assertEqual(recipe["menu_count"], 638)
        self.assertEqual(recipe["dynamic_record_version"], 8)
        self.assertEqual(recipe["context_record_count"], 1071)
        self.assertEqual(recipe["context_directory_count"], 373)
        self.assertEqual(recipe["glyph_record_version"], 3)
        self.assertEqual(recipe["glyph_extension_count"], 56)
        self.assertEqual(recipe["pixel_label_count"], 10)
        self.assertEqual(recipe["grid_mini_label_count"], 19)
        self.assertEqual(recipe["raw_menu_count"], 34)
        self.assertEqual(recipe["help_document_count"], 14)
        self.assertEqual(recipe["help_line_count"], 359)
        self.assertEqual(recipe["mini_label_count"], 118)
        self.assertEqual(recipe["mini_glyph_count"], 101)
        self.assertEqual(recipe["help_only_glyph_count"], 101)
        self.assertNotIn("xor_hex", TARGET.read_text(encoding="utf-8"))

    def test_source_label_changes_bitmap(self) -> None:
        glyphs = load_glyphs()
        stock = bytes(24)
        a = menu_icon(stock, "计算", glyphs)
        b = menu_icon(stock, "统计", glyphs)
        self.assertNotEqual(a, b)
        self.assertEqual(a[:3], stock[:3])
        with self.assertRaises(ValueError):
            menu_icon(stock, "计算器", glyphs)

    def test_scoped_codes_rejected_outside_context(self) -> None:
        glyphs = load_glyphs()
        char = next(c for c, glyph in glyphs.items() if glyph.scope == "context")
        with self.assertRaises(ValueError):
            encode_text(char, glyphs)
        self.assertEqual(len(encode_text(char, glyphs, context=True)), 3)
        with self.assertRaises(ValueError):
            encode_text("\U0001f600", glyphs)

    def test_rom_rejects_wrong_length(self) -> None:
        with self.assertRaises(ValueError):
            require_rom(b"bad")

    def test_rom_rejects_wrong_fingerprint(self) -> None:
        with self.assertRaises(ValueError):
            require_rom(bytes(ROM_SIZE))

    def test_owned_rom_reproduction(self) -> None:
        path = os.environ.get("CASIOWIN_TEST_ROM")
        if not path:
            self.skipTest("CASIOWIN_TEST_ROM not supplied")
        rom_path = Path(path)
        original = rom_path.read_bytes()
        result = build_localization(original)
        self.assertEqual(sha256(result.language), LANG_SHA256)
        self.assertEqual(sha256(result.menu), MENU_SHA256)
        self.assertEqual(
            sha256((json.dumps(result.manifest, indent=2) + "\n").encode()),
            MANIFEST_SHA256,
        )
        glyphs = load_glyphs()
        # The shared catalog may include SH3-only auxiliary glyphs. The
        # audited SH4A manifest counts only glyphs emitted into its Mini bank.
        self.assertEqual(result.manifest["help_only_glyph_count"], 101)
        self.assertEqual(
            result.manifest["help_only_glyph_count"], result.manifest["mini_glyph_count"]
        )
        self.assertGreater(sum(g.scope == "help" for g in glyphs.values()), 101)
        stock, _ = read_native(original, OFFSETS["menu"], "menu", COUNTS["menu"])
        localized = unpack_resource(result.menu, "menu")
        for index in PROGRAM_COMMAND_MENU_IDS:
            self.assertEqual(localized[index], stock[index])
        for item in load_menus():
            with self.subTest(menu=item.index):
                native = stock[item.index]
                assert native is not None
                self.assert_menu_padding(native, menu_icon(native, item.translation, glyphs))
        for item in load_raw_menus():
            with self.subTest(raw_menu=item.index):
                native = original[item.index : item.index + 24]
                self.assert_menu_padding(native, menu_icon(native, item.translation, glyphs))
        self.assertEqual(rom_path.read_bytes(), original)

    def test_edited_locale_is_preview_only(self) -> None:
        path = os.environ.get("CASIOWIN_TEST_ROM")
        if not path:
            self.skipTest("CASIOWIN_TEST_ROM not supplied")
        rom = Path(path).read_bytes()
        with tempfile.TemporaryDirectory() as tmp:
            locale = Path(tmp) / "locale"
            shutil.copytree(LOCALE, locale)
            file = locale / "menus.tsv"
            lines = file.read_text(encoding="utf-8").splitlines()
            fields = lines[1].split("\t")
            fields[2] = "统计" if fields[2] != "统计" else "计算"
            lines[1] = "\t".join(fields)
            file.write_text("\n".join(lines) + "\n", encoding="utf-8")
            result = build_localization(rom, locale, preview=True)
            self.assertIs(result.manifest["preview_only"], True)
            self.assertNotEqual(sha256(result.menu), MENU_SHA256)
            with self.assertRaises(ValueError):
                build_localization(rom, locale)
