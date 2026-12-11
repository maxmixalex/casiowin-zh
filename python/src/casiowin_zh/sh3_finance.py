# SPDX-License-Identifier: GPL-3.0-only
"""SH3 financial menu and form titles, reusing the SH4A translation catalog.

Only reviewed native message buffers and original Grid destinations are
admitted. Numerical financial data and BASIC tokens are not changed.
"""

from dataclasses import replace
from pathlib import Path

from casiowin_zh.build import OS_END, OS_START
from casiowin_zh.catalog import LOCALE, ContextRule, load_context
from casiowin_zh.portable_renderer import NativeABI, locate, read_literal
from casiowin_zh.porting import discover_tables, english_table
from casiowin_zh.renderer import BASE
from casiowin_zh.sh3_context import STAT_STACK_BASE, ContextGuard, discover_error_rows
from casiowin_zh.sh3_link import exact_message, validate_rows

MENU_ONE_SETUP = bytes.fromhex(
    "2fe62fd62fc62fb62fa62f962f864f2290353f0c1f449833913238fcd21c31fcd31c430be018"
)

MENU_ONE = bytes.fromhex(
    "db30e501e346e0580f34e220e059e33a0f24e05a0f34e05b0fe44b0b645395499449d329430b35fcd2286403420b"
    "e515d32769f379546de365f37558430b649362937201a01b1f2165d375021f524b0be40162d353f172312320d31e"
    "430b649355f24b0be40165f3d31760d375244008430b048ed2156403420be5157d013dc38be2"
)

MENU_TWO = bytes.fromhex(
    "6cf3dd4ee5017c20e3462c30e03a80c2ee0060e380c34d0b6453da4969f3db49795494714a0b659364034b0be515"
    "e5024d0be40194694a0b659364034b0be515e5024d0be401d84063c37301e2311f312320480b64c3e5034d0be401"
    "94564a0b659364034b0be515e5034d0be40153f1e2322320480b64c3e5044d0be40194464a0b659364034b0be515"
    "e5044d0be401e23353f12320480b64c3e5054d0be40194364a0b659364034b0be515e5054d0be40153f1e2342320"
    "480b64c3e5064d0be401d4224b0be515e5074d0be40194204a0b659364034b0be515e5074d0be401e23653f12320"
    "480b64c3d819"
)

ROW_HELPER = bytes.fromhex(
    "6043d3234f227ff081f4605381f22f6285f4600d65031f03430be40185f253f3600d33008b0564f2e515d31a7f10"
    "432b4f2664f2e515d3187f10432b4f26"
)

SIMPLE_SETUP = bytes.fromhex(
    "2fe62fd62fc62fb62fa62f962f864f22903a3f0cd327604381f864f3430b74149433d225420b34fc9c30e920db23"
    "ed009e2de00181f63cfc6ac368c3"
)

SIMPLE_TITLE = bytes.fromhex("9495d34d430b65e3")

SIMPLE_ROW = bytes.fromhex(
    "65c3d231420b64e366e385f8650385f6b0146403e30785f6700181f6600d30378901af1b0009"
)

COMPOUND_SETUP = bytes.fromhex(
    "2fe62fd62fc62fb62fa62f962f864f22902c3f0c1f4464f3d31e430b7420ec009d25db1d9e243dfc50f460028814"
    "8f533efc941ed219420b65e3ea3a"
)

COMPOUND_ROW = bytes.fromhex("55f466e3d33385576503430be401")

CASH_SETUP = bytes.fromhex(
    "2fe62fd62fc62fb62fa62f962f864f2290413f0cd32a604381fa64f3430b742c943ad228420b34fc9d37e83deb01"
    "3dfc"
)

CASH_BUFFER = bytes.fromhex(
    "da10ec009e16e9203efc60bd880189058802892788038948a07300099408d310430b65e3a072"
)

CASH_ROW = bytes.fromhex(
    "952535fcd215420b64e3a005000965d362f222c04a0b64e385fa66e3d3116503430b64b37b0162bde30732378901"
    "af720009"
)

