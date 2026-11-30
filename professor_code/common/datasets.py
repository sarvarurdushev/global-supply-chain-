"""One function per dataset, returning it as a pandas table (or plain Python where
a table does not fit). All of them read the committed files in data/processed/.
"""

import pandas as pd

from common.files import load_processed
from common.shakemap import contours_to_rings


def load_unosat_sites():
    """UNOSAT satellite-detected damage sites (4,583 points), in the original file order.

    `site_id` is the row number, site_00001 = the first row, exactly as Shakhriyor
    numbered them, so his cleaned file and this table line up row for row.
    """
    features = load_processed("nepal-2015-unosat-damage-sites")["features"]
    rows = []
    for i, f in enumerate(features):
        lon, lat = f["geometry"]["coordinates"][:2]
        p = f["properties"]
        rows.append(
            {
                "site_id": f"site_{i + 1:05d}",
                "longitude": lon,
                "latitude": lat,
                "damage_class": p["damageClass"],
                "sensor_date": p["sensorDate"],
                "confidence": p["confidence"],
                "field_validated": p["fieldValidated"],
                "settlement": p["settlement"],
            }
        )
    return pd.DataFrame(rows)


def load_unosat_original():
    """The ORIGINAL UNOSAT shapefile (UNOSAT_Damage_Sites.shp) read straight from the
    downloaded package, with every field as published (SiteID, Main_Damag, SensorDate, ...).

    This is what the team worked from, and what the independent audit checks against.
    """
    import geopandas as gpd

    from common.downloads import ensure

    return gpd.read_file(f"zip://{ensure('unosat_package')}!UNOSAT_Damage_Sites.shp")


def load_districts():
    """The 75 districts of 2015 (OCHA COD-AB, Nawalparasi and Rukum merged back), as GeoJSON features."""
    return load_processed("nepal-districts-adm2-2015")["features"]


def load_contour_rings():
    """The 2020 ShakeMap MMI contours as closed rings (see common/shakemap.py)."""
    return contours_to_rings(load_processed("nepal-2015-shakemap-contours")["features"])
