"""Classes (cohorts): an instructor makes as many as they like, each with a class code they type or have generated.
A student gives the code once; the class is stored on the account, so it is never asked for again."""
from __future__ import annotations

import re
import secrets

from fastapi import Depends, Request
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel, Field
from sqlalchemy import func, select

from ..rules import reducer

ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"   # no 0/O/1/I: codes get read aloud and copied by hand
CODE_RE = re.compile(r"^[A-Za-z0-9-]{4,20}$")


class ClassIn(BaseModel):
    name: str = Field(min_length=1, max_length=60)
    code: str | None = Field(default=None, max_length=20)


class ClassPatch(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=60)
    code: str | None = Field(default=None, max_length=20)
    regenerate: bool = False
    active: bool | None = None


class JoinIn(BaseModel):
    code: str = Field(min_length=1, max_length=24)


def csv_cell(v) -> str:
    s = "" if v is None else str(v)
    if s[:1] in ("=", "+", "-", "@"):
        s = "'" + s   # a cell never starts a spreadsheet formula
    return '"' + s.replace('"', '""') + '"'


def register(app, *, instructor, current, ApiError, DbSession, db_dep, M, get_cached, content, rate, iphash, now):
    def find_by_code(db, code: str):
        return db.scalar(select(M.Cohort).where(func.lower(M.Cohort.join_code) == code.strip().lower()))

    def fresh_code(db) -> str:
        for _ in range(50):
            code = "".join(secrets.choice(ALPHABET) for _ in range(6))
            if not find_by_code(db, code):
                return code
        raise ApiError(500, "CODE_FAILED", "could not make a free class code")

    def mine(db, user, class_id):
        co = db.get(M.Cohort, class_id)
        if not co or co.instructor_id != user.id:
            raise ApiError(403, "FORBIDDEN", "not your class")
        return co

    def check_code(db, code: str, own=None):
        if not CODE_RE.match(code):
            raise ApiError(422, "VALIDATION_ERROR", "a class code is 4 to 20 letters, digits or dashes")
        other = find_by_code(db, code)
        if other and other is not own:
            raise ApiError(409, "CODE_TAKEN", "that class code is already used: pick another one")

    def roster(db, co):
        """One row per student with the progress of their real runs (the tutorial practice Sprint does not count)."""
        rows = []
        for stu in db.scalars(select(M.User).where(M.User.cohort_id == co.id, M.User.role == "student").order_by(M.User.id)):
            runs = []
            for r in db.scalars(select(M.Run).where(M.Run.user_id == stu.id).order_by(M.Run.id)):
                s = get_cached(db, r)["state"]
                if not (s.get("x") or {}).get("tutorial"):
                    runs.append((r, s))
            last = runs[-1] if runs else None
            wins = sum(1 for r, _ in runs if r.ending and r.ending.startswith("win"))
            rows.append({"id": stu.id, "name": stu.display_name, "locked": bool(stu.locked_at), "runs": len(runs), "wins": wins,
                         "status": "not started" if not last else ("playing" if last[0].status == "active" else last[0].ending or last[0].status),
                         "sprint": last[1].get("sprint") if last and last[0].status == "active" else None,
                         "process_score": round(reducer.process_score(last[1], content), 1) if last else None,
                         "rating": round(last[1]["meters"].get("rating", 0), 1) if last else None,
                         "last_run_id": last[0].id if last else None})
        return sorted(rows, key=lambda r: r["name"].lower())   # names are encrypted in the database, so sort here

    def summary(db, co):
        rows = roster(db, co)
        scores = [r["process_score"] for r in rows if r["process_score"] is not None]
        return {"id": co.id, "name": co.name, "code": co.join_code, "active": bool(co.active), "created_at": co.created_at,
                "students": len(rows), "started": sum(1 for r in rows if r["runs"]), "completed": sum(1 for r in rows if r["wins"]),
                "avg_process": round(sum(scores) / len(scores), 1) if scores else None}, rows

    @app.get("/api/v1/instructor/classes")
    def list_classes(user=Depends(instructor), db: DbSession = Depends(db_dep)):
        cos = db.scalars(select(M.Cohort).where(M.Cohort.instructor_id == user.id).order_by(M.Cohort.id)).all()
        return {"classes": [summary(db, c)[0] for c in cos]}

    @app.post("/api/v1/instructor/classes", status_code=201)
    def create_class(body: ClassIn, user=Depends(instructor), db: DbSession = Depends(db_dep)):
        code = (body.code or "").strip()
        if code:
            check_code(db, code)
        co = M.Cohort(name=body.name.strip(), join_code=code or fresh_code(db), instructor_id=user.id, active=1, created_at=now())
        db.add(co)
        db.commit()
        return summary(db, co)[0]

    @app.get("/api/v1/instructor/classes/{class_id}")
    def class_detail(class_id: int, user=Depends(instructor), db: DbSession = Depends(db_dep)):
        head, rows = summary(db, mine(db, user, class_id))
        return {**head, "roster": rows}

    @app.patch("/api/v1/instructor/classes/{class_id}")
    def edit_class(class_id: int, body: ClassPatch, user=Depends(instructor), db: DbSession = Depends(db_dep)):
        co = mine(db, user, class_id)
        if body.name is not None:
            co.name = body.name.strip()
        if body.active is not None:
            co.active = 1 if body.active else 0
        if body.regenerate:
            co.join_code = fresh_code(db)
        elif body.code is not None and body.code.strip().lower() != co.join_code.lower():
            check_code(db, body.code.strip(), co)
            co.join_code = body.code.strip()
        db.commit()
        return summary(db, co)[0]

    @app.delete("/api/v1/instructor/classes/{class_id}/students/{student_id}")
    def remove_student(class_id: int, student_id: int, user=Depends(instructor), db: DbSession = Depends(db_dep)):
        co = mine(db, user, class_id)
        stu = db.get(M.User, student_id)
        if not stu or stu.cohort_id != co.id or stu.role != "student":
            raise ApiError(404, "NOT_FOUND", "no such student in this class")
        stu.cohort_id = None
        db.commit()
        return {"removed": True}

    @app.get("/api/v1/instructor/classes/{class_id}/export.csv")
    def export_class(class_id: int, user=Depends(instructor), db: DbSession = Depends(db_dep)):
        head, rows = summary(db, mine(db, user, class_id))
        cols = ("name", "status", "runs", "wins", "sprint", "process_score", "rating")
        body = "\n".join([",".join(cols)] + [",".join(csv_cell(r[c]) for c in cols) for r in rows])
        return PlainTextResponse(body, media_type="text/csv", headers={"Content-Disposition": f'attachment; filename="class-{head["code"]}.csv"'})

    # ---- the student's side: give the code once, it stays on the account
    @app.post("/api/v1/me/class")
    def join_class(body: JoinIn, request: Request, user=Depends(current), db: DbSession = Depends(db_dep)):
        rate("join:" + iphash(request), 10, now())
        if user.role != "student":
            raise ApiError(403, "FORBIDDEN", "only students join a class")
        co = find_by_code(db, body.code)
        if not co or not co.active:
            raise ApiError(422, "VALIDATION_ERROR", "that class code was not found or is closed")
        db.get(M.User, user.id).cohort_id = co.id
        db.commit()
        return {"class": {"id": co.id, "name": co.name}}

    @app.delete("/api/v1/me/class")
    def leave_class(user=Depends(current), db: DbSession = Depends(db_dep)):
        db.get(M.User, user.id).cohort_id = None
        db.commit()
        return {"class": None}

    return find_by_code