AMORT = bytes.fromhex(
    "2fe62fd62fc62fb62fa64f227f9894456df3d3277d34430b65d3da26eb3ad226ec006ef3420be427600e20088b0d"
    "2eb0e04280e165e3e06780e2e06e80e360c380e44a0b64d3a0180009d21b420be427600e88018b062eb0e04580e1"
    "e06e80e2a005e064e43f2eb0604380e180e280e365e360c380e44a0b64d3d310e501430b6453d20fe515420b64d3"
)

CONVERSION_SETUP = bytes.fromhex(
    "2fe62fd62fc62fb62fa62f962f864f22905a3f0cd336604381fa9456430b34fcd53466f3d434d235420b7618954e"
    "66f3d333761c430be4009449d232420b34fc9d46e83dda30eb209e43e9013dfc63d32f326233720161331f22ec00"
    "710273031f1162d31f343efc72041f23"
)

CONVERSION_TITLE = bytes.fromhex("9429d322430b65e3a06f")

CONVERSION_ROW = bytes.fromhex(
    "956f946c35fcd339430b34fc6503d238420b64e3a005000965d362f222c04a0b64e385fa66e3d3336503430b6493"
    "7901629de30732378901af750009"
)

COST_SETUP = bytes.fromhex(
    "2fe62fd62fc62fb62fa62f962f864f229034d3253f0c604364f381fa430b7418942dd222420b34fce8019d29eb3d"
    "9e28ec00d91f3dfcda1f3efc63d362332f326133720171021f2373031f1262d31f3472041f2164f22f42"
)

COST_TITLE = bytes.fromhex("9409d312430b65e3a078")

COST_ROW = bytes.fromhex(
    "952b35fc9424d217420b34fc6503490b64e3a005000965d362f222c04a0b64e385fa66e3d3106503430b64837801"
    "628de30732378901af6a0009"
)

DAYS_SETUP = bytes.fromhex(
    "2fe62fd62fc62fb62fa62f962f864f22903cd3253f0c604364f381f8430b74149435d222420b34fce0019e31e920"
    "81f63efc6ae368e3"
)

DAYS_BUFFER = bytes.fromhex("ed00db119c113cfc85f6600d8801")

DAYS_TITLE = bytes.fromhex("948bd34b430b65c3e23a65e32a2028d04b0b64c3")

DAYS_ROW = bytes.fromhex(
    "65e3d23d420b64c366c385f8650385f6d33b430b640385f6e307700181f6600d30378901af260009"
)

DAYS_LATE_SETUP = bytes.fromhex(
    "2fe62fd62fc62fb62fa62f962f864f229066d33a3f0c604364f381f8430b7414945fd237420b34fce0019e5be920"
    "81f63efc6ae368e3"
)

DAYS_LATE_ROW = bytes.fromhex(
    "953235fc942dd21b420b34fc65034b0b64c3a005000965e3d2142ad0420b64c385f866c3d314650385f6430b6403"
    "e30785f6700181f6600d30378901af370009"
)

DEPR_SETUP = bytes.fromhex(
    "2fe62fd62fc62fb62fa62f962f864f2290743f0cd33d604381fc64f3430b741c946dd23b420b34fc9a6ae00181fa"
    "3afc"
)

DEPR_TITLE = bytes.fromhex("9426d317430b65e3a0d0")

DEPR_ROW = bytes.fromhex(
    "94546593d22d420b34fc6503d32c430b64e366e385fc650385fad32a430b640385fae307700181fa600d30378901"
    "af040009"
)

BOND = bytes.fromhex("4f227fcc9415d313430b65f3d212e501420b6453d311e515430b64f37f344f26000b0009")

DEPR_BUFFER = bytes.fromhex("eb009e4aec3dd828ed2099453efc1f7139fc1f631f522f421f711f631f522f42")

DAYS_LATE_BUFFER = bytes.fromhex("ed00db269c3b3cfc85f6600d88018909")

DAYS_LATE_TITLE = bytes.fromhex("942cd31e430b65c3e23a2a2065e328d04b0b64c3")


