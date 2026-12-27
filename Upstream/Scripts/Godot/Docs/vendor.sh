#!/usr/bin/env bash
# Re-clones godot-docs into ./godot-docs and prunes non-doc files.
# Re-runnable: wipes godot-docs/ and rewrites sources.lock.
set -euo pipefail

REPO="${REPO:-https://github.com/godotengine/godot-docs.git}"
REF="${REF:-master}"
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
DEST="$HERE/godot-docs"

TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT

echo "-> cloning $REPO@$REF"
git clone --depth 1 --branch "$REF" -q "$REPO" "$TMP/repo"

rm -rf "$DEST"
mkdir -p "$DEST"

# Keep only the doc text: no images, no build system, no CI.
for p in classes tutorials getting_started about engine_details; do
  if [ ! -d "$TMP/repo/$p" ]; then
    echo "!! missing upstream dir: $p" >&2
    exit 1
  fi
  cp -r "$TMP/repo/$p" "$DEST/"
done
[ -f "$TMP/repo/index.rst" ]   && cp "$TMP/repo/index.rst"   "$DEST/"
[ -f "$TMP/repo/LICENSE.txt" ] && cp "$TMP/repo/LICENSE.txt" "$DEST/"

COMMIT="$(git -C "$TMP/repo" rev-parse HEAD)"
{
  echo "repo=$REPO"
  echo "ref=$REF"
  echo "commit=$COMMIT"
  echo "fetched=$(date -u +%Y-%m-%d)"
  echo "docs_version=4.x"
} > "$HERE/sources.lock"

COUNT=$(find "$DEST" -name '*.rst' | wc -l)
SIZE=$(du -sh "$DEST" | cut -f1)
echo "-> $COUNT .rst files, $SIZE"
echo "-> commit $COMMIT"
