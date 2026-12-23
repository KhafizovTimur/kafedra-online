import argparse
import json
import shutil
from collections import defaultdict
from contextlib import closing
from pathlib import Path

from .database import PAGE_SIZE, connect
from .source import ROOT
from .views import LAYOUT, RETAKES, affiliation, default_period, search_view, status_view, teacher_photo, teacher_view


def catalog_data(db, teachers, updated=""):
    subjects = defaultdict(list)
    buildings = defaultdict(set)
    rooms = defaultdict(set)
    days = defaultdict(set)
    room_schedule = defaultdict(lambda: defaultdict(list))
    for row in db.execute("SELECT teacher_id, MIN(subject) FROM lessons GROUP BY teacher_id, subject_key ORDER BY subject_key"):
        subjects[row[0]].append(row[1])
    for row in db.execute("SELECT DISTINCT teacher_id, building FROM lessons WHERE building <> '' ORDER BY building"):
        buildings[row[0]].add(row[1])
    teacher_names = {teacher["id"]: teacher["name"] for teacher in teachers}
    for row in db.execute("""SELECT DISTINCT teacher_id, day, starts, ends, room, building, subject
        FROM lessons WHERE room <> '' ORDER BY building, room, day, starts"""):
        room = f"{row['building']} · Каб. {row['room']}" if row["building"] else f"Каб. {row['room']}"
        rooms[row["teacher_id"]].add(room)
        days[row["teacher_id"]].add(str(row["day"]))
        room_schedule[room][str(row["day"])].append({
            "teacherId": row["teacher_id"], "teacher": teacher_names.get(row["teacher_id"], ""),
            "subject": row["subject"], "from": row["starts"], "until": row["ends"]})
    records = []
    for teacher in teachers:
        teacher_id = teacher["id"]
        entry = {"id": teacher_id, "name": teacher["name"], "affiliation": affiliation(teacher),
                 "department": teacher["department"], "institute": teacher["institute"],
                 "subjects": subjects[teacher_id], "buildings": sorted(buildings[teacher_id]),
                 "rooms": sorted(rooms[teacher_id]), "days": sorted(days[teacher_id])}
        photo = teacher_photo(teacher)
        if photo:
            entry["photo"] = photo["photo"]
            entry["photoSource"] = photo["source"]
        retakes = RETAKES["teachers"].get(str(teacher_id), {})
        if retakes.get("name") == teacher["name"]:
            entry["sessions"] = [
                {key: row[key] for key in ("date", "weekday", "from", "until", "parity", "time", "place", "note", "subject") if key in row}
                for row in [*retakes["weekly"], *retakes["commissions"]]
            ]
        records.append(entry)
    return {"updated": updated, "pageSize": PAGE_SIZE, "teachers": records,
            "roomSchedule": {room: dict(day_rows) for room, day_rows in room_schedule.items()}}


def public_documents(teachers):
    """Only public links and events already present on public teacher cards."""
    data = json.loads((ROOT / "data/document-links.json").read_text(encoding="utf-8"))
    refs = {item["ref"]: item for item in data["items"] if "ref" in item}
    for teacher in teachers:
        record = RETAKES["teachers"].get(str(teacher["id"]))
        if not record or record["name"] != teacher["name"]:
            continue
        for event in record["weekly"] + record["commissions"]:
            for source in event["sources"]:
                item = refs.get(source["document"])
                if item is None:
                    continue
                entry = {key: event[key] for key in ("weekday", "parity", "from", "until",
                         "date", "time", "place", "subject", "groups") if key in event}
                entry.update(teacher=teacher["name"], page=source["page"])
                item.setdefault("events", []).append(entry)
    return data


def export(destination):
    with closing(connect()) as db, db:
        db.execute("BEGIN")
        teachers = db.execute("SELECT * FROM teachers ORDER BY name_key, id").fetchall()
        duplicate = db.execute("""
            SELECT name_key, institute, COUNT(*) AS amount
            FROM teachers
            WHERE name_key <> '' AND institute <> ''
            GROUP BY name_key, institute
            HAVING COUNT(*) > 1
        """).fetchone()
        if duplicate:
            raise ValueError("В базе остались дубли ФИО внутри одного института")
        updated = db.execute("SELECT value FROM metadata WHERE key = 'downloaded_at'").fetchone()[0]
        rows = db.execute("SELECT * FROM lessons ORDER BY teacher_id, period, day, starts, ends, subject_key, kind_key, place_key")
        schedules = defaultdict(lambda: defaultdict(list))
        weeks = set()
        for row in rows:
            schedules[row["teacher_id"]][row["period"]].append(row)
            if row["date"]:
                weeks.add(row["period"])

        catalog = catalog_data(db, teachers, updated)

    if not teachers or not schedules:
        raise ValueError("Сначала загрузите расписание в базу")

    destination.mkdir(parents=True)
    web = ROOT / "web"
    shutil.copytree(web / "assets", destination / "assets")
    shutil.copyfile(web / "pages.js", destination / "pages.js")
    (destination / "index.html").write_text(search_view("", "name", [], {}, 0, 1, 1, static=True, updated=updated), encoding="utf-8")
    (destination / "catalog.json").write_text(json.dumps(catalog, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    # No private files, original scans or OCR dumps in the Pages export.
    documents = destination / "documents"
    documents.mkdir()
    content = (web / "documents.html").read_text(encoding="utf-8-sig")
    page = LAYOUT.substitute(root="../", title="Документы", source="https://timetable.tyuiu.ru/",
        library='<a class="doc-link" href="../">К расписанию</a>',
        content=content, script='<link rel="stylesheet" href="../assets/documents.css">'
                               '<script defer src="../assets/documents.js"></script>')
    (documents / "index.html").write_text(page, encoding="utf-8")
    (documents / "index.json").write_text(json.dumps(public_documents(teachers),
        ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    status = destination / "status"
    status.mkdir()
    (status / "index.html").write_text(status_view(
        len(teachers), sum(bool(teacher_photo(teacher)) for teacher in teachers), updated), encoding="utf-8")
    weeks = sorted(weeks)
    for teacher in teachers:
        periods = schedules[teacher["id"]]
        initial = default_period(set(periods) or set(weeks))
        path = destination / "teacher" / str(teacher["id"]) / "index.html"
        path.parent.mkdir(parents=True)
        html = teacher_view(teacher, periods.get(initial, []), weeks, initial, "", "name", 1, updated, static_schedules=periods)
        path.write_text(html, encoding="utf-8")
    print(f"GitHub Pages: {len(teachers)} teacher cards exported to {destination}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Экспорт расписания для GitHub Pages")
    parser.add_argument("destination", type=Path, help="Путь к новой папке для статических файлов")
    export(parser.parse_args().destination)
