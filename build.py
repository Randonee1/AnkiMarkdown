"""Build the installable add-on from allowlisted sources and locked pure-Python libraries."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
import tomllib
from importlib.metadata import distribution
from io import BytesIO
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

ROOT = Path(__file__).resolve().parent
SRC = ROOT / "anki_markdown"
MANIFEST = json.loads((SRC / "manifest.json").read_text())
VERSION = MANIFEST["human_version"]
OUT = ROOT / "dist" / f"AnkiMarkdown-{VERSION}.ankiaddon"
FILES = (
    "manifest.json",
    "config.json",
    "config.md",
    "i18n.py",
    "engine.py",
    "links.py",
    "links.js",
    "navigation.py",
    "math_cloze.py",
    "math_cloze.js",
    "math_cloze.css",
    "legacy.js",
    "note_preview.py",
    "tags.py",
    "tags.css",
    "tags.js",
    "clozes.py",
    "content.py",
    "codeblocks.py",
    "templates.py",
    "native.py",
    "native.js",
    "look.js",
    "format.js",
    "source.js",
    "native.css",
    "card.css",
    "code.css",
    "card.js",
    "base.css",
    "examples.py",
)
# Anki 26.11 already imports bs4. Keep other libraries under our own package,
# including the names used by Pygments' lazy lexer/style registries.
VENDOR = {
    "markdown-it-py": "markdown_it",
    "markdownify": "markdownify",
    "mdurl": "mdurl",
    "pygments": "pygments",
}
PREFIX = MANIFEST["package"] + ".vendor."
FROM = re.compile(r"(?m)^([ \t]*from )(" + "|".join(VENDOR.values()) + r")(?=\.| import )")


def isolated(data: bytes) -> bytes:
    source = FROM.sub(r"\1" + PREFIX + r"\2", data.decode())
    source = re.sub(r"(?m)^import mdurl$", "from " + PREFIX[:-1] + " import mdurl", source)
    source = re.sub(r"(?m)^import pygments\.", "import " + PREFIX + "pygments.", source)
    source = re.sub(
        r"""(['"])pygments\.(?=lexers\.|styles\.|formatters\.|filters\.)""",
        r"\1" + PREFIX + "pygments.",
        source,
    )
    return source.encode()


def dependencies():
    locked = tomllib.loads((ROOT / "uv.lock").read_text())
    pins = {p["name"]: p["version"] for p in locked["package"]}
    project = tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]
    if not VERSION == project["version"] == pins["ankimarkdown"]:
        raise ValueError("Version mismatch between manifest.json, pyproject.toml and uv.lock")
    if MANIFEST["package"] != "ankimarkdown" or not MANIFEST["name"]:
        raise ValueError("Invalid AnkiMarkdown package identity")
    yield "vendor/__init__.py", b""
    for name, module in VENDOR.items():
        dist = distribution(name)
        if dist.version != pins[name]:
            raise ValueError(f"Run uv sync --locked before building ({name})")
        notices = set()
        for f in dist.files or ():
            if ".dist-info" in f.parts[0] and f.name.startswith(("LICENSE", "AUTHORS", "NOTICE")):
                notices.add(f.name)
                yield f"licenses/{name}-{dist.version}/{f.name}", f.read_binary()
            elif f.parts[0] == module and f.suffix == ".py":
                if str(f) in ("pygments/__main__.py", "pygments/sphinxext.py"):
                    continue
                yield f"vendor/{f}", isolated(f.read_binary())
        required = {"LICENSE"}
        if name == "pygments":
            required.add("AUTHORS")
        if name == "markdown-it-py":
            required.add("LICENSE.markdown-it")
        if missing := required - notices:
            raise ValueError(f"Missing notices for {name}: {sorted(missing)}")


def write_once(path: Path, data: bytes) -> None:
    """Allow repeatable builds, but never overwrite an existing artifact."""
    path.parent.mkdir(exist_ok=True, parents=True)
    try:
        with path.open("xb") as stream:
            stream.write(data)
    except FileExistsError:
        if path.is_symlink() or path.read_bytes() != data:
            raise FileExistsError(f"{path.name} differs. Choose a new version.") from None


def build(output: Path = OUT) -> Path:
    files = {name: (SRC / name).read_bytes() for name in FILES}
    files["__init__.py"] = (SRC / "addon.py").read_bytes()
    for name in ("engine.py", "codeblocks.py"):
        files[name] = isolated(files[name])
    for notice in ("LICENSE", "NOTICE.md", "THIRD_PARTY.md"):
        files[notice] = (ROOT / notice).read_bytes()
    files.update(dependencies())
    buffer = BytesIO()
    with ZipFile(buffer, "w") as archive:
        for name, data in sorted(files.items()):
            if name.startswith("/") or ".." in name.split("/") or "\\" in name:
                raise ValueError(f"Unsafe archive path: {name}")
            if name.endswith(".py"):
                compile(data, name, "exec")
            item = ZipInfo(name)
            item.compress_type = ZIP_DEFLATED
            item.external_attr = 0o100644 << 16
            archive.writestr(item, data)
    with ZipFile(buffer) as archive:
        if archive.namelist() != sorted(files) or archive.testzip():
            raise ValueError("Archive contents do not match the build manifest")
    write_once(output, buffer.getvalue())
    return output


def release() -> Path:
    """Build the installer and corresponding source from a clean commit."""

    def git(*args):
        return subprocess.check_output(["git", *args], cwd=ROOT, text=True).strip()

    if Path(git("rev-parse", "--show-toplevel")).resolve() != ROOT:
        raise SystemExit("Build the release from the AnkiMarkdown repository root.")
    if git("status", "--porcelain", "--untracked-files=all"):
        raise SystemExit("Release builds require a clean Git checkout.")
    commit = git("rev-parse", "HEAD")
    tag = f"v{VERSION}"
    if git("tag", "--list", tag) and git("rev-list", "-1", tag) != commit:
        raise SystemExit(f"{tag} already identifies a different commit. Choose a new version.")
    package = build()
    source = package.with_name(f"{package.stem}-source.zip")
    archive_bytes = subprocess.check_output(
        ["git", "archive", "--format=zip", f"--prefix={package.stem}/", commit], cwd=ROOT
    )
    write_once(source, archive_bytes)
    with ZipFile(package) as archive:
        print(f"{commit}  {VERSION}  {len(archive.namelist())} files")
    for artifact in (package, source):
        digest = hashlib.sha256(artifact.read_bytes()).hexdigest()
        checksum = artifact.with_name(artifact.name + ".sha256")
        write_once(checksum, f"{digest}  {artifact.name}\n".encode())
        print(f"{digest}  {artifact.name}")
    return package


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--release", action="store_true", help="require clean Git and include source and checksums"
    )
    print(release() if parser.parse_args().release else build())
