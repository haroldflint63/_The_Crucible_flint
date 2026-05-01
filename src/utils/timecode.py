"""Frame <-> SMPTE-style timecode (HH:MM:SS:FF), non-drop, integer fps."""


def frame_to_timecode(frame: int, fps: float) -> str:
    fps_int = int(round(fps)) if fps else 24
    if fps_int <= 0:
        fps_int = 24
    total_seconds = frame // fps_int
    frames = frame % fps_int
    hours = total_seconds // 3600
    minutes = (total_seconds % 3600) // 60
    seconds = total_seconds % 60
    return f"{hours:02}:{minutes:02}:{seconds:02}:{frames:02}"


def range_to_timecode(start: int, end: int, fps: float) -> str:
    return f"{frame_to_timecode(start, fps)}-{frame_to_timecode(end, fps)}"