# Native result headers and formatted numeric/date row tails.
SIMPLE_RESULT_TITLE = bytes.fromhex(
    "2fe62fd62fc62fb62fa62f964f227f9894746df3d33b7d34430b65d3d93a6ef36ce3e23a2c20eb006ac37a012ab0"
    "65c3490b64d3d335430be428600e20088b0ce333e2362c30e0352a2065e380e260b380e3490b64d3a0160009d22c"
    "420be428600e88018b05e2332c20e3362a30a004e030e43f2c4060432a4065e380e260b380e3490b64d3e501d321"
    "430b6453e515d220420b64d3"
)

SIMPLE_RESULT_ROW = bytes.fromhex(
    "2450e04680c1e05680c2ed009b7565c3d33de03d80c33bfc60d380c4430b64b3956c35fc946bd239420b34fcd338"
    "6503430b64b3d237e502420be401d336e515430b64b3"
)

COST_RESULT_TITLE = bytes.fromhex("4f227fcc940fd30d430b65f3d20ce501420b6453d30be515430b64f3")

COST_RESULT_ROW = bytes.fromhex(
    "e03d9b4665c3d329ed0080c33bfc60d380c4430b64b3953d35fc9439d225420b34fcd3246503430b64b3d223e502"
    "420be401d322e515430b64b3"
)

DAYS_RESULT_TITLE = bytes.fromhex(
    "2fe62fd62fc62fb62fa62f964f227f98944d6df3d3267d34430b65d3d9256ef36ce3e23a2c20eb006ac37a012ab0"
    "65c3490b64d3d320430be428600e20088b0ce333e2362c30e0352a2065e380e260b380e3490b64d3a0190009d217"
    "420be428600e88018f0965e3e233e3362c20e0302a3080e260b3a00780e3e43f2c4060432a4080e260b380e4490b"
    "64d3d30be501430b6453d20ae515420b64d3"
)

DAYS_RESULT_ROW = bytes.fromhex(
    "9c54e02b3cfced002c2080c1e04480c2e03d80c360d380c450e188038b01e02d80c165c3d3289b423bfc430b64b3"
    "67c32cd085f6660385f4650385f2bc646403d22265c3420b64b3d321e502430be401d220e515420b64b3"
)

DAYS_LATE_RESULT_ROW = bytes.fromhex(
    "9c54e02b3cfced002c2080c1e04480c2e03d80c360d380c450e188038b01e02d80c165c3d3289b423bfc430b64b3"
    "67c32cd085f6660385f4650385f2bc746403d22265c3420b64b3d321e502430be401d220e515420b64b3"
)

BOND_FORM = bytes.fromhex(
    "2fe62fd62fc62fb62fa62f962f864f2290833f0cd346604381fa64f3430b7418b6440009947ad343430b34fc9d77"
    "e00281f83dfc68d363d3730162831f336183720271032f2263831f1173041f3257f31f7366f22f6255f11f5154f2"
    "1f421f732f621f511f421f732f621f511f42eb3d9e56ec00d9303efc"
)

BOND_FORM_ROW = bytes.fromhex("35fc9420d215420b34fc65034a0b64e366e385fa650385f8d311430b6403")


# Result titles and date-entry frames traced through native FINANCE key routes.
COMPOUND_RESULT_HEADER = bytes.fromhex("9a413afc9440d325430b65a3d224e501420b6453d323e515430b64a3")

CONVERSION_RESULT_HEADER = bytes.fromhex("9b643bfc9463d239420b65b3d338e501430b6453d237e515420b64b3")

CASH_RESULT_HEADER = bytes.fromhex("9b303bfc942fd328430b65b3d227e501420b6453d326e515430b64b3")

DEPR_RESULT_HEADER = bytes.fromhex("4f22940f7fccd309430b65f3e501d208420b6453e515d307430b64f3")

DATE_MONTH = bytes.fromhex(
    "2f864f22d3437f881f412f5254f165f37508430b6442d240420be405d33f430be404e502d23e420be40165f3946f"
    "d33d430b7514d23c420b6403e503d338430be40165f39464d237420b7514d336430b6403"
)

