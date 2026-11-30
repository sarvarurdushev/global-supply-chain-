"""Files that are too large to keep in the repository are downloaded on demand
into data/raw/ (which git ignores). Each entry says where it comes from and why.
"""

import urllib.request

from common.paths import RAW

SOURCES = {
    "unosat_package": {
        "file": "EQ20150425NPL_shp.zip",
        "url": "https://cern.ch/unosat-maps/NP/EQ20150425NPL/EQ20150425NPL_shp.zip",
        "what": "UNOSAT / Copernicus EMS / NGA damage package (29 map layers) - the original damage sites",
        "licence": "CC BY-NC-SA 3.0 (UNITAR/UNOSAT; Copernicus EMS EMSR125; U.S. NGA)",
        "bytes": 3_680_326,
    },
    "shakemap_grid_2017": {
        "file": "usgs-shakemap-atlas-v5-2017-grid.xml",
        "url": "https://earthquake.usgs.gov/product/shakemap/atlas20150425061125/atlas/1490383878709/download/grid.xml",
        "what": "USGS ShakeMap Atlas v5 grid (2017), 0.033 deg - the grid the team's analyses use",
        "licence": "US Government public domain",
        "bytes": 3_620_861,
    },
    "shakemap_grid_2020": {
        "file": "usgs-shakemap-4-2020-grid.xml",
        "url": "https://earthquake.usgs.gov/product/shakemap/us20002926/atlas/1594162031303/download/grid.xml",
        "what": "USGS ShakeMap 4.0 atlas grid (2020), 0.0167 deg - the model behind the app's contours",
        "licence": "US Government public domain",
        "bytes": 14_875_206,
    },
    "worldpop_2015_100m": {
        "file": "npl_ppp_2015_UNadj.tif",
        "url": "https://data.worldpop.org/GIS/Population/Global_2000_2020/2015/NPL/npl_ppp_2015_UNadj.tif",
        "what": "WorldPop 2015 people per ~100 m cell, UN-adjusted - Sardorbek's exposure method",
        "licence": "CC BY 4.0 (WorldPop, www.worldpop.org)",
        "bytes": 82_012_619,
    },
}


def ensure(key):
    """Return the local path of a source, downloading it first if it is not there yet."""
    source = SOURCES[key]
    path = RAW / source["file"]
    if path.exists() and path.stat().st_size == source["bytes"]:
        return path
    RAW.mkdir(parents=True, exist_ok=True)
    print(f"  downloading {source['what']}\n    from {source['url']}")
    partial = path.with_suffix(path.suffix + ".part")
    urllib.request.urlretrieve(source["url"], partial)
    size = partial.stat().st_size
    if size != source["bytes"]:
        raise RuntimeError(f"{key}: expected {source['bytes']:,} bytes, got {size:,} - the source may have changed")
    partial.rename(path)
    return path
