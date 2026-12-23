"""SQLite online snapshot and non-destructive restoration into an empty directory."""

import argparse
import json
import re
import sqlite3
import tempfile
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

import db as d


def validate(path):
    with sqlite3.connect(path) as conn:
        conn.execute("PRAGMA trusted_schema=OFF")
        if conn.execute("PRAGMA quick_check").fetchone() != ("ok",):
            raise ValueError("数据库校验失败")
        tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        if not {"articles", "raw_items", "settings", "alembic_version"} <= tables:
            raise ValueError("缺少 PulsePress 数据表")


def snapshot():
    if d.engine.dialect.name != "sqlite":
        raise ValueError("自动备份仅支持 SQLite")
    root = d.DATA / "backups"
    root.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=root) as temp:
        db = Path(temp) / "pulse.db"
        source = d.engine.raw_connection()
        try:
            target = sqlite3.connect(db)
            try:
                source.driver_connection.backup(target)
            finally:
                target.close()
        finally:
            source.close()
        validate(db)
        dest = root / ("pulse-" + d.now()[:19].replace(":", "-") + ".zip")
        with ZipFile(Path(temp) / "snapshot.zip", "w", ZIP_DEFLATED) as archive:
            archive.write(db, "pulse.db")
            for img in d.DATA.glob("*.png"):
                if re.fullmatch("[a-f0-9]{32}.png", img.name) and not img.is_symlink():
                    archive.write(img, img.name)
        if dest.exists():
            raise ValueError("本秒已有备份")
        (Path(temp) / "snapshot.zip").rename(dest)
    return dest


def restore(archive, dest):
    dest = Path(dest).resolve()
    if dest.exists():
        raise ValueError("请指定全新目录，禁止覆盖已有数据")
    with tempfile.TemporaryDirectory(dir=dest.parent) as temp:
        with ZipFile(archive) as z:
            if len(set(z.namelist())) != len(z.namelist()) or "pulse.db" not in z.namelist():
                raise ValueError("无效备份")
            if sum(i.file_size for i in z.infolist()) > 4 * 1024**3:
                raise ValueError("备份超过 4 GiB，请分开迁移")
            for entry in z.namelist():
                if not re.fullmatch(r"pulse\.db|[a-f0-9]{32}\.png", entry):
                    raise ValueError("包含未识别的备份内容")
                z.extract(entry, temp)
        validate(Path(temp) / "pulse.db")
        Path(temp).rename(dest)
    return dest


def export():
    target = d.DATA / ("export-" + d.now()[:19].replace(":", "-") + ".json")
    with d.engine.connect() as c, target.open("x", encoding="utf-8") as out:
        json.dump({t.name: d.rows(c, t) for t in d.meta.sorted_tables}, out, ensure_ascii=False)
    return target


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["save", "restore", "export"])
    parser.add_argument("archive", nargs="?")
    parser.add_argument("dest", nargs="?")
    args = parser.parse_args()
    if args.action == "restore":
        if not args.archive or not args.dest:
            parser.error("restore ARCHIVE NEW_DIRECTORY")
        print(restore(args.archive, args.dest))
    else:
        d.init()
        print(snapshot() if args.action == "save" else export())
