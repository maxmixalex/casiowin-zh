# SPDX-License-Identifier: GPL-3.0-only
"""Read-only Mini ABI/source inventory for public archive fixtures."""
import concurrent.futures
import json
from urllib.parse import quote
from urllib.request import Request, urlopen

from casiowin_zh.build import OS_END, OS_START, ROM_SIZE
from casiowin_zh.catalog import LOCALE, load_object
from casiowin_zh.context_sites import bind_index, derive_anchors, index_windows, WINDOWS
from casiowin_zh.firmware_matrix import os_window, startup_family
from casiowin_zh.mini import (
    HELP_CALLERS, HELP_PADDING_CALLER, PREVIEW_INTERVAL_CALLER, PREVIEW_SENSOR_CALLER,
    MINI_LABEL_SITES, MINI_PRINT,
)
from casiowin_zh.native import sha256
from casiowin_zh.portable_mini import build_mini_experiment

ROOT = "https://bible.planet-casio.com/common/casio/os_boot_setup/"
PATHS = (
    "g75e/os/2.05.bin",
    "fx9860_g3s/os/2.03.bin",
    "fx9860_g3/os/2.04[2015.0226.1149]+boot[2011.0525.1010].bin",
    "fx9860_g3/os/2.07[2015.0929.1110]+boot[2011.0525.1010].bin",
)
def fetch(path):
    url = ROOT + quote(path, safe="/")
    with urlopen(Request(url, headers={"User-Agent":"CASIOWIN-zh Mini research"}), timeout=20) as r:
        if not r.geturl().startswith(ROOT):
            raise ValueError("unexpected redirect")
        data = r.read(ROM_SIZE + 1)
    rom, _ = os_window(data)
    if startup_family(rom) != "observed-sh4a":
        raise ValueError("non-SH4A fixture")
    return rom
def source(rom, off):
    return rom[off:rom.index(0,off)+1]
def find_all(rom, needle):
    found=[]; pos=OS_START
    while (pos:=rom.find(needle,pos,OS_END))>=0:
        found.append(pos)
        pos+=1
        if len(found)>256: break
    return found
def main():
    ref=fetch(PATHS[0])
    catalog=load_object(LOCALE/"help-text.json")
    callers=sorted(set(HELP_CALLERS)|{HELP_PADDING_CALLER,PREVIEW_INTERVAL_CALLER,PREVIEW_SENSOR_CALLER}|{c for c,_ in MINI_LABEL_SITES})
    class Rule:
        def __init__(self,c):self.caller=c
    anchors=derive_anchors(ref,[Rule(c) for c in callers])
    needle=ref[MINI_PRINT:MINI_PRINT+24]
    print(json.dumps({"mini_wrapper":needle.hex(),"anchors":len(anchors)}),flush=True)
    def inspect(path):
        try:
            rom=ref if path==PATHS[0] else fetch(path)
            sites=bind_index(index_windows(rom,{a.window for a in anchors}),anchors)
            labels=catalog["labels"];docs=catalog["documents"]
            result={"path":path,"build":rom[0x24ffe0:0x24ffee].decode("ascii"),"mini_entries":find_all(rom,needle),
                    "callers":{hex(c):hex(v) for c,v in sites.items()},"documents":[],"labels":[]}
            for group,rows in (("documents",docs),("labels",labels)):
                for row in rows:
                    off=int(row["offset"],16); raw=source(ref,off)
                    assert sha256(raw)==row["sha256"]
                    offsets=find_all(rom,raw)
                    # Built-in sensor ID is part of the stock record, not just the name.
                    if "sensor_id" in row and row["sensor_id"]:
                        offsets=[p for p in offsets if int.from_bytes(rom[p+28:p+30],"big")==row["sensor_id"]]
                    result[group].append({"source":hex(off),"matches":len(offsets),
                                         "offset":hex(offsets[0]) if len(offsets)==1 else None})
            result["docs_exact"]=sum(x["matches"]==1 for x in result["documents"])
            result["labels_exact"]=sum(x["matches"]==1 for x in result["labels"])
            full=rom.ljust(ROM_SIZE,b"\xff")
            try:
                built=build_mini_experiment(full)
                restored=bytearray(built.render.image)
                assert built.render.image[:OS_START]==full[:OS_START]
                assert built.render.image[OS_END:]==full[OS_END:]
                for off,before,after in built.render.ranges:
                    assert restored[off:off+len(after)]==after
                    restored[off:off+len(before)]=before
                assert restored==full
                result["combined"]={"labels":built.labels,"documents":built.documents,
                    "lines":built.lines,"glyphs":built.glyphs,"legacy_documents":built.legacy_documents,
                    "reverse":True,"runtime_tested":False}
            except ValueError as error:
                result["combined"]={"error":str(error)}
            return result
        except (OSError, ValueError) as e:
            return {"path":path,"error":str(e)}
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        for x in pool.map(inspect,PATHS):
            # Only address/count metadata, never original strings or ROM bytes.
            print(json.dumps(x),flush=True)

if __name__=="__main__":main()
