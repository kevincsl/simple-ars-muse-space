"""Hosted mode, server side: pictures, exports and a class's files as JSON, for a page whose app reaches the
console only through JSON calls (docs/for-ai-agents.md, "Hosted mode")."""

import base64
import io
import zipfile

from PIL import Image

from test_app import BASE, H, b64, client, data, post  # noqa: F401  (fixtures)


def png(w, h, mode="RGB"):
    out = io.BytesIO()
    Image.new(mode, (w, h), "red").save(out, "PNG")
    return out.getvalue()


def test_set_picture_as_json_and_as_a_thumbnail(client):
    big = png(400, 200)
    stem = post(client, "/api/sets/create", {"title": "Pics", "language": "en"}).json()["stem"]
    path = post(client, "/api/sets/picture", {"stem": stem, "name": "a.png", "data": b64(big)}).json()["path"]
    j = client.get("/api/sets/picture", params={"stem": stem, "path": path, "as": "json"}).json()
    assert j == {"mime": "image/png", "data": b64(big)}
    small = client.get("/api/sets/picture", params={"stem": stem, "path": path, "as": "json", "max_px": 100}).json()
    assert small["mime"] == "image/jpeg"
    assert Image.open(io.BytesIO(base64.b64decode(small["data"]))).size == (100, 50)
    # already small enough: sent as it is
    same = client.get("/api/sets/picture", params={"stem": stem, "path": path, "as": "json", "max_px": 400}).json()
    assert same["data"] == b64(big)
    # the plain form is unchanged
    r = client.get("/api/sets/picture", params={"stem": stem, "path": path})
    assert r.content == big and r.headers["content-type"] == "image/png"
    assert client.get("/api/sets/picture", params={"stem": stem, "path": path, "max_px": 2}).status_code == 400


def test_transparent_thumbnail_stays_png(client):
    stem = post(client, "/api/sets/create", {"title": "Alpha", "language": "en"}).json()["stem"]
    path = post(client, "/api/sets/picture",
                {"stem": stem, "name": "a.png", "data": b64(png(300, 300, "RGBA"))}).json()["path"]
    j = client.get("/api/sets/picture", params={"stem": stem, "path": path, "as": "json", "max_px": 64}).json()
    assert j["mime"] == "image/png"


def test_export_as_json(client):
    stem = post(client, "/api/sets/create", {"title": "Exported", "language": "en"}).json()["stem"]
    plain = client.get("/api/export", params={"stem": stem})
    j = client.get("/api/export", params={"stem": stem, "as": "json"}).json()
    assert j["filename"].endswith((".yaml", ".zip")) and base64.b64decode(j["data"]) == plain.content
    assert j["mime"] == plain.headers["content-type"].split(";")[0]
    r = client.get("/api/export", params={"stem": stem, "as": "json", "max_bytes": 5})
    assert r.status_code == 413 and r.json()["error"] == "too_large" and r.json()["reason"] == "limit"


def test_run_files_report_and_zip(client, data):
    from test_runs import make_run

    runs = data / "runs"
    make_run(runs, "20261201-090000", report=True)
    make_run(runs, "20261202-090000")
    make_run(runs, "20261203-090000", stop=False)
    j = post(client, "/api/runs/file", {"name": "20261201-090000", "what": "report"}).json()
    assert j == {"filename": "ars_report_20261201-090000.pdf", "mime": "application/pdf", "data": b64(b"%PDF")}
    z = post(client, "/api/runs/file", {"name": "20261202-090000", "what": "zip"}).json()
    assert z["filename"] == "results_20261202-090000.zip" and z["mime"] == "application/zip"
    with zipfile.ZipFile(io.BytesIO(base64.b64decode(z["data"]))) as f:
        assert "sessions.csv" in f.namelist() and all(n.endswith(".csv") for n in f.namelist())
    r = post(client, "/api/runs/file", {"name": "20261202-090000", "what": "report"})
    assert r.status_code == 404 and r.json()["error"] == "not_found"
    r = post(client, "/api/runs/file", {"name": "20261203-090000", "what": "zip"})  # no CSV files yet
    assert r.status_code == 404 and r.json()["error"] == "not_found"
    for name in ("20990101-000000", "../x", "20261201-090000/.."):
        r = post(client, "/api/runs/file", {"name": name, "what": "report"})
        assert r.status_code == 404 and r.json()["error"] == "no_run"
    r = post(client, "/api/runs/file", {"name": "20261201-090000", "what": "report", "max_bytes": 2})
    assert r.status_code == 413 and r.json()["error"] == "too_large" and r.json()["vars"] == {"size": "1 KB"}
    r = post(client, "/api/runs/file", {"name": "20261201-090000", "what": "report", "max_bytes": 3 * 1024 * 1024})
    assert r.status_code == 200
    assert post(client, "/api/runs/file", {"name": "20261201-090000", "what": "folder"}).status_code == 400
    assert client.post("/api/runs/file", json={"name": "20261201-090000", "what": "zip"}).status_code == 403


def test_the_limit_is_named_in_mb_or_kb():
    import pytest

    from simple_ars_console.app import ApiError, file_json
    for limit, size in ((20 * 1024 * 1024, "20 MB"), (1536 * 1024, "1.5 MB"), (20 * 1024, "20 KB"), (2, "1 KB")):
        with pytest.raises(ApiError) as e:
            file_json("a.pdf", "application/pdf", b"x" * (limit + 1), limit)
        assert e.value.extra["vars"] == {"size": size}
    assert file_json("a.pdf", "application/pdf", b"x" * 10, None)["data"] == b64(b"x" * 10)
