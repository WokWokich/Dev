# docs

Reader for vendored MAAC documentation (`.md` sources in `docs/`).

## Commands

```
docs.sh <key>              show a doc (cleaned)
docs.sh <prefix>/          section contents (index.md or file list)
docs.sh ls <prefix>        list docs under prefix with titles
docs.sh grep <term>        search paths and titles
docs.sh path <key>         absolute path to the .md file
```

`<key>` is a path without `.md`. For a class name alone (`Node2D`), the reader finds `classes/class_node2d.md`. A key with `/` is always an explicit path.

## Flags

```
-n N          first N lines
-t N          last N lines
-b            grep: search file bodies too
--raw         show the raw .md without cleaning
--copy        copy to clipboard even when piped
--no-copy     never copy to clipboard
```

## Clipboard

Output is copied to the Wayland clipboard when stdout is a terminal, or when `-n`/`-t` is used. Use `--copy` to force it, `--no-copy` to disable. Requires `wl-copy` (package `wl-clipboard`).

## Updating

```
./vendor.sh
REF=4.4 ./vendor.sh
```
