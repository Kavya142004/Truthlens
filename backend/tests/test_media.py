import hashlib
import io

import cv2
import numpy as np
import pytest
from PIL import Image

from app.ml.detector import draw_heatmap, get_verdict, load_model_card, predict
from app.ml.faces import crop_face, find_faces
from app.services.media import MediaError, detect_kind, open_image, open_video
from tests.samples import face_picture, make_video, plain_picture, sign_picture, write_video


def test_kind_comes_from_the_content():
    assert detect_kind(face_picture()) == "image"
    assert detect_kind(make_video()) == "video"
    assert detect_kind(b"%PDF-1.7 ....") is None
    assert detect_kind(b"") is None


def test_face_detection():
    picture = cv2.imdecode(np.frombuffer(face_picture(), np.uint8), 1)
    faces = find_faces(picture)
    assert len(faces) == 1
    crop, place = crop_face(picture, faces[0]["box"])
    assert crop.shape[0] == crop.shape[1] == place[2]
    assert find_faces(np.zeros((300, 200, 3), np.uint8)) == []


def test_model_returns_probability_and_map():
    picture = cv2.imdecode(np.frombuffer(face_picture(), np.uint8), 1)
    probabilities, maps = predict([picture, picture])
    assert probabilities.shape == (2,) and maps.shape[0] == 2 and maps.ndim == 3
    assert 0 <= probabilities[0] <= 1
    assert probabilities[0] == pytest.approx(probabilities[1], abs=1e-3)
    assert draw_heatmap(picture, maps[0]).shape == picture.shape


def test_verdict_limits():
    limits = load_model_card()["limits"]
    assert get_verdict(limits["fake"]) == "likely_fake"
    assert get_verdict(limits["real"]) == "likely_real"
    assert get_verdict((limits["fake"] + limits["real"]) / 2) == "uncertain"


def test_damaged_files():
    with pytest.raises(MediaError):
        open_image(b"\xff\xd8\xff broken")
    with pytest.raises(MediaError):
        open_video(b"\x00\x00\x00\x18ftypmp42 broken")


def test_too_many_pixels(monkeypatch):
    monkeypatch.setattr("app.services.media.MAX_PIXELS", 100)
    with pytest.raises(MediaError, match="megapixels"):
        open_image(plain_picture())


def test_file_info_finds_ai_tools():
    from PIL.PngImagePlugin import PngInfo

    text = PngInfo()
    text.add_text("parameters", "portrait photo, Steps: 20, Sampler: Euler")
    output = io.BytesIO()
    Image.new("RGB", (50, 50)).save(output, "PNG", pnginfo=text)
    info = open_image(output.getvalue()).info
    assert any(item["name"] == "Generator" and item["warning"] for item in info)
    assert not any(item["warning"] for item in open_image(plain_picture()).info)


def test_video_frames():
    media = open_video(make_video(seconds=2))
    assert len(media.frames) == 19  # not the last picture
    assert media.duration == pytest.approx(2, abs=0.2)
    assert {scene for _, _, scene in media.frames} == {0}


def test_video_is_divided_into_scenes():
    face = cv2.resize(cv2.imdecode(np.frombuffer(face_picture(), np.uint8), 1), (320, 320))
    media = open_video(write_video([face] * 30 + [255 - face] * 10 + [face] * 30, fps=10))
    scenes = [scene for _, _, scene in media.frames]
    assert sorted(set(scenes)) == [0, 1, 2]
    assert scenes.count(1) >= 2 and scenes == sorted(scenes)
    assert all(3 <= seconds < 4 for seconds, _, scene in media.frames if scene == 1)


def credentials(data: bytes) -> dict:
    return {item["name"]: item for item in open_image(data).info}


def test_content_credentials():
    assert "Content Credentials" not in credentials(face_picture())
    signed = sign_picture(face_picture(), "trainedAlgorithmicMedia")
    info = credentials(signed)
    assert info["Content Credentials"]["value"].startswith("Signed by TruthLens Test")
    assert info["Generator"]["warning"]
    assert "Generator" not in credentials(sign_picture(face_picture(), "digitalCapture"))

    changed = bytearray(signed)
    changed[-2000] ^= 1  # one bit in the picture
    info = credentials(bytes(changed))
    assert info["Content Credentials"] == {
        "name": "Content Credentials",
        "value": "The file was changed after signing",
        "warning": True,
    }


def test_fingerprint():
    assert (
        credentials(face_picture())["SHA-256"]["value"]
        == hashlib.sha256(face_picture()).hexdigest()
    )
