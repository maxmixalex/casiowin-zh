# SPDX-License-Identifier: GPL-3.0-only
"""Bounded read-only intake of public historical CASIO archive files.

Never executes or persists firmware, and emits only structural audit metadata.
Not used by normal CI or the installation pipeline.
"""

import json
import re
from html.parser import HTMLParser
from urllib.error import URLError
from urllib.parse import unquote, urljoin, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

ROOT = "https://bible.planet-casio.com/common/casio/os_boot_setup/"
ROOT_PATH = urlsplit(ROOT).path
INDEX_LIMIT = 512 * 1024
ROM_LIMIT = 4 * 1024 * 1024
MAX_DIRS = 9
MAX_FILES = 24
VERSION = re.compile(r"(?<!\d)0?2[._-](0?[234579]|1[01])(?!\d)")


def permitted(url: str) -> bool:
    parts = urlsplit(url)
    path = unquote(parts.path)
    return (
        parts.scheme == "https"
        and parts.netloc == "bible.planet-casio.com"
        and not parts.query
        and not parts.fragment
        and path.startswith(ROOT_PATH)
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
    candidates = {urljoin(ROOT, "fx9860_g2/os/")}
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


def main() -> int:
    from casiowin_zh.firmware_matrix import inspect_firmware

    try:
        root = fetch(ROOT, INDEX_LIMIT)
        dirs = candidate_directories(root)
    except (OSError, ValueError, URLError) as exc:
        print(json.dumps({"index": ROOT, "error": str(exc)}))
        dirs = candidate_directories(b"")
    candidates = set()
    for url in dirs:
        try:
            files = [entry for entry in links(url, fetch(url, INDEX_LIMIT)) if candidate_version(entry)]
            print(json.dumps({"directory": url, "candidates": files[:80]}))
            candidates.update(files)
        except (OSError, ValueError, URLError) as exc:
            print(json.dumps({"directory": url, "error": str(exc)}))
    missing = {"02.03", "02.07", "02.10"}
    ordered = sorted(candidates, key=lambda url: (candidate_version(url) not in missing, url))
    checked = 0
    for url in ordered[:MAX_FILES]:
        try:
            data = fetch(url, ROM_LIMIT)
            report = inspect_firmware(data)
            print(json.dumps({"source": url, **report}, ensure_ascii=True))
            checked += 1
        except (OSError, ValueError, URLError) as exc:
            print(json.dumps({"source": url, "error": str(exc)}))
    print(json.dumps({"candidates": len(ordered), "validated_images": checked, "runtime_tested": False}))
    return int(checked == 0)


if __name__ == "__main__":
    raise SystemExit(main())
