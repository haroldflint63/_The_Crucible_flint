"""
Simple JSON-backed "database" with two collections (MongoDB-style):

  - baselight : list of {"folder": <str>, "frames": <str>}
                where frames is the proj1-processed individual frame or "start-end"
  - xytech    : single document with workorder + locations

Stored as a single JSON file to keep dependencies minimal.
"""
import json
import os
from typing import Dict, List


class ProjectDB:
    def __init__(self, path: str):
        self.path = path
        self.data: Dict = {"baselight": [], "xytech": {}}
        if os.path.isfile(path):
            with open(path, "r") as f:
                self.data = json.load(f)

    def save(self) -> None:
        with open(self.path, "w") as f:
            json.dump(self.data, f, indent=2)

    # ---- Baselight collection (Folder/Frames) ----
    def set_baselight(self, entries: List[Dict]) -> None:
        self.data["baselight"] = entries

    def baselight(self) -> List[Dict]:
        return self.data.get("baselight", [])

    # ---- Xytech collection (Workorder/Location) ----
    def set_xytech(self, doc: Dict) -> None:
        self.data["xytech"] = doc

    def xytech(self) -> Dict:
        return self.data.get("xytech", {})

    def xytech_locations(self) -> List[str]:
        return self.data.get("xytech", {}).get("locations", [])


# ---- Parsers ----

def parse_xytech(filepath: str) -> Dict:
    """Parse a Xytech workorder file into a single document."""
    doc = {
        "workorder": None,
        "producer": "",
        "operator": "",
        "job": "",
        "locations": [],
        "notes": "",
    }
    with open(filepath, "r") as f:
        lines = [ln.rstrip("\n") for ln in f if ln.strip()]

    section = None
    for line in lines:
        s = line.strip()
        if s.lower().startswith("xytech workorder"):
            parts = s.split()
            if parts[-1].isdigit():
                doc["workorder"] = int(parts[-1])
            section = None
        elif s.lower().startswith("producer:"):
            doc["producer"] = s.split(":", 1)[1].strip()
            section = None
        elif s.lower().startswith("operator:"):
            doc["operator"] = s.split(":", 1)[1].strip()
            section = None
        elif s.lower().startswith("job:"):
            doc["job"] = s.split(":", 1)[1].strip()
            section = None
        elif s.lower().startswith("location:"):
            section = "locations"
        elif s.lower().startswith("notes:"):
            section = "notes"
        elif section == "locations" and s.startswith("/"):
            doc["locations"].append(s)
        elif section == "notes":
            doc["notes"] = (doc["notes"] + " " + s).strip()

    return doc


def _frames_to_ranges(frames: List[int]) -> List[str]:
    """Collapse sorted unique frame ints into "n" or "start-end" strings."""
    if not frames:
        return []
    out = []
    start = prev = frames[0]
    for n in frames[1:]:
        if n == prev + 1:
            prev = n
            continue
        out.append(str(start) if start == prev else f"{start}-{prev}")
        start = prev = n
    out.append(str(start) if start == prev else f"{start}-{prev}")
    return out


def parse_baselight(filepath: str, xytech_locations: List[str]) -> List[Dict]:
    """
    Parse a Baselight export file into proj1-style documents.

    Each Baselight line is:  /baselightfilesystem1/<sub/path> <frame> <frame> ...
    We map <sub/path> to its matching Xytech /hpsansXX/production/<sub/path>
    location, then collapse contiguous frames into ranges. Bad frames
    (non-numeric like "<err>") are dropped.
    """
    # Build lookup: sub/path  ->  full xytech location
    lookup = {}
    for loc in xytech_locations:
        # e.g. /hpsans16/production/SuperMarioBros/reel1/partA/1920x1080
        parts = loc.strip("/").split("/")
        # drop the first 2 path segments (host + "production")
        sub = "/".join(parts[2:]) if len(parts) > 2 else loc
        lookup[sub] = loc

    entries: List[Dict] = []
    with open(filepath, "r") as f:
        for raw in f:
            tokens = raw.strip().split()
            if not tokens:
                continue
            base_path = tokens[0]
            # /baselightfilesystem1/SuperMarioBros/reel1/partA/1920x1080
            #  -> SuperMarioBros/reel1/partA/1920x1080
            sub = "/".join(base_path.strip("/").split("/")[1:])
            xytech_loc = lookup.get(sub)
            if not xytech_loc:
                continue
            nums = sorted({int(tok) for tok in tokens[1:] if tok.isdigit()})
            for rng in _frames_to_ranges(nums):
                entries.append({"folder": xytech_loc, "frames": rng})
    return entries


def _expand(rng: str):
    if "-" in rng:
        a, b = rng.split("-", 1)
        return range(int(a), int(b) + 1)
    return range(int(rng), int(rng) + 1)


def parse_baselight_overlap(filepaths: List[str],
                            xytech_locations: List[str]) -> List[Dict]:
    """
    EC mode: ingest multiple Baselight files and keep only the (folder, frame)
    pairs that appear in EVERY file. Then collapse the surviving frames into
    proj1-style ranges per folder.
    """
    per_file_sets = []
    for path in filepaths:
        rows = parse_baselight(path, xytech_locations)
        s = set()
        for r in rows:
            for fr in _expand(r["frames"]):
                s.add((r["folder"], fr))
        per_file_sets.append(s)

    common = set.intersection(*per_file_sets) if per_file_sets else set()

    by_folder: Dict[str, List[int]] = {}
    for folder, fr in common:
        by_folder.setdefault(folder, []).append(fr)

    entries: List[Dict] = []
    # preserve xytech_locations ordering for stable output
    order = [loc for loc in xytech_locations if loc in by_folder]
    order += [f for f in by_folder if f not in order]
    for folder in order:
        for rng in _frames_to_ranges(sorted(by_folder[folder])):
            entries.append({"folder": folder, "frames": rng})
    return entries
