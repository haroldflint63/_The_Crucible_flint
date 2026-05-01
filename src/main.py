"""
Project 4 driver.

Examples
--------
# 1) Populate the database from raw Baselight + Xytech files (proj1 work):
python3 src/main.py --baselight ~/Downloads/Baselight_export_spring2026.txt \
                    --xytech    ~/Downloads/Xytech_spring2026.txt

# 2) Process a movie against the populated database, render shots,
#    upload to Vimeo, and write an XLSX report:
python3 src/main.py --process /path/to/Planeshifter.mp4 \
                    --output  out/proj4_report.xlsx \
                    --watermark \
                    --upload

# 3) Export Vimeo account inventory CSV:
python3 src/main.py --vimeo-csv out/vimeo_inventory.csv
"""
import argparse
import csv
import os
import sys

sys.path.insert(0, os.path.dirname(__file__))

from database import (ProjectDB, parse_baselight, parse_baselight_overlap,
                      parse_xytech)
from utils.ffmpeg_helpers import (
    check_ffmpeg, get_fps, get_total_frames,
    thumbnail_at_frame, render_shot,
)
from utils.timecode import frame_to_timecode, range_to_timecode


DB_PATH = os.path.join(os.path.dirname(__file__), "..", "project_db.json")
RENDER_DIR = os.path.join(os.path.dirname(__file__), "..", "out", "shots")
THUMB_DIR = os.path.join(os.path.dirname(__file__), "..", "out", "thumbs")
HANDLE_SECONDS = 2


# ----------------------------- helpers --------------------------------------

def _parse_range(rng: str):
    if "-" in rng:
        a, b = rng.split("-", 1)
        return int(a), int(b)
    return int(rng), int(rng)


def _add_handles(start: int, end: int, fps: float, total_frames: int):
    pad = int(round(HANDLE_SECONDS * fps))
    new_start = max(0, start - pad)
    new_end = min(total_frames - 1, end + pad)
    return new_start, new_end


# ----------------------------- commands -------------------------------------

def cmd_populate(args, db: ProjectDB) -> None:
    if not args.xytech or not args.baselight:
        print("[ERROR] --baselight and --xytech are both required to populate.")
        sys.exit(1)

    print(f"[DB] Parsing Xytech: {args.xytech}")
    xy_doc = parse_xytech(args.xytech)
    db.set_xytech(xy_doc)

    locs = xy_doc.get("locations", [])
    if len(args.baselight) == 1:
        print(f"[DB] Parsing Baselight: {args.baselight[0]}")
        bl_entries = parse_baselight(args.baselight[0], locs)
    else:
        print(f"[DB] EC mode: intersecting {len(args.baselight)} Baselight files:")
        for p in args.baselight:
            print(f"      - {p}")
        bl_entries = parse_baselight_overlap(args.baselight, locs)
    db.set_baselight(bl_entries)

    db.save()
    print(f"[DB] Saved {len(bl_entries)} baselight rows + 1 xytech doc -> {db.path}")


def cmd_process(args, db: ProjectDB) -> None:
    video = args.process
    if not os.path.isfile(video):
        print(f"[ERROR] Video not found: {video}")
        sys.exit(1)

    check_ffmpeg()
    fps = get_fps(video)
    total = get_total_frames(video)
    print(f"[VIDEO] {video}")
    print(f"[VIDEO] fps={fps:.3f}  total_frames={total}  "
          f"duration={frame_to_timecode(total, fps)}")

    bl = db.baselight()
    if not bl:
        print("[ERROR] Baselight collection empty. Run --baselight/--xytech first.")
        sys.exit(1)

    # 6) keep ONLY mark RANGES (skip single-frame marks) that fit in the video
    selected = []
    for row in bl:
        if "-" not in row["frames"]:
            continue
        start, end = _parse_range(row["frames"])
        if end >= total:
            continue
        new_start, new_end = _add_handles(start, end, fps, total)
        selected.append({
            "folder": row["folder"],
            "orig": row["frames"],
            "start": new_start,
            "end": new_end,
            "frames": f"{new_start}-{new_end}",
            "timecode": range_to_timecode(new_start, new_end, fps),
        })

    print(f"[PROCESS] {len(selected)} mark ranges fit in the movie.")

    os.makedirs(RENDER_DIR, exist_ok=True)
    os.makedirs(THUMB_DIR, exist_ok=True)

    base = os.path.splitext(os.path.basename(video))[0]
    for i, hit in enumerate(selected, 1):
        tag = f"{base}_{hit['frames']}"
        thumb_path = os.path.join(THUMB_DIR, f"{tag}.jpg")
        shot_path = os.path.join(RENDER_DIR, f"{tag}.mp4")
        thumbnail_at_frame(video, hit["start"], fps, thumb_path, "96x74")
        watermark = tag if args.watermark else None
        render_shot(video, hit["start"], hit["end"], fps, shot_path,
                    watermark_text=watermark)
        hit["thumb"] = thumb_path
        hit["shot"] = shot_path
        print(f"  [{i:>3}/{len(selected)}] {hit['folder']}  {hit['frames']}")

    # 8) XLSX export
    if args.output:
        _write_xlsx(args.output, selected)
        print(f"[XLSX] -> {args.output}")

    # 10) Upload renders to Vimeo
    if args.upload:
        _upload_renders(selected)


