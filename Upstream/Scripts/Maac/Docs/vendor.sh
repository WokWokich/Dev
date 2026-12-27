#!/usr/bin/env bash
# Re-clones maac docs into ./docs and prunes non-doc files.
# Re-runnable: wipes docs/ and rewrites sources.lock.
set -euo pipefail

REPO="${REPO:-https://github.com/tksuns12/maac.git}"
REF="${REF:-main}"
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
DEST="$HERE/docs"
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT

echo "-> cloning $REPO@$REF"
git clone --depth 1 --branch "$REF" -q "$REPO" "$TMP/repo"

rm -rf "$DEST"
mkdir -p "$DEST"

# Keep only .md files, skip assets/design/reports
cd "$TMP/repo/docs"
find . -type d \( -name assets -o -name design -o -name reports \) -prune -o -name '*.md' -print0 | \
    while IFS= read -r -d '' f; do
        mkdir -p "$DEST/$(dirname "$f")"
        cp "$f" "$DEST/$f"
    done

COMMIT="$(git -C "$TMP/repo" rev-parse HEAD)"
{
echo "repo=$REPO"
echo "ref=$REF"
echo "commit=$COMMIT"
echo "fetched=$(date -u +%Y-%m-%d)"
echo "docs_version=1.0"
} > "$HERE/sources.lock"

COUNT=$(find "$DEST" -name '*.md' | wc -l)
SIZE=$(du -sh "$DEST" | cut -f1)
echo "-> $COUNT .md files, $SIZE"
echo "-> commit $COMMIT"
