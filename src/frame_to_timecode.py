import argparse

# Set frames per second
FPS = 24

def frame_to_timecode(frame):
    # Calculate total seconds from frame number
    total_seconds = frame // FPS

    # Get leftover frames after dividing into seconds
    frames = frame % FPS

    # Calculate hours, minutes, seconds
    hours = total_seconds // 3600
    minutes = (total_seconds % 3600) // 60
    seconds = total_seconds % 60

    # Format as HH:MM:SS:FF
    timecode = f"{hours:02}:{minutes:02}:{seconds:02}:{frames:02}"
    return timecode

# Set up argparse
parser = argparse.ArgumentParser(description="Convert frame number(s) to timecode at 24fps")
parser.add_argument(
    "frames",
    type=int,
    nargs="*",
    default=[67, 6767, 676767],
    help="Frame number(s) to convert (defaults to 67 6767 676767)",
)
args = parser.parse_args()

print(f"FPS : {FPS}")
for frame in args.frames:
    print(f"Frame {frame:>8} -> {frame_to_timecode(frame)}")