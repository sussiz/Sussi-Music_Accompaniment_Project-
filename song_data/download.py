"""Step 1. Download the Public Domain Song Anthology MusicXML files and verify them.

Source: https://doi.org/10.18130/V3/C4RD06 (University of Virginia Dataverse, CC0 1.0).
Raw files are never edited. Run again at any time: verified files are not fetched twice.
"""
import hashlib
import json
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

API = "https://dataverse.lib.virginia.edu/api/"
DOI = "doi:10.18130/V3/C4RD06"
RAW = Path(__file__).resolve().parents[1] / "data" / "raw" / "pdsa"


def fetch(url):
    request = urllib.request.Request(url, headers={"User-Agent": "dataset-download"})
    with urllib.request.urlopen(request, timeout=60) as response:
        return response.read()


def download(entry):
    path = RAW / "xml" / entry["filename"]
    if path.exists():
        body = path.read_bytes()
        if hashlib.md5(body).hexdigest() == entry["md5"]:
            return hashlib.sha256(body).hexdigest()
    body = fetch(f"{API}access/datafile/{entry['id']}?format=original")
    if hashlib.md5(body).hexdigest() != entry["md5"]:
        raise ValueError(f"Checksum mismatch: {entry['filename']}")
    path.write_bytes(body)
    return hashlib.sha256(body).hexdigest()


def main():
    (RAW / "xml").mkdir(parents=True, exist_ok=True)
    version = json.loads(fetch(f"{API}datasets/:persistentId/?persistentId={DOI}"))["data"]["latestVersion"]
    if version["license"]["name"] != "CC0 1.0":
        raise ValueError(f"License changed: {version['license']}")
    entries = []
    for item in version["files"]:
        f = item["dataFile"]
        if f["filename"].lower().endswith(".xml"):
            if Path(f["filename"]).name != f["filename"]:
                raise ValueError(f"Unsafe file name: {f['filename']}")
            entries.append({"id": f["id"], "filename": f["filename"], "md5": f["md5"]})
    entries.sort(key=lambda e: e["id"])
    with ThreadPoolExecutor(6) as pool:
        for entry, sha in zip(entries, pool.map(download, entries)):
            entry["sha256"] = sha
    manifest = {"source": f"https://doi.org/{DOI[4:]}", "license": version["license"],
                "version": f"{version['versionNumber']}.{version['versionMinorNumber']}", "files": entries}
    (RAW / "manifest.json").write_text(json.dumps(manifest, indent=1, ensure_ascii=False), encoding="utf-8")
    print(f"{len(entries)} files verified")


if __name__ == "__main__":
    main()
