"""Opens uploaded photos and videos safely and reads what the file says about itself."""

import hashlib
import io
import json
import tempfile
from dataclasses import dataclass, field

import c2pa
import cv2
import numpy as np
from PIL import ExifTags, Image, ImageOps

MAX_PIXELS = 40_000_000
MAX_SIDE = 1600
VIDEO_FRAMES = 24
CUT = 0.6  # two pictures of one scene have more similar colors than this
MAX_VIDEO_SECONDS = 180
IMAGE_FORMATS = ("JPEG", "PNG", "WEBP")
# Text that image generators and editors write into the file.
GENERATORS = ("stable diffusion", "midjourney", "dall-e", "comfyui", "firefly", "gemini", "openai")
EDITORS = ("photoshop", "gimp", "lightroom", "snapseed", "facetune", "faceapp", "canva", "pixlr")


class MediaError(Exception):
    """The file cannot be used. The message is shown to the user."""


@dataclass
class Media:
    width: int
    height: int
    # (seconds, picture, scene). A photo has one with 0 seconds and scene 0.
    frames: list[tuple[float, np.ndarray, int]]
    duration: float | None = None
    info: list[dict] = field(default_factory=list)


def detect_kind(data: bytes) -> str | None:
    """Look at the first bytes, because the file name can say anything."""
    if data.startswith((b"\xff\xd8\xff", b"\x89PNG")) or data[8:12] == b"WEBP":
        return "image"
    if data[4:8] == b"ftyp" or data.startswith(b"\x1aE\xdf\xa3") or data[8:12] == b"AVI ":
        return "video"
    return None


def make_smaller(image: np.ndarray, max_side: int = MAX_SIDE) -> np.ndarray:
    scale = max_side / max(image.shape[:2])
    if scale >= 1:
        return image
    return cv2.resize(image, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)


def to_jpeg(image: np.ndarray, quality: int = 88) -> bytes:
    return cv2.imencode(".jpg", image, [cv2.IMWRITE_JPEG_QUALITY, quality])[1].tobytes()


def read_file_info(image: Image.Image) -> list[dict]:
    info = [{"name": "Format", "value": image.format, "warning": False}]
    exif = {ExifTags.TAGS.get(tag, ""): str(value) for tag, value in image.getexif().items()}
    camera = f"{exif.get('Make', '')} {exif.get('Model', '')}".strip()
    if camera:
        info.append({"name": "Camera", "value": camera[:100], "warning": False})
    texts = [exif.get("Software", ""), exif.get("ImageDescription", "")]
    texts += [f"{key} {value}" for key, value in image.info.items() if isinstance(value, str)]
    everything = " ".join(texts).lower()
    # Stable Diffusion tools save the prompt under the name "parameters".
    if "parameters" in image.info or any(name in everything for name in GENERATORS):
        info.append(
            {"name": "Generator", "value": "The file names an AI image tool", "warning": True}
        )
    elif any(name in everything for name in EDITORS):
        info.append(
            {
                "name": "Editor",
                "value": exif.get("Software", "Editing program")[:100],
                "warning": True,
            }
        )
    if not exif:
        info.append(
            {"name": "Camera data", "value": "None (normal for social media)", "warning": False}
        )
    return info


def read_credentials(data: bytes) -> list[dict]:
    """Content Credentials (C2PA): cameras, Photoshop and image generators sign what they did with a file.
    The signature breaks when somebody changes the file later."""
    try:
        reader = c2pa.Reader.try_create(io.BytesIO(data))
        if reader is None:
            return []
        manifest = reader.get_active_manifest() or {}
        state = reader.get_validation_state()
    except c2pa.C2paError:
        return [{"name": "Content Credentials", "value": "Damaged", "warning": True}]
    signer = (manifest.get("signature_info") or {}).get("issuer") or "unknown"
    if state == "Invalid":
        return [
            {
                "name": "Content Credentials",
                "value": "The file was changed after signing",
                "warning": True,
            }
        ]
    # "Valid" means that the file is unchanged, "Trusted" that the signer is also on the official list
    note = "" if state == "Trusted" else " (not on the trust list)"
    info = [
        {
            "name": "Content Credentials",
            "value": f"Signed by {signer}{note}"[:100],
            "warning": False,
        }
    ]
    # The standard has a fixed word for pictures that come from an AI model
    if "trainedalgorithmicmedia" in json.dumps(manifest).lower():
        info.append(
            {"name": "Generator", "value": "The signer says it was made with AI", "warning": True}
        )
    return info


