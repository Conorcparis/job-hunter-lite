"""Tracker documents (owner, 27 Oct 2026): documents on any tracked item, notes log, Job / Mission filing.
Runs in a temporary ASX_ROOT, like test_e2e.py: the real database and attachments are never touched.
    python tests/test_tracker_docs.py"""
import base64, json, os, shutil, sys, tempfile, threading, urllib.request
from pathlib import Path

SRC = Path(__file__).resolve().parent.parent
TMP = Path(tempfile.mkdtemp()); os.environ["ASX_ROOT"] = str(TMP); os.environ["OPENROUTER_API_KEY"] = "test"
shutil.copytree(SRC / "skills", TMP / "skills"); os.chdir(TMP); sys.path.insert(0, str(SRC))

from asx import db                                    # noqa: E402
from pipeline import attachments as A, webapp         # noqa: E402
db.init_db()

ok = lambda cond, what: print(("PASS " if cond else "FAIL ") + what) or (cond or sys.exit(1))
ID = "job-1"
db.put_record("job", ID, {"id": ID, "title": "Head of Sales", "company": "Acme", "source": "wttj", "url": "https://acme.example/1"}, "applied")

cv = base64.b64encode(b"%PDF-1.4 my cv").decode()
a = A.add({"id": ID, "name": "Jane Doe CV 2026.pdf", "data": cv})
ok(a["kind"] == "cv" and (A.ATT_DIR / ID).exists(), "add(): CV stored, kind detected from the name")
path, name = A.file_path(ID, a["aid"])
ok(path.read_bytes() == b"%PDF-1.4 my cv" and name == "Jane Doe CV 2026.pdf", "file_path(): the same bytes come back")
for bad, why in ((dict(name="x.exe", data=cv), "exe refused"), (dict(name="a.pdf", data=""), "empty refused"),
                 (dict(name="a.pdf", data="!!notbase64"), "bad data refused"), (dict(name="../../evil.pdf", data=cv), "path traversal neutralised")):
    try:
        out = A.add({"id": ID, **bad})
        ok(why == "path traversal neutralised" and "/" not in out["file"] and "\\" not in out["file"], why)
    except Exception:
        ok(why != "path traversal neutralised", why)
try:
    A.add({"id": "nope", "name": "a.pdf", "data": cv}); ok(False, "unknown item refused")
except ValueError:
    ok(True, "unknown item refused")

A.note({"id": ID, "text": "Call booked with the CEO"})
_, j = db.get_record("job", ID)
ok(j["notes_log"][-1]["text"] == "Call booked with the CEO" and len(j["notes_log"]) >= 3, "note(): dated notes accumulate")

srv = webapp.ThreadingHTTPServer(("127.0.0.1", 0), webapp.Handler); port = srv.server_address[1]
threading.Thread(target=srv.serve_forever, daemon=True).start()
def call(path, body=None):
    req = urllib.request.Request(f"http://127.0.0.1:{port}{path}", data=json.dumps(body).encode() if body is not None else None,
                                 headers={"Content-Type": "application/json"}, method="POST" if body is not None else "GET")
    with urllib.request.urlopen(req) as res:
        raw = res.read(); return res.status, (json.loads(raw) if raw and res.headers.get_content_type() == "application/json" else raw)
code, att = call("/api/attach", {"id": ID, "name": "cover.docx", "data": base64.b64encode(b"PK letter").decode(), "kind": "cover_letter"})
ok(code == 200 and att["kind"] == "cover_letter", "POST /api/attach")
code, body = call(f"/api/attachment?id={ID}&aid={att['aid']}")
ok(code == 200 and body == b"PK letter", "GET /api/attachment downloads it")
call("/api/mark", {"id": ID, "status": "applied", "track_as": "mission"})
row = next(h for h in call("/api/history")[1] if h["id"] == ID)
ok(row["track_as"] == "mission" and any(x["name"] == "cover.docx" for x in row["attachments"]) and row["notes_log"], "history carries track_as, documents, notes")
call("/api/attach/remove", {"id": ID, "aid": att["aid"]})
ok(not any(x["name"] == "cover.docx" for x in next(h for h in call("/api/history")[1] if h["id"] == ID)["attachments"]), "POST /api/attach/remove")
code, body = call("/api/master-cv/prompt")
ok(code == 200 and b"MASTER CV BUILDER (BLANK)" in body and b"PART C" in body, "GET /api/master-cv/prompt downloads the blank builder")
try:
    call("/api/track/add", {"title": "x"}); ok(False, "no route for other apps")
except urllib.error.HTTPError as e:
    ok(e.code == 404, "no route for other apps (404)")
srv.shutdown()
print("all tracker document checks passed")
