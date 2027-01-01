"""Local regression suite for the three scans cited in the technical papers."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
from shutil import copyfile
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from manga import convert_page

# An explicit folder keeps private pages out of the repository and CI.
FIXTURES = (
    ("Krazy_Kat_1916-07-09.jpg", 24, 1),
    ("Little_Nemo_1905-10-15.jpg", 32, 3),
    ("page.png", 72, 14),
)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    args = parser.parse_args()
    with TemporaryDirectory() as temp, patch("cloud.call",side_effect=AssertionError("network")):
        for name, candidates, selected in FIXTURES:
            page = Path(temp) / name
            copyfile(args.folder/name,page)
            before = sha256(page.read_bytes()).digest()
            dest = convert_page(page, ("clip","psd","svg","tiff")).directory
            row = json.loads((dest/"report.json").read_bytes())["pages"][0]
            scores = {k:v["ink_iou"] for k,v in row["comparisons"].items()}
            print(name,row["source_size"],row["candidates"],row["balloons"],scores,flush=True)
            if (before != sha256(page.read_bytes()).digest() or
                    row["source_size"] != row["layer_size"] or
                    (row["candidates"],row["balloons"]) != (candidates,selected) or
                    set(scores) != {"clip","psd","svg"} or
                    not row["unchanged_outside_mask"] or
                    any(score is None or score < .90 for score in scores.values())):
                raise RuntimeError("Regression on "+name)


if __name__ == "__main__":
    main()