def _write_xlsx(path: str, rows: list) -> None:
    from openpyxl import Workbook
    from openpyxl.drawing.image import Image as XLImage

    wb = Workbook()
    ws = wb.active
    ws.title = "Shots"
    ws.append(["Location", "Frame range", "Timecode", "Thumbnail"])
    for col, w in zip("ABCD", (60, 18, 28, 18)):
        ws.column_dimensions[col].width = w

    for i, row in enumerate(rows, start=2):
        ws.cell(row=i, column=1, value=row["folder"])
        ws.cell(row=i, column=2, value=row["frames"])
        ws.cell(row=i, column=3, value=row["timecode"])
        ws.row_dimensions[i].height = 60
        if row.get("thumb") and os.path.isfile(row["thumb"]):
            img = XLImage(row["thumb"])
            img.width, img.height = 96, 74
            ws.add_image(img, f"D{i}")

    os.makedirs(os.path.dirname(os.path.abspath(path)) or ".", exist_ok=True)
    wb.save(path)


def _upload_renders(rows: list) -> None:
    try:
        import vimeo
        from vimeo_credentials import (VIMEO_ACCESS_TOKEN, VIMEO_CLIENT_ID,
                                       VIMEO_CLIENT_SECRET)
    except Exception as e:
        print(f"[VIMEO] Skipping upload ({e})")
        return

    client = vimeo.VimeoClient(token=VIMEO_ACCESS_TOKEN,
                               key=VIMEO_CLIENT_ID,
                               secret=VIMEO_CLIENT_SECRET)
    for row in rows:
        shot = row.get("shot")
        if not shot or not os.path.isfile(shot):
            continue
        print(f"[VIMEO] Uploading {os.path.basename(shot)} ...")
        try:
            uri = client.upload(shot, data={
                "name": os.path.basename(shot),
                "description": f"{row['folder']} {row['frames']} ({row['timecode']})",
            })
            row["vimeo_uri"] = uri
            print(f"[VIMEO]  -> {uri}")
        except Exception as e:
            print(f"[VIMEO] Upload failed: {e}")


def cmd_vimeo_csv(args) -> None:
    import vimeo
    from vimeo_credentials import (VIMEO_ACCESS_TOKEN, VIMEO_CLIENT_ID,
                                   VIMEO_CLIENT_SECRET)
    client = vimeo.VimeoClient(token=VIMEO_ACCESS_TOKEN,
                               key=VIMEO_CLIENT_ID,
                               secret=VIMEO_CLIENT_SECRET)

    rows = []
    page = 1
    while True:
        resp = client.get(
            "/me/videos",
            params={"page": page, "per_page": 50,
                    "fields": "name,uri,link,status,transcode.status"}
        ).json()
        for v in resp.get("data", []):
            transcode = (v.get("transcode") or {}).get("status", "")
            status = v.get("status", "")
            combined = status if not transcode else f"{status}/{transcode}"
            rows.append([v.get("name", ""), v.get("uri", ""),
                         v.get("link", ""), combined])
        if not resp.get("paging", {}).get("next"):
            break
        page += 1

    out = args.vimeo_csv
    os.makedirs(os.path.dirname(os.path.abspath(out)) or ".", exist_ok=True)
    with open(out, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["Title", "URI", "Public Link", "Status"])
        w.writerows(rows)
    print(f"[VIMEO] {len(rows)} videos -> {out}")


# ----------------------------- entrypoint -----------------------------------

def main():
    p = argparse.ArgumentParser(description="Project 4 — proxy / shot pipeline")
    p.add_argument("--baselight", nargs="+",
                   help="Path(s) to Baselight export .txt files to ingest. "
                        "Pass 2+ files for EC mode (frame-range overlap).")
    p.add_argument("--xytech", help="Path to a Xytech workorder .txt to ingest")
    p.add_argument("--process", help="Path to the movie file to process")
    p.add_argument("--output", help="Output XLSX path (used with --process)")
    p.add_argument("--watermark", action="store_true",
                   help="Burn shot filename as watermark on renders")
    p.add_argument("--upload", action="store_true",
                   help="Upload rendered shots to Vimeo")
    p.add_argument("--vimeo-csv", dest="vimeo_csv",
                   help="Export Vimeo account inventory CSV to this path")
    p.add_argument("--db", default=DB_PATH, help="JSON database file path")
    args = p.parse_args()

    if not any([args.baselight, args.xytech, args.process, args.vimeo_csv]):
        p.print_help()
        sys.exit(0)

    db = ProjectDB(args.db)

    if args.baselight or args.xytech:
        cmd_populate(args, db)

    if args.process:
        cmd_process(args, db)

    if args.vimeo_csv:
        cmd_vimeo_csv(args)


if __name__ == "__main__":
    main()