DATE_DAY = bytes.fromhex(
    "2fe62fd64f227fccd31c2f42430be405d21b420be404e502dd1a4d0be40165f39427de1ad318430b75044e0b6403"
    "e5034d0be401941f65f3d213420b75044e0b6403"
)

DATE_YEAR = bytes.fromhex(
    "2fe62fd64f227fccd3392f42430be405d238420be404e502dd374d0be40165f39462de36d336430b75044e0b6403"
    "e5034d0be401945965f3d231420b75044e0b6403"
)

DATE_MONTH_LATE = bytes.fromhex(
    "2f864f227f88d3271f412f5265f354f17508430b6442d224420be405d324430be404d223e502420be401943865f3"
    "d321430b7514d221420b6403d31de503430be401942d65f3d21b420b7514d31b430b6403"
)

DATE_DAY_LATE = bytes.fromhex(
    "2fe62fd64f227fccd3472f42430be405d246420be404e502dd454d0be40165f3947cde44d344430b75044e0b6403"
    "e5034d0be401947365f3d23f420b75044e0b6403"
)

DATE_YEAR_LATE = bytes.fromhex(
    "2fe62fd64f22d32b7fcc2f42430be405d22a420be404dd29e5024d0be401de2865f39442d328430b75044e0b6403"
    "e5034d0be40165f3943ad223420b75044e0b6403"
)


def word_literal(rom: bytes, pos: int) -> int:
    if rom[pos] >> 4 != 9:
        raise ValueError("Expected SH3 finance word literal")
    offset = pos + 4 + 2 * rom[pos + 1]
    if not OS_START <= offset <= OS_END - 2:
        raise ValueError("SH3 finance literal outside OS")
    return int.from_bytes(rom[offset : offset + 2], "big")


def check_lit(rom: bytes, pos: int, expected: int) -> None:
    if read_literal(rom, pos) != expected:
        raise ValueError("Unverified SH3 finance native target")


def check_word(rom: bytes, pos: int, expected: int) -> None:
    if word_literal(rom, pos) != expected:
        raise ValueError("Unverified SH3 finance buffer or message ID")


def match_at(rom: bytes, pos: int, pattern: bytes) -> None:
    if rom[pos : pos + len(pattern)] != pattern:
        raise ValueError("Unverified SH3 finance frame")