def fingerprint(data: bytes) -> dict:
    """The SHA-256 sum proves later which file was checked, although we delete it."""
    return {"name": "SHA-256", "value": hashlib.sha256(data).hexdigest(), "warning": False}


def open_image(data: bytes) -> Media:
    try:
        with Image.open(io.BytesIO(data), formats=IMAGE_FORMATS) as image:
            if image.width * image.height > MAX_PIXELS:
                raise MediaError("The picture has more than 40 megapixels.")
            info = read_file_info(image)
            rgb = np.asarray(ImageOps.exif_transpose(image).convert("RGB"))
    except MediaError:
        raise
    except Exception as error:
        raise MediaError("The picture is damaged or has an unknown format.") from error
    height, width = rgb.shape[:2]
    bgr = make_smaller(cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR))
    info += [*read_credentials(data), fingerprint(data)]
    return Media(width, height, [(0.0, bgr, 0)], info=info)


def find_scenes(video: cv2.VideoCapture, total: int, fps: float) -> list[tuple[int, int]]:
    """First and last frame of each scene. At a cut the colors change from one moment to the next.
    Looks at about 3 pictures per second."""
    step = max(int(fps / 3), 1, total // 600)
    starts, last = [0], None
    for number in range(total):
        if not video.grab():
            total = number
            break
        if number % step:
            continue  # grab() alone is much faster than read()
        ok, frame = video.retrieve()
        if not ok:
            continue
        small = cv2.cvtColor(
            cv2.resize(frame, (64, 64), interpolation=cv2.INTER_AREA), cv2.COLOR_BGR2HSV
        )
        colors = cv2.calcHist([small], [0, 1, 2], None, [8, 4, 4], [0, 180, 0, 256, 0, 256])
        if last is not None and cv2.compareHist(last, colors, cv2.HISTCMP_CORREL) < CUT:
            starts.append(number)
        last = colors
    return [(a, b - 1) for a, b in zip(starts, [*starts[1:], total], strict=True) if b > a]


def choose_frames(scenes: list[tuple[int, int]]) -> list[tuple[int, int]]:
    """(frame, scene) pairs. A longer scene gets more frames, but each of the longest scenes at least 2."""
    longest = sorted(range(len(scenes)), key=lambda i: scenes[i][0] - scenes[i][1])[
        : VIDEO_FRAMES // 2
    ]
    length = sum(scenes[i][1] - scenes[i][0] + 1 for i in longest)
    chosen = []
    for i in sorted(longest):
        first, last = scenes[i]
        count = max(2, int(VIDEO_FRAMES * (last - first + 1) / length))
        # not exactly at a cut, because pictures there are often mixed
        chosen += [
            (int(n), i) for n in np.unique(np.linspace(first, last, count + 2)[1:-1].astype(int))
        ]
    return chosen


def open_video(data: bytes) -> Media:
    with tempfile.NamedTemporaryFile(suffix=".video") as file:
        file.write(data)
        file.flush()
        video = cv2.VideoCapture(file.name)
        try:
            total = int(video.get(cv2.CAP_PROP_FRAME_COUNT))
            fps = video.get(cv2.CAP_PROP_FPS) or 0
            if not video.isOpened() or total <= 0 or fps <= 0:
                raise MediaError("The video is damaged or has an unknown format.")
            duration = total / fps
            if duration > MAX_VIDEO_SECONDS:
                raise MediaError(f"The video is longer than {MAX_VIDEO_SECONDS // 60} minutes.")
            scenes = find_scenes(video, total, fps)
            frames = []
            for number, scene in choose_frames(scenes):
                video.set(cv2.CAP_PROP_POS_FRAMES, number)
                ok, frame = video.read()
                if ok:
                    frames.append((round(number / fps, 2), make_smaller(frame, 1280), scene))
            if not frames:
                raise MediaError("No picture could be read from the video.")
            width = int(video.get(cv2.CAP_PROP_FRAME_WIDTH))
            height = int(video.get(cv2.CAP_PROP_FRAME_HEIGHT))
        finally:
            video.release()
    info = [
        {"name": "Length", "value": f"{duration:.1f} seconds", "warning": False},
        {"name": "Frames per second", "value": f"{fps:.0f}", "warning": False},
        {"name": "Scenes", "value": str(len(scenes)), "warning": False},
        *read_credentials(data),
        fingerprint(data),
    ]
    return Media(width, height, frames, round(duration, 1), info)
