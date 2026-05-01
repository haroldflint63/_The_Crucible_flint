# Project 4 — Baselight/Xytech → Video Pipeline

End-to-end pipeline that:

1. Re-uses **Project 1** logic to ingest a **Baselight** export and a
   **Xytech** workorder, producing per-line *folder/frame-range* rows that
   match the spring 2026 answer key (66/66 rows).
2. Persists the data to a JSON-backed "database" with two collections:
   - `baselight`  → `{folder, frames}` documents
   - `xytech`     → single `{workorder, producer, operator, job, locations, notes}` doc
3. Processes a movie file: keeps only mark **ranges** that fit inside the
   movie, expands each by **2 second handles** (e.g. mark `88` @ 24 fps
   becomes `40-136`), renders each shot, makes a 96×74 thumbnail, and
   writes an XLSX report with `Location | Frame range | Timecode | Thumbnail`.
4. Optionally **watermarks** every render with its filename.
5. Optionally **uploads** every render to Vimeo via the Vimeo API.
6. Optionally exports an **inventory CSV** of your Vimeo account
   (`Title | URI | Public Link | Status`).

## Requirements

- Python 3
- `ffmpeg` / `ffprobe` (`brew install ffmpeg`)
- `pip3 install -r requirements.txt`
- `src/vimeo_credentials.py` populated with your Vimeo API token
  (only needed for `--upload` and `--vimeo-csv`).

## Usage

### 1. Populate the database (Project 1 work)

```bash
python3 src/main.py \
  --baselight ~/Downloads/Baselight_export_spring2026.txt \
  --xytech    ~/Downloads/Xytech_spring2026.txt
```

Writes `project_db.json` at the repo root.

### 2. Process a movie

```bash
python3 src/main.py \
  --process  /path/to/Planeshifter.mp4 \
  --output   out/proj4_report.xlsx \
  --watermark \
  --upload
```

- `--process <file>` — required movie input. fps + total frames are read
  with `ffprobe`; timecode conversion is hand-rolled in
  [src/utils/timecode.py](src/utils/timecode.py).
- `--output <file.xlsx>` — XLSX report with embedded thumbnails.
- `--watermark` — burn the shot filename onto each rendered clip
  (drawtext overlay, bottom-right).
- `--upload` — upload every rendered shot to Vimeo via PyVimeo.

Renders are written to `out/shots/`, thumbnails to `out/thumbs/`.

### 3. Vimeo inventory CSV

```bash
python3 src/main.py --vimeo-csv out/vimeo_inventory.csv
```

Pulls every video on your account and writes
`Title, URI, Public Link, Status` (status combines upload + transcode
state, e.g. `available/complete`).

## Files

| File | Purpose |
|------|---------|
| [src/main.py](src/main.py) | argparse driver — orchestrates everything |
| [src/database.py](src/database.py) | JSON-backed DB + Baselight/Xytech parsers |
| [src/utils/timecode.py](src/utils/timecode.py) | Hand-written frame ↔ HH:MM:SS:FF |
| [src/utils/ffmpeg_helpers.py](src/utils/ffmpeg_helpers.py) | ffprobe info, render, thumbnail, watermark |
| [src/upload_to_vimeo.py](src/upload_to_vimeo.py) | Standalone Vimeo upload smoke test |
| [src/frame_to_timecode.py](src/frame_to_timecode.py) | CLI from week 11 (kept for reference) |
