"""Classes: an instructor makes codes (typed or generated), a student gives one once and stays in the class."""
import pytest

from fixit.rules import content as content_mod
from api_helpers import Env


@pytest.fixture()
def env(tmp_path):
    return Env(tmp_path, content_mod.get())


def test_CLS1_an_instructor_makes_several_classes_with_typed_or_generated_codes(env):
    i = env.signup("i@x.co", role="instructor")
    mine = i.post("/api/v1/instructor/classes", json={"name": "Section A", "code": "scrum-2026"})
    assert mine.status_code == 201 and mine.json()["code"] == "scrum-2026"
    gen = i.post("/api/v1/instructor/classes", json={"name": "Section B"}).json()
    assert len(gen["code"]) == 6 and gen["code"].isalnum()
    assert i.post("/api/v1/instructor/classes", json={"name": "Dup", "code": "SCRUM-2026"}).status_code == 409      # codes are unique, ignoring case
    assert i.post("/api/v1/instructor/classes", json={"name": "Bad", "code": "a b"}).status_code == 422
    assert len(i.get("/api/v1/instructor/classes").json()["classes"]) == 3                                         # plus the one made at sign-up


def test_CLS2_a_student_gives_the_code_once_and_stays_in_the_class(env):
    i = env.signup("i@x.co", role="instructor")
    code = i.post("/api/v1/instructor/classes", json={"name": "Section A", "code": "Scrum-2026"}).json()
    s = env.signup("s@x.co")
    assert s.get("/api/v1/me").json()["class_name"] is None
    assert s.post("/api/v1/me/class", json={"code": "nope"}).status_code == 422
    assert s.post("/api/v1/me/class", json={"code": "scrum-2026"}).json()["class"]["name"] == "Section A"       # not case sensitive
    s.login("s@x.co")                                                                                             # a new session: nothing is asked again
    assert s.get("/api/v1/me").json()["class_name"] == "Section A"
    d = i.get(f"/api/v1/instructor/classes/{code['id']}").json()
    assert d["students"] == 1 and d["roster"][0]["name"] == "Stu" and d["roster"][0]["status"] == "not started"


def test_CLS3_a_closed_class_takes_nobody_new_and_a_student_can_be_removed(env):
    i = env.signup("i@x.co", role="instructor")
    c = i.post("/api/v1/instructor/classes", json={"name": "A", "code": "ROOM-101"}).json()
    s = env.signup("s@x.co")
    assert s.post("/api/v1/me/class", json={"code": "ROOM-101"}).status_code == 200
    assert i.patch(f"/api/v1/instructor/classes/{c['id']}", json={"active": False}).json()["active"] is False
    late = env.signup("late@x.co")
    assert late.post("/api/v1/me/class", json={"code": "ROOM-101"}).status_code == 422
    sid = i.get(f"/api/v1/instructor/classes/{c['id']}").json()["roster"][0]["id"]
    assert i.delete(f"/api/v1/instructor/classes/{c['id']}/students/{sid}").status_code == 200
    assert s.get("/api/v1/me").json()["class_name"] is None
    new = i.patch(f"/api/v1/instructor/classes/{c['id']}", json={"regenerate": True, "active": True}).json()
    assert new["code"] != "ROOM-101" and len(new["code"]) == 6


def test_CLS4_an_instructor_sees_only_their_own_classes_and_students_cannot_manage(env):
    a = env.signup("a@x.co", role="instructor")
    b = env.signup("b@x.co", role="instructor")
    c = a.post("/api/v1/instructor/classes", json={"name": "A", "code": "ONLY-MINE"}).json()
    assert b.get(f"/api/v1/instructor/classes/{c['id']}").status_code == 403
    assert b.patch(f"/api/v1/instructor/classes/{c['id']}", json={"active": False}).status_code == 403
    s = env.signup("s@x.co")
    assert s.get("/api/v1/instructor/classes").status_code == 403 and s.post("/api/v1/instructor/classes", json={"name": "x"}).status_code == 403
    assert b.post("/api/v1/me/class", json={"code": "ONLY-MINE"}).status_code == 403                               # instructors do not join classes


def test_CLS5_registering_with_a_code_joins_and_the_csv_is_safe(env):
    i = env.signup("i@x.co", role="instructor")
    c = i.post("/api/v1/instructor/classes", json={"name": "A", "code": "JOIN-ME"}).json()
    s = env.signup("s@x.co", cohort_code="join-me", name="=cmd()")
    assert s.get("/api/v1/me").json()["class_name"] == "A"
    csv = i.get(f"/api/v1/instructor/classes/{c['id']}/export.csv")
    assert csv.status_code == 200 and '"\'=cmd()"' in csv.text