def bind_finance_context(
    rom: bytes, abi: NativeABI, locale: Path = LOCALE
) -> tuple[list[ContextRule], list[ContextGuard]]:
    if abi.architecture != "sh3":
        raise ValueError("Expected SH3 finance ABI")
    catalog = load_context(locale / "context.tsv")
    messages = list(english_table(discover_tables(rom), "message").entries)
    getter = discover_error_rows(rom, abi)[0].getter
    grid = BASE + abi.grid + 0x12E
    locate_grid = BASE + abi.grid - 0x34
    helper = locate(rom, ROW_HELPER)
    check_lit(rom, helper + 2, locate_grid)
    check_lit(rom, helper + 0x2A, BASE + abi.grid + 0x13E)
    check_lit(rom, helper + 0x36, grid)
    rows: list[ContextRule] = []
    guards: dict[int, ContextGuard] = {}

    def use(
        source: int, pattern: bytes, caller: int, buffer: int, actual: bytes | None = None
    ) -> None:
        choices = [row for row in catalog if row.caller == source and row.pattern == pattern]
        if len(choices) != 1:
            raise ValueError("Missing unique reviewed SH4A finance translation")
        row = choices[0]
        rows.append(replace(row, caller=BASE + caller, pattern=actual or pattern))
        guards[caller] = ContextGuard(BASE + caller, buffer or STAT_STACK_BASE)

    first = locate(rom, MENU_ONE_SETUP)
    base = first + 0xE8
    match_at(rom, base, MENU_ONE)
    check_word(rom, first + 0x16, 0xBC)
    table = read_literal(rom, first + 0x1C) - BASE
    if not OS_START <= table <= OS_END - 24 or rom[table : table + 24] != b"".join(
        mid.to_bytes(4, "big") for mid in range(286, 292)
    ):
        raise ValueError("Unverified SH3 finance menu message list")
    check_word(rom, base + 0x20, 284)
    check_word(rom, base + 0x1E, 0x8C)
    for offset, target in (
        (0, locate_grid),
        (0x22, getter),
        (0x28, grid),
        (0x68, getter),
        (0x74, grid),
    ):
        check_lit(rom, base + offset, target)
    use(0x80108FB0, exact_message(messages, 284, b"Financial(1/2)       \0"), base + 0x30, 0x8C)
    for mid, original in enumerate(
        (
            b"Simple Interest",
            b"Compound Interest",
            b"Cash Flow",
            b"Amortization",
            b"Conversion",
            b"Next Page",
        ),
        286,
    ):
        use(
            0x80109010,
            exact_message(messages, mid, b"\xf9\xc9" * 3 + original.ljust(18) + b"\0"),
            base + 0x7C,
            0x24,
        )
    base = locate(rom, MENU_TWO)
    for offset, target in ((2, locate_grid), (0x1A, getter), (0x1E, grid)):
        check_lit(rom, base + offset, target)
    for load, call, mid, source, text in (
        (0x22, 0x2E, 285, 0x80109238, b"Financial(2/2)       \0"),
        (0x34, 0x40, 292, 0x8010924E, b"\xf9\xc9" * 3 + b"Cost/Sel/Margin   \0"),
        (0x5C, 0x68, 293, 0x80109278, b"\xf9\xc9" * 3 + b"Days Calculation  \0"),
        (0x7E, 0x8A, 789, 0x801092A0, b"\xf9\xc9" * 3 + b"Depreciation \0"),
        (0xA0, 0xAC, 790, 0x801092C8, b"\xf9\xc9" * 3 + b"Bond Calculation\0"),
        (0xCE, 0xDA, 291, 0x801092FA, b"\xf9\xc9" * 3 + b"Next Page         \0"),
    ):
        check_word(rom, base + load, mid)
        use(source, exact_message(messages, mid, text), base + call, 0x54)

    # Input form titles use the exact native message IDs plus original
    # suffixes. The day count and payment timing are separate fields.
    def form(source: int, mid: int, text: bytes, caller: int, buffer: int) -> None:
        exact_message(messages, mid, text + b"\0")
        use(source, text + b"\0", caller, buffer)

    def suffix_form(
        source: int, mid: int, text: bytes, caller: int, buffer: int, options: tuple[bytes, ...]
    ) -> None:
        exact_message(messages, mid, text + b"\0")
        for option in options:
            pattern = text + b":" + option + b"\0"
            # Use the exact reviewed full End rule when available; otherwise
            # reuse the prefix translation and preserve the original suffix.
            known = [row for row in catalog if row.caller == source and row.pattern == pattern]
            use(source, pattern if known else text + b":\x02", caller, buffer, pattern)
            if option == b"Bgn":
                end = next(
                    row
                    for row in catalog
                    if row.caller == source and row.pattern == text + b":End\0"
                )
                rows[-1] = replace(
                    rows[-1],
                    secondary_start=end.secondary_start,
                    secondary_end=end.secondary_end,
                    secondary_translation=next(
                        r.translation
                        for r in catalog
                        if r.caller == 0x8016AB2A and r.pattern == b"BGN\0"
                    ),
                )

    base = locate(rom, SIMPLE_SETUP)
    check_word(rom, base + 0x30, 0x19C)
    match_at(rom, base + 0xC0, SIMPLE_TITLE)
    check_word(rom, base + 0xC0, 294)
    check_lit(rom, base + 0xC2, getter)
    match_at(rom, base + 0x20E, SIMPLE_ROW)
    # BSR's signed displacement must reach the verified shared row wrapper.
    call = base + 0x21E
    insn = int.from_bytes(rom[call : call + 2], "big")
    delta = (insn & 0xFFF) - (0x1000 if insn & 0x800 else 0)
    if insn >> 12 != 0xB or call + 4 + 2 * delta != helper:
        raise ValueError("Unverified SH3 finance row branch")
    suffix_form(0x80176180, 294, b"Simple Interest  ", call + 4, 0x19C, (b"365", b"360"))

    base = locate(rom, COMPOUND_SETUP)
    check_word(rom, base + 0x24, 0x174)
    check_word(rom, base + 0x32, 295)
    check_lit(rom, base + 0x34, getter)
    match_at(rom, base + 0xE0, COMPOUND_ROW)
    check_lit(rom, base + 0xE4, BASE + helper)
    suffix_form(0x80094F1A, 295, b"Compound Interest", base + 0xEE, 0x174, (b"End", b"Bgn", b"???"))

    base = locate(rom, CASH_SETUP)
    match_at(rom, base + 0x68, CASH_BUFFER)
    check_word(rom, base + 0x6C, 0x180)
    check_word(rom, base + 0x84, 296)
    check_lit(rom, base + 0x86, getter)
    match_at(rom, base + 0x15C, CASH_ROW)
    check_lit(rom, base + 0x178, BASE + helper)
    form(0x80091526, 296, b"Cash Flow            ", base + 0x180, 0x180)
    use(0x80091526, b"Csh=\x02", base + 0x180, 0x180)

    base = locate(rom, AMORT)
    check_word(rom, base + 0x0E, 297)
    check_lit(rom, base + 0x12, getter)
    check_lit(rom, base + 0x7A, locate_grid)
    check_lit(rom, base + 0x82, grid)
    suffix_form(0x8006EE72, 297, b"Amortization     ", base + 0x8A, 0x34, (b"End", b"Bgn", b"???"))

    for (
        setup,
        title,
        row,
        title_off,
        row_off,
        buf_off,
        buf,
        mid,
        source,
        text,
        target_off,
        caller_off,
    ) in (
        (
            CONVERSION_SETUP,
            CONVERSION_TITLE,
            CONVERSION_ROW,
            0x7E,
            0x146,
            0x48,
            0x17C,
            298,
            0x8009921C,
            b"Conversion           ",
            0x26,
            0x2E,
        ),
        (
            COST_SETUP,
            COST_TITLE,
            COST_ROW,
            0x6E,
            0x14A,
            0x2E,
            0x16C,
            299,
            0x800B45A4,
            b"Cost/Sel/Margin      ",
            0x24,
            0x2C,
        ),
        (
            DEPR_SETUP,
            DEPR_TITLE,
            DEPR_ROW,
            0xB6,
            0x250,
            0,
            0x170,
            791,
            0x801A53F2,
            b"Depreciation ",
            0x1A,
            0x20,
        ),
    ):
        base = locate(rom, setup)
        if buf_off:
            check_word(rom, base + buf_off, buf)
        else:
            check_word(rom, base + 0x28, 0x13C)
            match_at(rom, base + 0x6A, DEPR_BUFFER)
            check_word(rom, base + 0x6C, buf)
        match_at(rom, base + title_off, title)
        check_word(rom, base + title_off, mid)
        check_lit(rom, base + title_off + 2, getter)
        match_at(rom, base + row_off, row)
        check_lit(rom, base + row_off + target_off, BASE + helper)
        form(source, mid, text, base + row_off + caller_off, buf)

    # GII 02.04/02.08 use a distinct native calendar formatter. Both
    # paths share the same title vocabulary and verified row tail wrapper.
    if rom.count(DAYS_SETUP) == 1:
        base = locate(rom, DAYS_SETUP)
        buffer_at, title_at, row_at = base + 0x68, base + 0xB6, base + 0x1FC
        match_at(rom, buffer_at, DAYS_BUFFER)
        check_word(rom, buffer_at + 4, 0x168)
        match_at(rom, title_at, DAYS_TITLE)
        match_at(rom, row_at, DAYS_ROW)
        check_lit(rom, row_at + 0x10, BASE + helper)
        caller = row_at + 0x16
    else:
        base = locate(rom, DAYS_LATE_SETUP)
        buffer_at, title_at, row_at = base + 0x68, base + 0x8C, base + 0x1C2
        match_at(rom, buffer_at, DAYS_LATE_BUFFER)
        check_word(rom, buffer_at + 4, 0x168)
        match_at(rom, title_at, DAYS_LATE_TITLE)
        match_at(rom, row_at, DAYS_LATE_ROW)
        check_lit(rom, row_at + 0x24, BASE + helper)
        caller = row_at + 0x2E
    check_word(rom, title_at, 300)
    check_lit(rom, title_at + 2, getter)
    suffix_form(0x800B540E, 300, b"Days Calculation ", caller, 0x168, (b"365", b"360"))

    base = locate(rom, BOND)
    check_word(rom, base + 4, 792)
    check_lit(rom, base + 6, getter)
    check_lit(rom, base + 0xC, locate_grid)
    check_lit(rom, base + 0x14, grid)
    form(0x8019DF38, 792, b"Bond Calculation", base + 0x1C, 0)
    # Reuse the reviewed SH4A cost-field translations on input and result pages.
    cost = locate(rom, COST_SETUP) + 0x14A + 0x2C
    for pattern in (b"Cst=\x02", b"Sel=\x02", b"Mrg=\x02"):
        use(0x800B45A4, pattern, cost, 0x16C)

    for anchor, mid, original, shared, locate_off, grid_off in (
        (SIMPLE_RESULT_TITLE, 294, b"Simple Interest  ", 0x80176180, 0x88, 0x90),
        (DAYS_RESULT_TITLE, 300, b"Days Calculation ", 0x800B540E, 0x8C, 0x94),
    ):
        base = locate(rom, anchor)
        check_word(rom, base + 0x10, mid)
        check_lit(rom, base + 0x14, getter)
        check_lit(rom, base + locate_off, locate_grid)
        check_lit(rom, base + grid_off, grid)
        suffix_form(shared, mid, original, base + len(anchor), 0x34, (b"365", b"360"))

    base = locate(rom, COST_RESULT_TITLE)
    check_word(rom, base + 4, 299)
    check_lit(rom, base + 6, getter)
    check_lit(rom, base + 0xC, locate_grid)
    check_lit(rom, base + 0x14, grid)
    form(0x800B48C6, 299, b"Cost/Sel/Margin      ", base + len(COST_RESULT_TITLE), 0)

    for anchor, buffer_off, buffer, locate_off, grid_off, shared, patterns in (
        (SIMPLE_RESULT_ROW, 0xC, 0x170, 0x34, 0x3C, 0x801763B0, (b"SI =\x02", b"SFV=\x02")),
        (
            COST_RESULT_ROW,
            2,
            0x16C,
            0x2A,
            0x32,
            0x800B481C,
            (b"Cst=\x02", b"Sel=\x02", b"Mrg=\x02"),
        ),
    ):
        base = locate(rom, anchor)
        check_word(rom, base + buffer_off, buffer)
        check_lit(rom, base + locate_off, locate_grid)
        check_lit(rom, base + grid_off, grid)
        for pattern in patterns:
            use(shared, pattern, base + len(anchor), buffer)

    # The same verified calendar row formatter is used by the DAYS input
    # and result pages and the BOND input form. Transfer the complete date
    # rule provenance (including date reordering) rather than duplicating
    # the seven weekday translations or modifying the formatted source.
    def dates(source: int, caller: int, buffer: int) -> None:
        known = [row for row in catalog if row.caller == source and row.date_layout]
        if len(known) != 14:
            raise ValueError("Missing reviewed SH4A date rules")
        for row in known:
            translated = replace(row, caller=BASE + caller, date_origin=row.caller)
            if not translated.date_layout:
                raise ValueError("Unverified SH3 date layout")
            rows.append(translated)
        guards[caller] = ContextGuard(BASE + caller, buffer)

    if rom.count(DAYS_SETUP) == 1:
        base = locate(rom, DAYS_SETUP) + 0x1FC + 0x16
        result_anchor = DAYS_RESULT_ROW
    else:
        base = locate(rom, DAYS_LATE_SETUP) + 0x1C2 + 0x2E
        result_anchor = DAYS_LATE_RESULT_ROW
    dates(0x800B540E, base, 0x168)
    base = locate(rom, result_anchor)
    check_word(rom, base + 0x26, 0x178)
    check_lit(rom, base + 0x48, locate_grid)
    check_lit(rom, base + 0x50, grid)
    dates(0x800B5F38, base + len(result_anchor), 0x178)
    base = locate(rom, BOND_FORM)
    check_word(rom, base + 0x70, 0x16C)
    match_at(rom, base + 0x22E, BOND_FORM_ROW)
    check_lit(rom, base + 0x22E + 0x18, BASE + helper)
    dates(0x8019D378, base + 0x22E + len(BOND_FORM_ROW), 0x16C)
    # Result views use the same terminology as the form, but have their
    # own native getter, stack buffer and Grid call. The numeric result
    # abbreviations are retained, just as in the existing SH4A catalog.
    for anchor, buffer, mid, shared, original in (
        (COMPOUND_RESULT_HEADER, 0x210, 295, 0x800956A6, b"Compound Interest"),
        (CASH_RESULT_HEADER, 0x210, 296, 0x80091526, b"Cash Flow            "),
        (CONVERSION_RESULT_HEADER, 0x170, 298, 0x8009921C, b"Conversion           "),
    ):
        base = locate(rom, anchor)
        check_word(rom, base, buffer)
        check_word(rom, base + 4, mid)
        check_lit(rom, base + 6, getter)
        check_lit(rom, base + 12, locate_grid)
        check_lit(rom, base + 20, grid)
        form(shared, mid, original, base + len(anchor), buffer)

    base = locate(rom, DEPR_RESULT_HEADER)
    check_word(rom, base + 2, 791)
    check_lit(rom, base + 6, getter)
    check_lit(rom, base + 14, locate_grid)
    check_lit(rom, base + 22, grid)
    form(0x801A53F2, 791, b"Depreciation ", base + len(DEPR_RESULT_HEADER), 0)

    # Native three-step date entry, shared by DAYS and BOND. Both known
    # compiler layouts are checked from the stack frame through the two
    # calls. Original month/day/year input prompts and numeric ranges stay
    # native; only message-ID-backed text is repainted.
    for early, late, buffer, mid, sources, suffix in (
        (DATE_MONTH, DATE_MONTH_LATE, 0x14, 687, (0x800B55E0, 0x800B55FA), b"         ...Month"),
        (DATE_DAY, DATE_DAY_LATE, 4, 688, (0x800B566E, 0x800B5680), b"         ...Day  "),
        (DATE_YEAR, DATE_YEAR_LATE, 4, 689, (0x800B56E2, 0x800B56F4), b"         ...Year "),
    ):
        late_layout = rom.count(early) != 1
        anchor = late if late_layout else early
        base = locate(rom, anchor)
        if early == DATE_MONTH:
            first_id, second_id = (0x2A, 0x42) if late_layout else (0x2C, 0x44)
            locate_off = 0x22 if late_layout else 0x24
            first_get, second_get = 0x2E, 0x46
            draw, second_draw, first_return = 0x34, 0x4C, 0x3A
            check_lit(rom, base + second_draw, BASE + abi.grid + 0xD2)
        else:
            first_id, second_id = (
                (0x22, 0x36) if late_layout and early == DATE_YEAR else (0x20, 0x34)
            )
            locate_off = 0x16 if late_layout and early == DATE_YEAR else 0x18
            first_get, second_get = 0x24, 0x38
            draw, first_return = (0x1E if late_layout and early == DATE_YEAR else 0x22), 0x2E
        check_word(rom, base + first_id, 686)
        check_word(rom, base + second_id, mid)
        check_lit(rom, base + locate_off, locate_grid)
        check_lit(rom, base + first_get, getter)
        check_lit(rom, base + second_get, getter)
        check_lit(rom, base + draw, BASE + abi.grid + 0xD2)
        form(sources[0], 686, b"\xf9\xc9\xf9\xc9Input a Date     ", base + first_return, buffer)
        form(sources[1], mid, b"\xf9\xc9\xf9\xc9" + suffix, base + len(anchor), buffer)

    validate_rows(rows, locale)
    return rows, list(guards.values())
