from datetime import UTC, datetime, timedelta

import pytest

from app.db.models import Analysis, Face
from app.services import analyzer
from tests.samples import face_picture, make_video, plain_picture


def upload(account, data, name="photo.jpg", permission="true"):
    files = {"file": (name, data)}
    return account.post("/analyses", files=files, data={"permission": permission})


def analyze(account, db, data, name="photo.jpg"):
    response = upload(account, data, name)
    assert response.status_code == 202, response.text
    assert response.json()["status"] == "queued"
    assert analyzer.process_next(db)
    return account.get(f"/analyses/{response.json()['id']}").json()


def test_photo(user, admin, db):
    result = analyze(user, db, face_picture())
    assert result["status"] == "completed" and result["kind"] == "image"
    assert result["verdict"] in ("likely_fake", "uncertain", "likely_real")
    face = result["faces"][0]
    assert result["probability"] == face["probability"]
    assert all(0 <= v <= 1 for v in face["box"])
    pictures = [f"/analyses/{result['id']}/preview", f"/faces/{face['id']}/crop",
                f"/faces/{face['id']}/heatmap"]  # fmt: skip
    for path in pictures:
        assert user.get(path).content.startswith(b"\xff\xd8")
        # nobody else can see the pictures, not even an administrator
        assert admin.get(path).status_code == 404
    assert admin.get(f"/analyses/{result['id']}").status_code == 404
    # the original file is gone
    assert db.get(Analysis, result["id"]).upload is None
    titles = [n["title"] for n in user.get("/notifications").json()["items"]]
    assert len(titles) == 1


def test_video(user, db):
    result = analyze(user, db, make_video(), "clip.mp4")
    assert result["kind"] == "video" and result["frames_checked"] == 9
    assert len({face["seconds"] for face in result["faces"]}) == 9
    assert result["duration_seconds"] == pytest.approx(1, abs=0.2)


def test_video_score_is_the_average_of_the_worst_scene():
    faces = [Face(scene=0, seconds=0, probability=0.9), Face(scene=0, seconds=0, probability=0.2),
             Face(scene=0, seconds=1, probability=0.1)]  # fmt: skip
    assert analyzer.combine(faces) == pytest.approx(0.5)
    faces += [Face(scene=1, seconds=2, probability=0.8), Face(scene=1, seconds=3, probability=0.9)]
    assert analyzer.combine(faces) == pytest.approx(0.85)


def test_photo_without_face(user, db):
    result = analyze(user, db, plain_picture())
    assert result["verdict"] == "no_face" and result["probability"] is None
    feedback = user.put(f"/analyses/{result['id']}/feedback", json={"feedback": "wrong"})
    assert feedback.status_code == 400


def test_wrong_uploads(user, db):
    assert upload(user, face_picture(), permission="false").status_code == 400
    assert upload(user, b"hello world, no picture").status_code == 400
    result = analyze(user, db, b"\xff\xd8\xff broken")
    assert result["status"] == "failed" and "damaged" in result["error"]


def test_file_size_limit(user, monkeypatch):
    from app.core.config import get_settings

    monkeypatch.setattr(get_settings(), "max_image_bytes", 1000)
    response = upload(user, face_picture())
    assert response.status_code == 400
    assert "smaller than" in response.json()["error"]["message"]


def test_feedback_filters_and_delete(user, admin, db):
    first = analyze(user, db, face_picture(), "a.jpg")
    analyze(user, db, plain_picture(), "b.jpg")
    path = f"/analyses/{first['id']}"
    assert admin.put(f"{path}/feedback", json={"feedback": "wrong"}).status_code == 404
    saved = user.put(f"{path}/feedback", json={"feedback": "wrong", "note": "It is me"})
    assert saved.json()["feedback"] == "wrong"
    assert user.get("/analyses", params={"verdict": "no_face"}).json()["total"] == 1
    assert user.get("/analyses", params={"q": "a.jp"}).json()["total"] == 1
    assert user.get("/analyses", params={"kind": "video"}).json()["total"] == 0
    assert len(user.get("/analyses/export.csv").text.strip().splitlines()) == 3
    dashboard = user.get("/dashboard").json()
    assert dashboard["total"] == 2 and dashboard["per_day"][-1]["count"] == 2
    overview = admin.get("/admin/overview").json()
    assert overview["feedback"] == {"wrong": 1}
    assert user.get("/admin/overview").status_code == 403
    assert user.delete(path).status_code == 204
    assert user.get(path).status_code == 404
    assert db.query(Face).count() == 0


def test_old_uploads_are_deleted(user, db):
    upload(user, face_picture())
    upload(user, face_picture())
    old = db.query(Analysis).first()
    old.created_at = datetime.now(UTC) - timedelta(days=31)
    db.commit()
    assert analyzer.delete_old(db) == 1
    assert db.query(Analysis).count() == 1


def test_model_card(user):
    card = user.get("/model-card").json()
    assert card["test"]["pictures"] > 1000
    assert set(card["by_kind"]) == set(card["first_step"])
