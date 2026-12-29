"""Offline tests for the shipped text ZIP consumer. Uses generated data only."""
from io import BytesIO
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
import warnings
from zipfile import ZIP_DEFLATED, ZipFile

from portable_text import build, digest, json_bytes
from read_text_archive import load_archive, new_output, read_archive
import restore_text_workspace


ITEM = dict(title="Erinnerung <1984>", body="\tErste Zeile & <Text>\n🌱", language="de",
            datePrecision="year", occurredStart="1984-01-01", occurredEnd="1984-12-31",
            claimType="recollection", recordedAt="2026-12-11T12:15:00.010Z")
UNDATED = {**ITEM, "title": "Another memory", "language": "en", "body": "Second.",
           "datePrecision": "unknown", "occurredStart": None, "occurredEnd": None}


def entries(blob):
    with ZipFile(BytesIO(blob)) as archive:
        return {name: archive.read(name) for name in archive.namelist()}


def zip_bytes(files):
    stream = BytesIO()
    with ZipFile(stream, "w", compression=ZIP_DEFLATED) as archive:
        for name, blob in files:
            archive.writestr(name, blob)
    return stream.getvalue()


def update_inventory(files, manifest):
    # Create an internally rehashed package to test checks beyond transport corruption.
    for kind, entity in manifest["entities"].items():
        blob = files[f"data/{kind}.json"]
        entity.update(sha256=digest(blob), count=len(json.loads(blob)))
    sums = "".join(digest(files[row["path"]]) + "  " + row["path"] + "\n"
                   for row in manifest["files"] if row["path"] != "checksums.sha256")
    files["checksums.sha256"] = sums.encode("ascii")
    for row in manifest["files"]:
        blob = files[row["path"]]
        row.update(sha256=digest(blob), bytes=len(blob))
    files["manifest.json"] = json_bytes(manifest)


class OfflineTextTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.package = self.root / "sample.zip"
        self.output = self.root / "pages"
        self.original = build("Synthetic archive", [ITEM, UNDATED], "de")
        self.package.write_bytes(self.original)

    def cli(self, *args):
        return subprocess.run([sys.executable, "-X", "utf8", "-B", Path(__file__).with_name("read_text_archive.py"),
                               self.package, *args], capture_output=True, encoding="utf-8", timeout=15)

    def test_roundtrip_and_existing_destination(self):
        self.assertEqual(self.cli().returncode, 0)
        self.assertEqual(list(self.root.iterdir()), [self.package])
        done = self.cli("--lang", "en", "--viewer", self.output)
        self.assertEqual(done.returncode, 0)
        self.assertIn("Viewer rebuilt", done.stdout)
        original = entries(self.original)
        for name in ("index.html", "en.html"):
            self.assertEqual((self.output/name).read_bytes(), original["viewer/"+name])
        (self.output/"index.html").write_bytes(b"existing")
        self.assertEqual(self.cli("--viewer", self.output).returncode, 1)
        self.assertEqual((self.output/"index.html").read_bytes(), b"existing")
        self.assertEqual(self.package.read_bytes(), self.original)

    def test_separate_download_checksum(self):
        checksum = self.root / "download.sha256"
        line = digest(self.original).encode("ascii") + b"  legasee-texts.zip"
        checksum.write_bytes(line + b"\r\n")
        restored = self.root / "restored"
        result = self.cli("--checksum", checksum, "--restore", restored, "--lang", "en")
        self.assertEqual(result.returncode, 0)
        self.assertIn("ZIP matches the separate checksum.", result.stdout)
        self.assertEqual((restored/"source.zip").read_bytes(), self.original)

        # A second valid package passes its internal checks, but has a different identity.
        self.package.write_bytes(build("Another export", [UNDATED], "en"))
        self.assertEqual(self.cli().returncode, 0)
        for option in ("--restore", "--viewer"):
            result = self.cli(option, self.output, "--checksum", checksum)
            self.assertEqual(result.returncode, 1)
            self.assertIn("ZIP-Prüfsumme", result.stderr)
            self.assertFalse(self.output.exists())
        self.package.write_bytes(self.original)
        for invalid in (b"", line.replace(b"legasee-texts.zip", b"other.zip"), line+b"\n"+line, b"x"*2048):
            checksum.write_bytes(invalid)
            self.assertEqual(self.cli("--checksum", checksum, "--viewer", self.output).returncode, 1)
            self.assertFalse(self.output.exists())
        self.assertEqual(self.cli("--checksum", self.root/"missing").returncode, 1)
        self.package.write_bytes(b"damaged")
        checksum.write_text(digest(b"damaged")+"  legasee-texts.zip\n", encoding="ascii")
        self.assertEqual(self.cli("--checksum", checksum, "--restore", self.output).returncode, 1)
        self.assertFalse(self.output.exists())

    def test_empty_english_and_largest_selection(self):
        self.package.write_bytes(build("Empty", [], "en"))
        self.assertEqual(self.cli("--viewer", self.output).returncode, 0)
        self.assertIn("This selection contains no text memories.", (self.output/"index.html").read_text("utf-8"))
        self.assertTrue((self.output/"de.html").is_file())
        self.package.write_bytes(build("Largest", [{**ITEM, "body": '"' * 2000}] * 256, "de"))
        self.assertEqual(len(read_archive(self.package)[1]), 256)
        full = self.root/"full-size"
        self.assertEqual(self.cli("--restore", full).returncode, 0)
        with closing(sqlite3.connect(full/"archive.sqlite3")) as db:
            self.assertEqual(db.execute("SELECT count(*),sum(length(body)) FROM perspective").fetchone(), (256, 512000))

    def test_verbatim_data_drives_rebuilt_pages(self):
        files = entries(self.original)
        m = json.loads(files["manifest.json"])
        for kind in ("perspectives", "provenance"):
            path = f"data/{kind}.json"
            files[path] = json_bytes(list(reversed(json.loads(files[path]))))
        # Older v1 downloads predate the optional reader instructions.
        files["README.txt"] = b"legasee-portable/1\nExtract the ZIP and open viewer/index.html.\n"
        files["viewer/index.html"] = b"This bundled viewer must never be copied into the rebuilt page."
        update_inventory(files, m)
        self.package.write_bytes(zip_bytes(files.items()))
        self.assertEqual(self.cli("--viewer", self.output).returncode, 0)
        rebuilt = (self.output/"index.html").read_text("utf-8")
        self.assertNotIn("must never be copied", rebuilt)
        self.assertIn("Erste Zeile &amp; &lt;Text&gt;\n🌱", rebuilt)
        self.assertIn("Second.", rebuilt)

    def test_isolated_restore_preserves_source_and_graph(self):
        files = entries(self.original)
        manifest = json.loads(files["manifest.json"])
        for kind in ("perspectives", "provenance"):
            name = f"data/{kind}.json"
            files[name] = json_bytes(list(reversed(json.loads(files[name]))))
        # An imported file can describe authority but can never confer it.
        memories = json.loads(files["data/memories.json"])
        memories[0]["grants"] = [{"role": "owner"}]
        files["data/memories.json"] = json_bytes(memories)
        files["viewer/index.html"] = b"Untrusted bundled viewer"
        update_inventory(files, manifest)
        original = zip_bytes(files.items())
        self.package.write_bytes(original)
        with ThreadPoolExecutor(2) as pool:
            results = list(pool.map(lambda _: self.cli("--restore", self.output), range(2)))
        self.assertEqual(sorted(r.returncode for r in results), [0, 1])
        self.assertIn("Texte lokal wiederhergestellt", next(r.stdout for r in results if r.returncode == 0))
        self.assertEqual((self.output/"source.zip").read_bytes(), original)
        self.assertEqual(self.package.read_bytes(), original)
        with closing(sqlite3.connect(self.output/"archive.sqlite3")) as db:
            self.assertEqual(db.execute("PRAGMA user_version").fetchone(), (2,))
            self.assertEqual(db.execute("PRAGMA integrity_check").fetchall(), [("ok",)])
            self.assertEqual(db.execute("SELECT title,export_id,exported_at,locale,zip_sha256 FROM archive").fetchone(),
                             ("Synthetic archive", manifest["exportId"], manifest["createdAt"], "de", digest(original)))
            self.assertEqual(db.execute("SELECT * FROM source_author").fetchall(), [("author-1", "exporting_author")])
            self.assertEqual({row[0] for row in db.execute("SELECT name FROM sqlite_schema WHERE type='table'")},
                             {"archive", "source_author", "memory", "perspective", "provenance", "answer_question"})
            query = """SELECT m.id,m.title,m.occurred_start,m.occurred_end,p.id,p.language,p.body,p.author_id,
                s.recorded_at,s.body_sha256 FROM memory m JOIN perspective p ON m.id=p.memory_id
                JOIN provenance s ON s.perspective_id=p.id ORDER BY m.position"""
            expected = [(f"memory-{i}", v["title"], v["occurredStart"], v["occurredEnd"], f"perspective-{i}",
                         v["language"], v["body"], "author-1", v["recordedAt"], digest(v["body"].encode()))
                        for i, v in enumerate([ITEM, UNDATED], 1)]
            self.assertEqual(db.execute(query).fetchall(), expected)
        page = (self.output/"viewer/index.html").read_text("utf-8")
        self.assertIn("Erste Zeile &amp; &lt;Text&gt;", page)
        self.assertNotIn("Untrusted bundled viewer", page)
        self.assertNotIn("owner", page)
        if os.name == "nt":
            # Inspect the directory and all published files. Do not print local account identifiers.
            shell = Path(os.environ["SystemRoot"])/"System32/WindowsPowerShell/v1.0/powershell.exe"
            script = """$ErrorActionPreference='Stop'
$root=[Console]::In.ReadToEnd()
$me=[Security.Principal.WindowsIdentity]::GetCurrent().User.Value
$allowed=@($me,'S-1-5-18','S-1-5-32-544','S-1-3-4')
foreach($item in @((Get-Item -LiteralPath $root)) + @(Get-ChildItem -LiteralPath $root -Recurse)) {
  $acl=Get-Acl -LiteralPath $item.FullName
  # Python's Windows 0700 DACL grants OWNER RIGHTS to this object's actual owner.
  if ($acl.GetOwner([Security.Principal.SecurityIdentifier]).Value -ne $me) { exit 1 }
  foreach($ace in $acl.GetAccessRules($true,$true,[Security.Principal.SecurityIdentifier])) {
    if ($ace.AccessControlType -eq 'Allow' -and $ace.IdentityReference.Value -notin $allowed) { exit 1 }
  }
}"""
            check = subprocess.run([shell, "-NoProfile", "-NonInteractive", "-Command", script],
                                   input=str(self.output), capture_output=True, text=True, timeout=15)
            self.assertEqual(check.returncode, 0)
        else:
            self.assertEqual(self.output.stat().st_mode & 0o077, 0)

    def test_question_context_roundtrip(self):
        prompt = {"id": "test-place-v1", "de": "Welcher <Ort>?", "en": "Which <place>?"}
        self.package.write_bytes(build("Synthetic archive", [ITEM, {**UNDATED, "questionPrompt": prompt}], "en"))
        self.assertEqual(self.cli("--restore", self.output).returncode, 0)
        with closing(sqlite3.connect(self.output/"archive.sqlite3")) as db:
            self.assertEqual(db.execute("SELECT * FROM answer_question").fetchall(),
                             [("perspective-2", prompt["id"], prompt["de"], prompt["en"])])
        self.assertIn("Which &lt;place&gt;?", (self.output/"viewer/index.html").read_text("utf-8"))
        self.assertIn("Welcher &lt;Ort&gt;?", (self.output/"viewer/de.html").read_text("utf-8"))

    def test_empty_restore_and_import_failure_cleanup(self):
        archive = load_archive(self.package)
        fault = """CREATE TRIGGER test_failure BEFORE INSERT ON provenance WHEN NEW.perspective_id='perspective-2'
                   BEGIN SELECT RAISE(ABORT,'synthetic failure'); END;"""
        with patch.object(restore_text_workspace, "SCHEMA", restore_text_workspace.SCHEMA + fault):
            with self.assertRaises(sqlite3.IntegrityError), new_output(self.output) as stage:
                restore_text_workspace.restore_workspace(stage, archive)
        self.assertEqual(list(self.root.iterdir()), [self.package])
        self.package.write_bytes(build("Empty", [], "en"))
        done = self.cli("--restore", self.output, "--lang", "en")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("Texts restored locally", done.stdout)
        self.assertTrue((self.output/"viewer/de.html").is_file())
        with closing(sqlite3.connect(self.output/"archive.sqlite3")) as db:
            self.assertEqual(db.execute("SELECT count(*) FROM source_author").fetchone(), (0,))
            self.assertEqual(db.execute("SELECT count(*) FROM memory").fetchone(), (0,))
        self.package.write_bytes(b"Invalid ZIP")
        second = self.root/"second"
        self.assertEqual(self.cli("--restore", second).returncode, 1)
        self.assertFalse(second.exists())

    def test_invalid_packages_leave_no_viewer(self):
        files = entries(self.original)
        m = json.loads(files["manifest.json"])
        cases = {
            "truncated": self.original[:60],
            "unlisted": zip_bytes([*files.items(), ("other.txt", b"unlisted")]),
            "path": zip_bytes((("../notice" if name == "README.txt" else name), blob) for name, blob in files.items()),
            "wrong digest": zip_bytes({**files, "README.txt": b"changed"}.items()),
            "wrong count": zip_bytes({**files, "manifest.json": json_bytes({**m, "entities": {
                **m["entities"], "authors": {**m["entities"]["authors"], "count": 0}}})}.items()),
            "unknown version": zip_bytes({**files, "manifest.json": json_bytes({**m, "schemaVersion": "2"})}.items()),
            "oversize": zip_bytes({**files, "README.txt": b"x" * (5*1024*1024+1)}.items()),
            "duplicate JSON key": zip_bytes({**files, "manifest.json": files["manifest.json"].replace(
                b'"locale":', b'"locale": "de", "locale":')}.items()),
        }
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", UserWarning)
            cases["duplicate entry"] = zip_bytes([(name if name != "README.txt" else "manifest.json", blob)
                                                   for name, blob in files.items()])
        for kind, field, value in (("perspectives", "body", "changed source"), ("perspectives", "authorId", "other"),
                                   ("perspectives", "questionPrompt", {"id":"unknown","en":"Incomplete?"}),
                                   ("perspectives", "memoryId", "memory-2"), ("provenance", "perspectiveId", "absent"),
                                   ("memories", "occurredEnd", "1985-12-31")):
            modified = files.copy()
            name = f"data/{kind}.json"
            rows = json.loads(modified[name])
            rows[0][field] = value
            modified[name] = json_bytes(rows)
            update_inventory(modified, json.loads(files["manifest.json"]))
            cases[field] = zip_bytes(modified.items())
        for name, blob in cases.items():
            with self.subTest(case=name):
                self.package.write_bytes(blob)
                result = self.cli("--lang", "en", "--viewer", self.output)
                self.assertEqual(result.returncode, 1)
                self.assertEqual(result.stderr.strip(), "Text archive missing, damaged or unsupported.")
                self.assertFalse(self.output.exists())
                self.assertEqual(self.package.read_bytes(), blob)


def offline_browser():
    from run_private_archive import binary
    with TemporaryDirectory() as temp:
        directory = Path(temp)
        item = {**ITEM, "title": "Sommer <1984>", "body": "Ein synthetischer Text.",
                "questionPrompt": {"id":"everyday-music-v1","de":"Welche Musik erinnert dich an einen bestimmten Moment?",
                                   "en":"What music reminds you of a particular moment?"}}
        (directory/"browser.zip").write_bytes(build("Synthetic archive", [item], "de"))
        subprocess.run([sys.executable, "-I", "-B", Path(__file__).with_name("test_text_export.py"), directory],
                       check=True, timeout=60)
        script = Path(__file__).resolve().parents[1]/"services/api/local/offline-text-test.mjs"
        subprocess.run([binary("node-24.23.0"), script, directory], check=True, timeout=120)


if __name__ == "__main__":
    if sys.argv[1:] == ["--browser"]:
        offline_browser()
    else:
        unittest.main()
