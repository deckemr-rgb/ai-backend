"""Import the three public consultation vocabularies without merging code editions."""

import csv
import hashlib
import json
import sqlite3
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from openpyxl import load_workbook  # type: ignore[import-untyped]

ROOT = Path(__file__).resolve().parents[2] / ".local"
FILES = {
    "who2019.zip": (
        "https://icdcdn.who.int/icd10/meta/icd102019enMeta.zip",
        "a9fa787fa79076e199e46ca645bbc076449853e93e62cd3b2050b96dc96bbc1d",
    ),
    "satusehat.xlsx": (
        "https://docs.google.com/spreadsheets/d/1uw9aEzM61rsp7PVt7dRHt2eATg64qQB_/edit",
        "af94244dffa652ba11be26b9843c04989e3bfaaead9d5be5bc0e7ca7fd2c99c5",
    ),
    "fornas.json": (
        "https://e-fornas.kemkes.go.id/api/daftar-obat?type=byname&value=",
        "4c35e8732df7238ec08dab9af5e76589fb1b8f501a28d58558b64e2ff554311b",
    ),
}


def build(directory: Path, output: Path) -> None:
    for file, (_, digest) in FILES.items():
        if hashlib.sha256((directory / file).read_bytes()).hexdigest() != digest:
            raise ValueError(f"Arsip berubah: {file}")
    with TemporaryDirectory(dir=output.parent) as temp:
        pending = Path(temp) / "consult.sqlite"
        db = sqlite3.connect(pending)
        try:
            db.executescript("""
                CREATE TABLE source(file TEXT PRIMARY KEY,url TEXT,sha256 TEXT);
                CREATE TABLE term(file TEXT,code TEXT,title TEXT,alias TEXT,terminal INTEGER,
                                  PRIMARY KEY(file,code));
            """)
            with db:
                db.executemany(
                    "INSERT INTO source VALUES (?,?,?)", [(k, *v) for k, v in FILES.items()]
                )
                with ZipFile(directory / "who2019.zip") as z:
                    data = z.read("icd102019syst_codes.txt").decode("cp1252")
                db.executemany(
                    "INSERT INTO term VALUES ('who2019.zip',?,?,NULL,?)",
                    [
                        (r[6], r[8], r[1] == "T")
                        for r in csv.reader(data.splitlines(), delimiter=";")
                        if r
                    ],
                )
                book = load_workbook(directory / "satusehat.xlsx", read_only=True)
                try:
                    rows = iter(book["ICD9 CM"].values)
                    if next(rows) != ("CODE", "DISPLAY", "VERSION"):
                        raise ValueError("Kolom ICD-9-CM berubah")
                    codes = {}
                    for code, title, edition in rows:
                        if edition != "ICD9CM_2010" or code in codes:
                            raise ValueError("Versi atau kode tindakan tidak valid")
                        codes[code] = title
                    parents = {code[:i].rstrip(".") for code in codes for i in range(1, len(code))}
                    db.executemany(
                        "INSERT INTO term VALUES ('satusehat.xlsx',?,?,NULL,?)",
                        [(k, v, k not in parents) for k, v in codes.items()],
                    )
                finally:
                    book.close()
                drugs = json.loads((directory / "fornas.json").read_bytes())["data"]
                db.executemany(
                    "INSERT INTO term VALUES ('fornas.json',?,?,?,1)",
                    [
                        (r["_id_obat"], r["_nama_obat"], r["_nama_obat_internasional"])
                        for r in drugs
                    ],
                )
        finally:
            db.close()
        pending.replace(output)


if __name__ == "__main__":
    build(ROOT / "consult-sources", ROOT / "consult-vocabulary.sqlite")
