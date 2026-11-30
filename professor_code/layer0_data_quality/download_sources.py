"""
LAYER 0 · DATA & QUALITY — download the large source files

Most inputs are committed to the repository in data/processed/ (cleaned, with
their source, licence and quality report beside them). Three files are too large
to commit and are downloaded here into data/raw/:

  * the 2017 USGS ShakeMap grid  (3.6 MB)  - used by the team's analyses
  * the 2020 USGS ShakeMap grid  (14.9 MB) - the model behind the app's contours
  * WorldPop 2015, 100 m cells   (82 MB)   - Sardorbek's exposure method

Run:  python professor_code/layer0_data_quality/download_sources.py
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # lets us import `common`

from common.downloads import SOURCES, ensure
from common.files import section, show


def main():
    section("Downloading the large source files into data/raw/")
    for key, source in SOURCES.items():
        path = ensure(key)
        show(key, f"{path.stat().st_size:,} bytes  ({source['licence']})")


if __name__ == "__main__":
    main()
