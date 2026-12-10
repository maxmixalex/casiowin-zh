"""Bounded archive research: menu and raw copy-loop diagnostics, no ROM output."""
import concurrent.futures
import json
from urllib.parse import quote
from urllib.request import Request, urlopen

from casiowin_zh.build import OS_END, OS_START, ROM_SIZE
from casiowin_zh.firmware_matrix import inspect_firmware, os_window
from casiowin_zh.portable_menu import HEADER_PREFIX, discover_menu, locate_icon_hook
from casiowin_zh.portable_raw_menu import (
    LEGACY_PREFIX, MODERN_PREFIX, discover_raw_menu, resolve_sources, load_sources,
)
from casiowin_zh.portable_renderer import locate, read_literal
from casiowin_zh.portable_grid_mini import build_grid_mini_experiment
from casiowin_zh.native import sha256

ROOT = "https://bible.planet-casio.com/common/casio/os_boot_setup/"
PATHS = (
    "g35e/os/2.02.bin", "g35e/os/2.04.bin", "g35e/os/2.05.bin", "g35e/os/2.10.bin",
    "fx9750/os/2.02.bin", "fx9750/os/2.04.bin", "g75e/os/2.05.bin",
    "fx9860_g3s/os/2.03.bin",
    "fx9860_g3/os/2.07[2015.0929.1110]+boot[2011.0525.1010].bin",
)

def attempt(fn):
    try:
        return fn()
    except (ValueError, OSError) as exc:
        return {"error": str(exc)}

def inspect(path):
    url = ROOT + quote(path, safe="/")
    with urlopen(Request(url, headers={"User-Agent":"CASIOWIN-zh research"}), timeout=15) as response:
        if not response.geturl().startswith(ROOT):
            raise ValueError("Unexpected redirect")
        data = response.read(ROM_SIZE+1)
    _, rep = os_window(data)
    if len(data) < OS_END or len(data) > ROM_SIZE:
        raise ValueError("Not an archive boot/OS prefix")
    rom = data.ljust(ROM_SIZE, b"\xff")
    base = inspect_firmware(rom)
    def menu_diag():
        h = locate(rom, HEADER_PREFIX[4:]) + len(HEADER_PREFIX)-4
        i, count = locate_icon_hook(rom)
        return {"h": hex(h), "i": hex(i), "count":count, "h_bytes":rom[h:h+18].hex(),
                "i_bytes":rom[i:i+16].hex()}
    def menu_bind():
        a = discover_menu(rom)
        return {"indices":a.icon_indices,
                "unknown_rasters":[sha256(rom[(p:=int.from_bytes(rom[a.table+16*j:a.table+16*j+4],"big")-0x80000000):p+68])
                                  for j,x in enumerate(a.icon_indices) if x is None]}
    def raw_diag():
        results=[]
        for name, prefix, delta in (("legacy", LEGACY_PREFIX,len(LEGACY_PREFIX)-2),("modern",MODERN_PREFIX,8)):
            start=OS_START
            while (p:=rom.find(prefix,start,OS_END))>=0:
                h=p+delta
                results.append({"type":name,"hook":hex(h),"bytes":rom[h-8:h+48].hex(),
                                "ram":attempt(lambda:hex(read_literal(rom,h+(2 if name=="legacy" else 8))))})
                start=p+2
                if len(results)>=8: break
        return results
    def raw_bind():
        a=discover_raw_menu(rom)
        return {"hook":hex(a.hook),"ram":hex(a.ram),"legacy":a.legacy}
    def grid():
        result=build_grid_mini_experiment(rom)
        return {"labels":result.labels,"bounds":result.bounds,"context":result.context.mapped_rules}
    return {"path":path,"representation":rep,"build":base.get("build_stamp"),
            "header":base.get("header_version"),"menu":attempt(menu_diag),
            "menu_bind":attempt(menu_bind),"raw":raw_diag(),"raw_bind":attempt(raw_bind),
            "raw_sources":attempt(lambda:len(resolve_sources(rom,load_sources()))),
            "grid":attempt(grid),"combined":inspect_firmware(rom,compile_virtual=True).get("components",{}).get("combined")}

def main():
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        for path,result in zip(PATHS,pool.map(lambda p:attempt(lambda:inspect(p)),PATHS),strict=True):
            print(json.dumps({"sample":path,"report":result}),flush=True)

if __name__=="__main__": main()
