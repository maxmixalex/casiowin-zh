# SPDX-License-Identifier: GPL-3.0-only
"""Bounded read-only intake of public historical CASIO archive files.

Never executes or persists firmware, and emits only structural audit metadata.
Not used by normal CI or the installation pipeline.
"""

import json
import re
from html.parser import HTMLParser
from urllib.error import URLError
from urllib.parse import quote, unquote, urljoin, urlsplit, urlunsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

ROOT = "https://bible.planet-casio.com/common/casio/os_boot_setup/"
ROOT_PATH = urlsplit(ROOT).path
TOPICS = ("https://tiplanet.org/forum/viewtopic.php?p=159605", "https://tiplanet.org/forum/viewtopic.php?p=222969")
OLD_ROOT = "/casio/os_boot_setup/"
INDEX_LIMIT = 512 * 1024
ROM_LIMIT = 4 * 1024 * 1024
MAX_DIRS = 24
MAX_FILES = 48
VERSION = re.compile(r"(?<!\d)0?2[._-](0?[234579]|1[01])(?!\d)")


def permitted(url: str) -> bool:
    parts = urlsplit(url)
    path = unquote(parts.path)
    return (
        parts.scheme == "https"
        and parts.netloc == "bible.planet-casio.com"
        and not parts.query
        and not parts.fragment
        and path.startswith((ROOT_PATH, OLD_ROOT))
        and not any(piece in ("..", ".") for piece in path.split("/"))
        and "\\" not in path
    )


class ArchiveRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not permitted(newurl):
            raise ValueError("Redirect outside public archive")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def fetch(url: str, limit: int) -> bytes:
    if not permitted(url):
        raise ValueError("Unexpected archive URL")
    parts = urlsplit(url)
    url = urlunsplit((parts.scheme, parts.netloc, quote(unquote(parts.path), safe="/-._~"), "", ""))
    request = Request(url, headers={"User-Agent": "CASIOWIN-zh/firmware-intake (read-only research)"})
    with build_opener(ArchiveRedirect()).open(request, timeout=10) as response:
        if not permitted(response.geturl()):
            raise ValueError("Unexpected final URL")
        value = response.read(limit + 1)
    if len(value) > limit:
        raise ValueError("Archive object exceeds intake size limit")
    return value


