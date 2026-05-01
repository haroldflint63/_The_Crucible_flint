"""
Upload a test video to Vimeo using the official PyVimeo SDK.

Usage:
    python src/upload_to_vimeo.py /path/to/video.mp4
"""
import os
import sys

import vimeo

sys.path.insert(0, os.path.dirname(__file__))
from vimeo_credentials import (
    VIMEO_ACCESS_TOKEN,
    VIMEO_CLIENT_ID,
    VIMEO_CLIENT_SECRET,
)


def upload(file_path: str, name: str = "Test Upload", description: str = "") -> str:
    if not os.path.isfile(file_path):
        raise FileNotFoundError(file_path)

    client = vimeo.VimeoClient(
        token=VIMEO_ACCESS_TOKEN,
        key=VIMEO_CLIENT_ID,
        secret=VIMEO_CLIENT_SECRET,
    )

    print(f"Uploading {file_path} ...")
    uri = client.upload(
        file_path,
        data={"name": name, "description": description},
    )
    print(f"Upload complete. Video URI: {uri}")

    response = client.get(uri + "?fields=link").json()
    link = response.get("link")
    print(f"Video link: {link}")
    return link


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python src/upload_to_vimeo.py /path/to/video.mp4")
        sys.exit(1)
    upload(sys.argv[1])
