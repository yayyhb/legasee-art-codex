"""Build the scoped legasee-portable/1 ZIP in memory inside the trusted reader."""
from datetime import datetime, timezone
import hashlib
import html
from io import BytesIO
import json
from pathlib import Path
import sys
import uuid
from zipfile import ZipFile, ZIP_DEFLATED


ROOT = Path(__file__).resolve().parents[1]
LABELS = {
    "de": ("Eigene Texterinnerungen", "Ungefähres Jahr", "Jahr unbekannt", "Vom exportierenden Konto verfasst",
           "Für diese Auswahl sind keine Texterinnerungen vorhanden.", "Schilderung"),
    "en": ("Self-authored text memories", "Approximate year", "Year unknown", "Written by the exporting account",
           "This selection contains no text memories.", "Recollection"),
}
README = """legasee-portable/1

Entpacke die ZIP-Datei und öffne viewer/index.html. Die Leseansicht funktioniert offline.
Diese Kopie enthält die freigegebenen eigenen Texterinnerungen des gewählten Archivs.
Wer die Datei besitzt, kann die Texte lesen. Ein späterer Rechteentzug erreicht diese Kopie nicht.
Mit einer lokalen legasee.art-Installation kannst du die ZIP-Datei prüfen und beide Leseseiten neu erstellen.
Führe im Projektordner "python -B tools/read_text_archive.py DATEI.zip --viewer NEUER_ORDNER" aus.

Extract the ZIP and open viewer/index.html. The viewer works offline.
This copy contains the authorized self-authored text memories in the selected archive.
Anyone holding the file can read the texts. Later revocation cannot recall this copy.
With a local legasee.art checkout you can verify the ZIP and rebuild both viewer pages.
From the project directory run "python -B tools/read_text_archive.py FILE.zip --viewer NEW_DIRECTORY --lang en".

Mit der separat gespeicherten Prüfsumme kann auch der gesamte Download geprüft werden.
Ergänze dazu --checksum legasee-texts.zip.sha256.
To check the complete download against its separately saved checksum, add --checksum legasee-texts.zip.sha256.
"""


def json_bytes(value):
    return (json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False)+"\n").encode("utf-8")


def digest(blob):
    return hashlib.sha256(blob).hexdigest()


def viewer(title, items, lang, other_path):
    heading, approximate, unknown, author, empty, claim = LABELS[lang]
    other = "en" if lang == "de" else "de"
    articles = []
    for item in items:
        when = approximate+" "+item["occurredStart"][:4] if item["datePrecision"] == "year" else unknown
        prompt = item.get("questionPrompt")
        question = f'<p class="question">{html.escape(prompt[lang])}</p>' if prompt else ""
        articles.append(f'<article><h2>{html.escape(item["title"])}</h2><p>{when} · {claim} · {author}</p>'
                        f'{question}<p class="body" lang="{item["language"]}">{html.escape(item["body"])}</p></article>')
    content = "\n".join(articles) or f"<p>{empty}</p>"
    return f"""<!doctype html>
<html lang="{lang}"><head><meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{html.escape(title)} — {heading}</title>
<style>body{{max-width:48rem;margin:2rem auto;padding:0 1rem;font:1.1rem/1.6 system-ui,sans-serif;color:#202720;background:#fff}}h1,h2{{line-height:1.25}}article{{border-top:1px solid #777}}main{{overflow-wrap:anywhere}}.body{{white-space:pre-wrap}}</style></head>
<body><main><nav aria-label="Deutsch / English"><a href="{other_path}" hreflang="{other}" lang="{other}">{'English' if other=='en' else 'Deutsch'}</a></nav>
<h1>{html.escape(title)}</h1><p>{heading}</p>{content}</main></body></html>""".encode("utf-8")


def build(title, items, locale):
    if locale not in LABELS or len(items)>256:
        raise ValueError("Invalid selection")
    memories, perspectives, provenance, relationships = [], [], [], []
    for index, item in enumerate(items, 1):
        if item["language"] not in LABELS or item["claimType"]!="recollection":
            raise ValueError("Invalid perspective")
        mid, pid = f"memory-{index}", f"perspective-{index}"
        memories.append(dict(id=mid, archiveId="archive-1", title=item["title"], datePrecision=item["datePrecision"],
                             occurredStart=item["occurredStart"], occurredEnd=item["occurredEnd"]))
        perspectives.append(dict(id=pid, memoryId=mid, authorId="author-1", claimType=item["claimType"],
                                 language=item["language"], body=item["body"]))
        if item.get("questionPrompt") is not None:
            perspectives[-1]["questionPrompt"] = item["questionPrompt"]
        provenance.append(dict(perspectiveId=pid, acquisition="manual_entry", recordedAt=item["recordedAt"],
                               bodySha256=digest(item["body"].encode("utf-8"))))
        relationships.append(dict(source=mid, target=pid, type="has_perspective"))
    authors = [dict(id="author-1", role="exporting_author")] if items else []
    entities, files, payloads = {}, [], {}

    def add(path, blob, role):
        payloads[path] = blob
        files.append(dict(path=path, bytes=len(blob), sha256=digest(blob), role=role))

    for kind, records in (("memories", memories), ("perspectives", perspectives), ("authors", authors),
                          ("provenance", provenance)):
        path=f"data/{kind}.json"
        blob=json_bytes(records)
        add(path,blob,"data")
        entities[kind]=dict(path=path, count=len(records), sha256=digest(blob))
    other = "en" if locale=="de" else "de"
    add("viewer/index.html",viewer(title,items,locale,other+".html"),"viewer")
    add(f"viewer/{other}.html",viewer(title,items,other,"index.html"),"viewer")
    add("README.txt",README.encode("utf-8"),"instructions")
    add("schema/manifest.schema.json",(ROOT/"packages/contracts/portable-text-manifest-v1.schema.json").read_bytes(),"schema")
    checksums="".join(f"{f['sha256']}  {f['path']}\n" for f in files)
    add("checksums.sha256",checksums.encode("ascii"),"checksums")
    manifest=dict(format="legasee-portable", schemaVersion="1", exportId=str(uuid.uuid4()),
                  createdAt=datetime.now(timezone.utc).isoformat().replace("+00:00","Z"),
                  scope=dict(archiveId="archive-1",label=title,selection="self_authored_texts"),
                  locale=locale,timezones=["UTC"],entities=entities,files=files,relationships=relationships,
                  omissions=[dict(category="other_archive_content",reason="outside_selected_scope")],
                  viewer=dict(entryPoint="viewer/index.html",offline=True,playbackFormats=[]),
                  producer=dict(application="legasee.art",version="0.9.0",schemaVersion="1",mediaRecipes=[]),
                  integrity=dict(algorithm="SHA-256",checksums="checksums.sha256"))
    stream=BytesIO()
    with ZipFile(stream,"w",compression=ZIP_DEFLATED) as archive:
        archive.writestr("manifest.json",json_bytes(manifest))
        for path,blob in payloads.items():
            archive.writestr(path,blob)
    return stream.getvalue()


if __name__=="__main__":
    try:
        data=json.loads(sys.stdin.buffer.read(8*1024*1024+1))
        sys.stdout.buffer.write(build(data["title"],data["items"],data["locale"]))
    except Exception:
        sys.exit("Text export unavailable")