class Links(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.hrefs: list[str] = []

    def handle_starttag(self, tag, attrs):
        if tag == "a":
            for key, value in attrs:
                if key == "href" and value:
                    self.hrefs.append(value)


def links(url: str, data: bytes) -> list[str]:
    parser = Links()
    parser.feed(data.decode("utf-8", errors="replace"))
    result = set()
    for href in parser.hrefs:
        child = urljoin(url, href)
        if child != url and child.startswith(url) and permitted(child):
            result.add(child)
    return sorted(result)


def candidate_directories(index: bytes) -> list[str]:
    # Historical archive names predate the modern GIII product labels.
    # Select only 02.xx filenames and verify the actual architecture/header.
    candidates = {
        urljoin(ROOT, name + "/os/")
        for name in (
            "fx9860_g2", "fx9860_g3", "fx9860_g3s", "fx9750", "fx9860_au",
            "fx9860_g_sd",
        )
    }
    for child in links(ROOT, index):
        slug = unquote(child[len(ROOT) :]).strip("/")
        if not child.endswith("/") or "/" in slug:
            continue
        normalized = re.sub(r"[^a-z0-9]", "", slug.lower())
        if re.fullmatch(r"fx(?:9750|9860)g(?:2|ii)(?:s|sd|auplus)?", normalized) or re.fullmatch(
            r"g(?:35|75|95)(?:p|plus|usb|e|pusb|pe|s|sd)*", normalized
        ):
            candidates.add(urljoin(child, "os/"))
    return sorted(candidates)[:MAX_DIRS]


def candidate_version(url: str) -> str | None:
    name = unquote(urlsplit(url).path.rsplit("/", 1)[-1])
    if not name.lower().endswith((".bin", ".fls")):
        return None
    match = VERSION.search(name)
    return f"02.{int(match.group(1)):02d}" if match else None


def topic_candidates() -> list[str]:
    found: set[str] = set()
    for url in TOPICS:
        try:
            # These two fixed public topic URLs are evidence sources. Do not
            # accept redirect destinations or URLs from unrelated posts.
            request = Request(url, headers={"User-Agent": "CASIOWIN-zh/firmware-intake"})
            with build_opener(ArchiveRedirect()).open(request, timeout=10) as response:
                data = response.read(INDEX_LIMIT + 1)
            if len(data) > INDEX_LIMIT:
                raise ValueError("Historical topic exceeds intake limit")
            parser = Links()
            parser.feed(data.decode("utf-8", errors="replace"))
            for href in parser.hrefs:
                if href.startswith("http://bible.planet-casio.com/"):
                    href = "https://" + href.removeprefix("http://")
                if permitted(href) and candidate_version(href) in {"02.03", "02.07"}:
                    found.add(href)
                    if urlsplit(href).path.startswith(OLD_ROOT):
                        found.add(href.replace(OLD_ROOT, ROOT_PATH, 1))
            print(json.dumps({"historical_topic": url, "archive_links": sorted(found)}))
        except (OSError, ValueError, URLError) as exc:
            print(json.dumps({"historical_topic": url, "error": str(exc)}))
    return sorted(found)


def diagnose_menu(rom: bytes) -> dict:
    import struct

    from casiowin_zh.build import OS_END, OS_START
    from casiowin_zh.native import sha256
    from casiowin_zh.portable_menu import HEADER_PREFIX, ICON_DIGESTS, ICON_PREFIX, OLD_ECON
    from casiowin_zh.portable_renderer import locate, read_literal
    from casiowin_zh.renderer import BASE

    try:
        h = locate(rom, HEADER_PREFIX) + len(HEADER_PREFIX)
        i = locate(rom, ICON_PREFIX) + len(ICON_PREFIX)
        header = read_literal(rom, h + 4) - BASE
        table = read_literal(rom, i) - BASE
        if not OS_START <= header <= OS_END - 112 or not OS_START <= table <= OS_END - 320:
            raise ValueError("Main menu diagnostic pointer out of range")
        rows = []
        for pos in range(20):
            address = table + 16 * pos
            ptr = struct.unpack_from(">I", rom, address)[0] - BASE
            if not OS_START <= ptr <= OS_END - 68:
                rows.append({"position": pos, "pointer_valid": False})
                continue
            digest = sha256(rom[ptr : ptr + 68])
            known = (
                ICON_DIGESTS.index(digest)
                if digest in ICON_DIGESTS
                else 12 if digest == OLD_ECON else None
            )
            rows.append(
                {"position": pos, "raster_offset": ptr, "raster_sha256": digest, "known_icon": known}
            )
        return {
            "header_hook": h,
            "icon_hook": i,
            "header_sha256": sha256(rom[header : header + 112]),
            "table_offset": table,
            "records_diagnostic_only": rows,
        }
    except (ValueError, struct.error) as exc:
        return {"error": str(exc)}


def message_source_audit(data: bytes) -> dict:
    import struct

    from casiowin_zh.catalog import TARGET, load_int_list, load_object
    from casiowin_zh.native import sha256
    from casiowin_zh.porting import discover_tables, english_table

    ids = sorted(load_int_list(load_object(TARGET)["active_ids"]))
    table = english_table(discover_tables(data), "message")
    packed = bytearray()
    missing = []
    for index in ids:
        value = table.entries[index] if index < len(table.entries) else None
        if value is None:
            missing.append(index)
        else:
            packed.extend(struct.pack(">HH", index, len(value)))
            packed.extend(value)
    return {
        "identity": table.identity[0].decode("ascii").rstrip("\0"),
        "major": table.identity[1],
        "minor": table.identity[2],
        "count": len(table.entries),
        "source_catalog_hash": sha256(bytes(packed)),
        "missing_ids": missing,
    }


def low_tier_menu_references(data: bytes, reference: bytes) -> dict:
    """Locate candidate raster/table references, not an admitted patch site."""
    import struct

    from casiowin_zh.build import OS_END, OS_START
    from casiowin_zh.native import sha256
    from casiowin_zh.portable_menu import discover_menu
    from casiowin_zh.renderer import BASE

    src = discover_menu(reference)
    header = reference[src.header : src.header + 112]
    rasters = [
        reference[p : p + 68]
        for p in (
            struct.unpack_from(">I", reference, src.table + 16 * n)[0] - BASE for n in range(16)
        )
    ]
    matches: dict[int, int] = {}
    headers = []
    for raster_id, raster in enumerate(rasters):
        start = OS_START
        while (pos := data.find(raster, start, OS_END)) >= 0:
            matches[pos + BASE] = raster_id
            start = pos + 1
    start = OS_START
    while (pos := data.find(header, start, OS_END)) >= 0:
        headers.append(pos)
        start = pos + 1
    tables = []
    for address, ident in matches.items():
        if ident != 0:
            continue
        start = OS_START
        pointer = struct.pack(">I", address)
        while (pos := data.find(pointer, start, OS_END - 256)) >= 0:
            start = pos + 1
            if pos % 4:
                continue
            records = [
                matches.get(struct.unpack_from(">I", data, pos + 16 * n)[0])
                for n in range(16)
            ]
            if sum(n is not None for n in records) >= 5:
                tables.append({"offset": pos, "known_icons": records})
    def references(addresses):
        result = []
        for value in addresses:
            pointer = struct.pack(">I", BASE + value)
            start = OS_START
            while (literal := data.find(pointer, start, OS_END)) >= 0:
                start = literal + 1
                if literal % 4:
                    continue
                for pc in range(max(OS_START, literal - 1024), literal, 2):
                    word = int.from_bytes(data[pc:pc + 2], "big")
                    if word >> 12 == 0xD and ((pc + 4) & ~3) + (word & 255) * 4 == literal:
                        result.append({
                            "target_offset": value, "literal_offset": literal, "instruction_offset": pc,
                            "local_instruction_window": data[pc - 14:pc + 20].hex(),
                        })
        return result[:24]
    return {
        "header_offsets": headers,
        "header_refs": references(headers),
        "table_candidates": tables[:12],
        "table_refs": references([x["offset"] for x in tables[:12]]),
        "known_raster_count": len(set(matches.values())),
    }


def check_combined(data: bytes) -> dict:
    from casiowin_zh.build import OS_END, ROM_SIZE
    from casiowin_zh.firmware_matrix import inspect_firmware

    if len(data) == ROM_SIZE:
        full = data
        origin = "complete-archive-image"
    elif OS_END <= len(data) < ROM_SIZE and data[0x10000:0x10008] == b"CASIOWIN":
        # Preserve every byte supplied by the archive. This does NOT create a
        # hardware image or a verified storage filesystem. No runtime test.
        full = data.ljust(ROM_SIZE, b"\xff")
        origin = "archive-prefix-plus-synthetic-erased-tail"
    else:
        return {"error": "Archive does not supply a complete boot/OS prefix"}
    result = inspect_firmware(full, compile_virtual=True)
    return {
        "origin": origin,
        "virtual_build_passed": result["virtual_build_passed"],
        "components": result.get("components"),
        "runtime_tested": False,
        "menu_diagnostic": diagnose_menu(full),
    }


def main() -> int:
    from casiowin_zh.build import OS_END, ROM_SIZE
    from casiowin_zh.firmware_matrix import inspect_firmware
    from casiowin_zh.portable_menu import discover_menu
    from casiowin_zh.portable_renderer import build_experiment

    paths = (
        "fx9860_g3s/os/2.03.bin",
        "fx9860_g3/os/2.07%5B2015.0929.1110%5D%2Bboot%5B2011.0525.1010%5D.bin",
        "g35e/os/2.02.bin", "g35e/os/2.04.bin", "g35e/os/2.05.bin", "g35e/os/2.10.bin",
        "fx9750/os/2.02.bin", "fx9750/os/2.04.bin",
        "fx9860_g3/os/2.04%5B2015.0226.1149%5D%2Bboot%5B2011.0525.1010%5D.bin",
        "g75e/os/2.05.bin",
    )
    checked = 0
    for path in paths:
        url = urljoin(ROOT, path)
        try:
            data = fetch(url, ROM_LIMIT)
            report = inspect_firmware(data)
            full = data.ljust(ROM_SIZE, b"\xff")
            if len(data) < OS_END:
                raise ValueError("Incomplete native OS prefix")
            record = {"source": url, "source_bytes": len(data), **report}
            try:
                rendered = build_experiment(full)
                restored = bytearray(rendered.image)
                for offset, before, after in rendered.ranges:
                    if restored[offset:offset + len(after)] != after:
                        raise ValueError("Reverse source differs")
                    restored[offset:offset + len(before)] = before
                record["base_renderer_reverse"] = bytes(restored) == full
            except ValueError as exc:
                record["base_renderer_error"] = str(exc)
            try:
                menu = discover_menu(full)
                record["native_main_menu_indices"] = menu.icon_indices
            except ValueError as exc:
                record["main_menu_error"] = str(exc)
            record["combined_research"] = check_combined(data)
            print(json.dumps(record, ensure_ascii=True))
            checked += 1
        except (OSError, ValueError, URLError) as exc:
            print(json.dumps({"source": url, "error": str(exc)}))
    print(json.dumps({"validated_images": checked, "runtime_tested": False}))
    return int(checked != len(paths))


if __name__ == "__main__":
    raise SystemExit(main())
