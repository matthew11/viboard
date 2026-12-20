#!/usr/bin/env bash

set -euo pipefail

if [[ $# -ne 2 ]]; then
  echo "Usage: $0 \"version.number\" \"changelog message\"" >&2
  exit 1
fi

version="$1"
message="$2"

script_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

python3 - "$script_dir" "$version" "$message" <<'PY'
import datetime
import html
import pathlib
import re
import sys

root = pathlib.Path(sys.argv[1])
version = sys.argv[2]
message = sys.argv[3]

DAY_NAMES = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")
MONTH_NAMES = (
    "Jan", "Feb", "Mar", "Apr", "May", "Jun",
    "Jul", "Aug", "Sep", "Oct", "Nov", "Dec",
)
MONTH_FULL_NAMES = (
    "January", "February", "March", "April", "May", "June",
    "July", "August", "September", "October", "November", "December",
)

debian_version = version if "-" in version else f"{version}-1"
now = datetime.datetime.now().astimezone()
date_rfc = (
    f"{DAY_NAMES[now.weekday()]}, {now.day:02d} {MONTH_NAMES[now.month - 1]} "
    f"{now.year:04d} {now:%H:%M:%S} {now:%z}"
)
date_iso = now.date().isoformat()
man_date = f"{MONTH_FULL_NAMES[now.month - 1]} {now.year:04d}"


def read_required(relative_path):
    path = root / relative_path
    if not path.is_file():
        sys.exit(f"Error: {path} not found")
    return path.read_text(encoding="utf-8")


def write(path, content):
    path.write_text(content, encoding="utf-8")


# debian/changelog
changelog_path = root / "debian/changelog"
changelog = read_required("debian/changelog")
maintainer_signature = None
for line in changelog.splitlines():
    match = re.match(r"^\s*(-- .*>)\s{2,}.*$", line)
    if match:
        maintainer_signature = match.group(1)
        break
if not maintainer_signature:
    sys.exit(
        f"Error: could not determine maintainer signature from {changelog_path}"
    )
new_entry = (
    f"viboard ({debian_version}) unstable; urgency=medium\n\n"
    f"  * {message}\n\n"
    f" {maintainer_signature}  {date_rfc}\n\n"
)
write(changelog_path, new_entry + changelog)
print(f"Updated {changelog_path} to {debian_version}")

# AUR/PKGBUILD
pkgbuild_path = root / "AUR/PKGBUILD"
pkgbuild = read_required("AUR/PKGBUILD")
pkgbuild, count = re.subn(
    r"^pkgver=.*$",
    lambda _match: f"pkgver={version}",
    pkgbuild,
    count=1,
    flags=re.MULTILINE,
)
if count != 1:
    sys.exit(f"Error: could not update pkgver in {pkgbuild_path}")
write(pkgbuild_path, pkgbuild)
print(f"Updated {pkgbuild_path} to {version}")

# viboard/constants.py
constants_path = root / "viboard/constants.py"
constants = read_required("viboard/constants.py")
constants, count = re.subn(
    r'^VERSION = ".*"$',
    lambda _match: f'VERSION = "{version}"',
    constants,
    count=1,
    flags=re.MULTILINE,
)
if count != 1:
    sys.exit(f"Error: could not update VERSION in {constants_path}")
write(constants_path, constants)
print(f"Updated {constants_path} to {version}")

# meson.build
meson_path = root / "meson.build"
meson = read_required("meson.build")
meson, count = re.subn(
    r"^(project\([^\n]*version:\s*')[^']*(')",
    lambda match: f"{match.group(1)}{version}{match.group(2)}",
    meson,
    count=1,
    flags=re.MULTILINE,
)
if count != 1:
    sys.exit(f"Error: could not update project version in {meson_path}")
write(meson_path, meson)
print(f"Updated {meson_path} to {version}")

# io.github.matthew11.viboard.metainfo.xml
metainfo_path = root / "io.github.matthew11.viboard.metainfo.xml"
metainfo = read_required("io.github.matthew11.viboard.metainfo.xml")
escaped_message = html.escape(message, quote=False)
release_block = (
    f'    <release version="{html.escape(version, quote=True)}" date="{date_iso}">\n'
    f"      <description>\n"
    f"        <p>{escaped_message}</p>\n"
    f"      </description>\n"
    f"    </release>"
)
releases_match = re.search(
    r"(<releases>)(.*?)(</releases>)", metainfo, flags=re.DOTALL
)
if not releases_match:
    sys.exit(f"Error: could not find <releases> in {metainfo_path}")
release_body = releases_match.group(2)
existing_release = re.search(
    r"[ \t]*<release\b[^>]*\bversion=\""
    + re.escape(version)
    + r"\"[^>]*>.*?</release>",
    release_body,
    flags=re.DOTALL,
)
if existing_release:
    release_body = (
        release_body[:existing_release.start()]
        + release_block
        + release_body[existing_release.end():]
    )
elif release_body.strip():
    release_body = "\n" + release_block + "\n" + release_body.lstrip("\n")
else:
    release_body = "\n" + release_block + "\n  "
metainfo = (
    metainfo[:releases_match.start(2)]
    + release_body
    + metainfo[releases_match.end(2):]
)
write(metainfo_path, metainfo)
print(f"Updated {metainfo_path} to {version}")

# debian/viboard.1
man_path = root / "debian/viboard.1"
man = read_required("debian/viboard.1")
man, count = re.subn(
    r'(\.TH VIBOARD 1 )"[^"]*"( "viboard )[^"]*(" "User Commands")',
    lambda match: (
        f'{match.group(1)}"{man_date}"'
        f"{match.group(2)}{version}{match.group(3)}"
    ),
    man,
    count=1,
)
if count != 1:
    sys.exit(f"Error: could not update man page header in {man_path}")
write(man_path, man)
print(f"Updated {man_path} to {version}")

# Package filename examples in README and the documentation site.
deb_file = f"viboard_{debian_version}_all.deb"
deb_pattern = re.compile(r"viboard_[^\s`\"'<>]+_all\.deb")
for relative_path in ("README.md", "docs/index.html"):
    path = root / relative_path
    if not path.is_file():
        continue
    text = path.read_text(encoding="utf-8")
    updated, count = deb_pattern.subn(deb_file, text)
    if count:
        write(path, updated)
        print(f"Updated {path} package example to {deb_file}")
PY
