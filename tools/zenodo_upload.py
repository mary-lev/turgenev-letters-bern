#!/usr/bin/env python3
"""Upload the edition to Zenodo as separate files, as a new version of the existing record.

Usage: ZENODO_TOKEN=... python3 tools/zenodo_upload.py v1.1.0 [--publish]
Without --publish the new version stays a draft, to be checked and published on zenodo.org.
Standard library only. Token scopes: deposit:write (and deposit:actions).
"""
import datetime
import hashlib
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
API = os.environ.get("ZENODO_API", "https://zenodo.org/api")
CONCEPT_ID = "25343275"  # the DOI for all versions
TRIES, WAIT = 5, float(os.environ.get("ZENODO_WAIT", "10"))  # seconds before the second attempt; doubles each time
FILES = [
    "two_turgenev_letters.pdf", "README.md", "letters_ru.md",
    "letter_1860_baur.tei.xml", "letter_1877_ballue.tei.xml", "letters.cmif.xml", "letters.trig", "claims.csv",
    "SLA-Rhyn-10-p-01_1.jpg", "SLA-Rhyn-10-p-01_2.jpg", "SLA-Rhyn-10-p-01_Beilage.jpg",
    "SLA-Rhyn-10-p-02_1.jpg", "SLA-Rhyn-10-p-02_2.jpg",
]


def call(method, url, data=None, content_type="application/json"):
    if isinstance(data, dict):
        data = json.dumps(data).encode()
    req = urllib.request.Request(url, data=data, method=method, headers={
        "Authorization": f"Bearer {os.environ['ZENODO_TOKEN']}", "Content-Type": content_type,
        "User-Agent": "zenodo-upload-script/1.0"})
    for attempt in range(TRIES):
        try:
            with urllib.request.urlopen(req, timeout=120) as resp:
                body = resp.read()
            return json.loads(body) if body else {}
        except urllib.error.HTTPError as err:
            if method == "DELETE" and attempt and err.code == 404:
                return {}  # the attempt that timed out had deleted it
            problem, retry = f"{err.code}\n{err.read().decode(errors='replace')[:2000]}", err.code in (429, 502, 503, 504)
        except (urllib.error.URLError, TimeoutError) as err:
            problem, retry = str(err), True
        if not retry or "/actions/publish" in url or attempt == TRIES - 1:
            raise SystemExit(f"{method} {url} failed: {problem}")
        print("Zenodo did not answer, trying again:", method, url.rsplit("/", 1)[-1], flush=True)
        time.sleep(WAIT * 2 ** attempt)


def main():
    args = [a for a in sys.argv[1:] if a != "--publish"]
    if len(args) != 1 or not os.environ.get("ZENODO_TOKEN"):
        raise SystemExit(__doc__)
    missing = [f for f in FILES if not (ROOT / f).is_file()]
    if missing:
        raise SystemExit(f"Missing files: {missing}")
    metadata = json.loads((ROOT / ".zenodo.json").read_text("utf-8"))
    metadata.update(version=args[0], publication_date=datetime.date.today().isoformat())

    latest = call("GET", f"{API}/records/{CONCEPT_ID}")["id"]
    # An interrupted run leaves a draft of this record; Zenodo refuses a second one, so continue it.
    drafts = [d for d in call("GET", f"{API}/deposit/depositions?status=draft&size=100")
              if str(d.get("conceptrecid")) == CONCEPT_ID and not d.get("submitted")]
    if drafts:
        draft = call("GET", f"{API}/deposit/depositions/{drafts[0]['id']}")
        print("continuing draft", draft["id"], flush=True)
    else:
        parent = call("POST", f"{API}/deposit/depositions/{latest}/actions/newversion")
        draft = call("GET", parent["links"]["latest_draft"])
    if draft.get("submitted"):
        raise SystemExit("Zenodo returned a published record, not a draft; nothing was changed.")
    done = set()
    for f in draft["files"]:  # inherited from the previous version (e.g. the zip) or left by an interrupted run
        name = f.get("filename")
        if name in FILES and f.get("checksum", "").removeprefix("md5:") == hashlib.md5((ROOT / name).read_bytes()).hexdigest():
            done.add(name)
            print("already there", name, flush=True)
        else:
            call("DELETE", f"{API}/deposit/depositions/{draft['id']}/files/{f['id']}")
    for name in FILES:
        if name in done:
            continue
        call("PUT", f"{draft['links']['bucket']}/{urllib.parse.quote(name)}", (ROOT / name).read_bytes(),
             "application/octet-stream")
        print("uploaded", name, flush=True)
    call("PUT", f"{API}/deposit/depositions/{draft['id']}", {"metadata": metadata})
    if "--publish" in sys.argv:
        call("POST", f"{API}/deposit/depositions/{draft['id']}/actions/publish")
        print("Published.")
    else:
        print("Draft ready, not published:", draft["links"].get("html", draft["id"]))


if __name__ == "__main__":
    main()
