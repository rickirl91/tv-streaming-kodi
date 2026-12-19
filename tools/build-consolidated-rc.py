"""Build or verify consolidated GitHub Pages installers, including archived releases."""
import argparse
import hashlib
import io
from html.parser import HTMLParser
from pathlib import Path
from xml.etree import ElementTree
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

ROOT = Path(__file__).resolve().parents[1]
ARCHIVE = ROOT / "archive" / "releases"
STREAM_ASSET = "resources/media/see_all_miami_neutral_v024.png"
SOURCES = ("nextepisode", "streamrow", "homepersonalisation", "nextviewer")


def packages():
    for directory in SOURCES:
        source = ROOT / "src" / directory
        metadata = ElementTree.parse(source / "addon.xml").getroot()
        addon = metadata.get("id")
        path = ROOT / f"{addon}-{metadata.get('version')}-RC.zip"
        archived = ARCHIVE / path.name
        if not path.is_file() and archived.is_file():
            # Repository cleanup moved this exact source version into archive.
            # Verify its original bytes; never regenerate or republish it.
            path = archived
        entries = {f"{addon}/{p.relative_to(source).as_posix()}": p.read_bytes()
                   for p in source.rglob("*") if p.is_file() and "__pycache__" not in p.parts}
        if directory == "streamrow":
            asset = f"{addon}/{STREAM_ASSET}"
            with ZipFile(ARCHIVE / f"{addon}-0.3.1-RC.zip") as old:
                entries[asset] = old.read(asset)
        yield path, entries


def zip_bytes(entries):
    output = io.BytesIO()
    with ZipFile(output, "w") as package:
        for name, data in sorted(entries.items()):
            if name.endswith(".py"):
                compile(data, name, "exec")
            if name.endswith(".xml"):
                ElementTree.fromstring(data)
            info = ZipInfo(name)
            info.external_attr = 0o100644 << 16
            package.writestr(info, data, ZIP_DEFLATED, compresslevel=9)
    return output.getvalue()


class ZipLinks(HTMLParser):
    def __init__(self):
        super().__init__()
        self.url = ""
        self.label = ""
        self.links = []

    def handle_starttag(self, tag, attrs):
        if tag == "a":
            self.url = dict(attrs).get("href", "")
            self.label = ""

    def handle_data(self, data):
        if self.url:
            self.label += data

    def handle_endtag(self, tag):
        if tag == "a":
            if self.url.endswith(".zip"):
                self.links.append((self.url, self.label))
            self.url = ""


def check_links(index):
    parser = ZipLinks()
    parser.feed(index.read_text(encoding="utf-8"))
    files = set()
    for url, label in parser.links:
        target = (index.parent / url).resolve()
        if Path(url).name != label or not target.is_file() or ROOT.resolve() not in target.parents:
            raise SystemExit(f"Invalid ZIP link in {index.name}: {url} ({label})")
        files.add(target)
    return files


def release_paths():
    # Match the downloadable repository layout, including nested zip stores,
    # archive indexes, Markdown guides and checksum-protected repository files.
    paths = {ROOT / n for n in (".nojekyll", "addons.xml", "addons.xml.md5", "index.html")}
    paths.update(ROOT.glob("*.zip"))
    paths.update(ROOT.glob("*.md"))
    for folder in (ROOT / "archive", ROOT / "zips"):
        for suffix in ("*.zip", "*.html", "*.md", "*.txt"):
            paths.update(p for p in folder.rglob(suffix) if p.is_file())
    return paths


def checksum_map(paths):
    return {p.relative_to(ROOT).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in paths}


def read_manifest(manifest):
    rows = {}
    for line in manifest.read_text(encoding="utf-8").splitlines():
        if len(line) < 67 or line[64:66] != "  ":
            raise SystemExit("Malformed checksum manifest")
        digest, name = line[:64], line[66:]
        path = Path(name)
        if (len(digest) != 64 or any(c not in "0123456789abcdef" for c in digest)
                or path.is_absolute() or ".." in path.parts or path.as_posix() != name
                or name in rows):
            raise SystemExit("Invalid or duplicate checksum manifest entry")
        rows[name] = digest
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    installers = []
    for path, entries in packages():
        if not args.check and path.parent != ARCHIVE:
            path.write_bytes(zip_bytes(entries))
        with ZipFile(path) as actual:
            if (actual.testzip() or sorted(actual.namelist()) != sorted(entries)
                    or any(actual.read(name) != data for name, data in entries.items())):
                raise SystemExit(f"ZIP integrity or source parity failed for {path.name}")
            for name, data in entries.items():
                if name.endswith(".py"):
                    compile(data, name, "exec")
                if name.endswith(".xml"):
                    ElementTree.fromstring(data)
        installers.append(path.resolve())
        print(f"Verified {path.name}")

    linked = check_links(ROOT / "index.html")
    for index in (ROOT / "archive" / "index.html", ARCHIVE / "index.html", ROOT / "zips" / "index.html"):
        linked.update(check_links(index))
    if not set(installers).issubset(linked):
        raise SystemExit("A consolidated installer is missing from all download indexes")
    manifest = ROOT / "SHA256SUMS.txt"
    expected = checksum_map(release_paths())
    if args.check:
        recorded = read_manifest(manifest)
        missing = sorted(set(expected) - set(recorded))
        extra = sorted(set(recorded) - set(expected))
        changed = sorted(name for name in set(recorded) & set(expected) if recorded[name] != expected[name])
        if missing or extra or changed:
            raise SystemExit("Checksum manifest differs: missing entries: " + ", ".join(missing)
                             + "; unexpected entries: " + ", ".join(extra)
                             + "; mismatched hashes: " + ", ".join(changed))
    else:
        manifest.write_text("".join(f"{digest}  {name}\n" for name, digest in sorted(expected.items())))


if __name__ == "__main__":
    main()
