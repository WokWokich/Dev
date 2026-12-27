#!/usr/bin/env python3
"""Reader for vendored Godot docs. No network, no deps."""
import re
import sys
import io
import contextlib
import pathlib

# --- Core ---
HERE = pathlib.Path(__file__).resolve().parent

def _find_scripts_dir(start):
    p = start.resolve()
    while p != p.parent:
        if (p / "Core").is_dir():
            return p
        p = p.parent
    return start

SCRIPTS_DIR = _find_scripts_dir(HERE)
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from Core import caps
safe_join = caps.safe_join

# --- config ---
DOCS = HERE / "godot-docs"
UNDERLINE = set("=-~^\"'*+#`")
SKIP_NAMES = {"index.rst", "404.rst"}

GITHUB_URL_RE = re.compile(r"^:github_url:\s*hide\s*$")
DO_NOT_EDIT_RE = re.compile(r"^\.\.\s+DO NOT EDIT\b")
SUBST_RE = re.compile(r"^\.\.\s+\|[^|]+\|\s+replace::")

COMMANDS = {"ls", "grep", "toc", "path"}

USAGE = """\
docs.sh <key> [--raw] [-n N | -t N]
                               show a doc (clean); auto-finds classes/class_<key>
                               <key>/ is toc: a section's index.rst or file list
docs.sh ls [<prefix>]          list docs under prefix/ (default: all)
docs.sh grep <term> [-b]       search paths/titles; -b also reads file bodies
docs.sh toc [<prefix>]         section index.rst or file list (default: all)
docs.sh path <key>             absolute path (for read_file)

Flags:
  --raw        show the raw .rst (no clean)
  -n N         first N lines
  -t N         last N lines
  -b           grep: read file bodies too
  --copy       force clipboard copy even when piped
  --no-copy    never copy to clipboard

Clipboard (via Core):
  default      copy stdout if it is a terminal (TTY), or if -n/-t was used

Note: "ls", "grep", "toc", "path" are always commands. To show a class
with that name, write the path explicitly: docs.sh classes/class_path
"""


# --- docs index ---------------------------------------------------------------

def iter_docs():
    if not DOCS.is_dir():
        return
    for p in sorted(DOCS.rglob("*.rst")):
        rel = p.relative_to(DOCS)
        if rel.name in SKIP_NAMES:
            continue
        yield str(rel.with_suffix("")), p


def iter_docs_prefix(prefix):
    prefix = prefix.rstrip("/")
    for key, p in iter_docs():
        if not prefix or key == prefix or key.startswith(prefix + "/"):
            yield key, p


def extract_title(path):
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except (OSError, UnicodeDecodeError):
        return path.stem
    for i in range(len(lines) - 1):
        s = lines[i].rstrip()
        if not s or s.startswith(("..", ":", " ", "\t")):
            continue
        nxt = lines[i + 1].rstrip()
        if len(nxt) < 3 or len(set(nxt)) != 1 or nxt[0] not in UNDERLINE:
            continue
        if len(nxt) < len(s):
            continue
        return s
    return path.stem


def short(text, n=78):
    text = re.sub(r"\s+", " ", text).strip()
    if len(text) <= n:
        return text
    cut = text[:n]
    if " " in cut:
        cut = cut.rsplit(" ", 1)[0]
    return cut + "..."


def resolve_doc(key):
    if "/" not in key:
        base = key.lower()
        if base.startswith("class_"):
            base = base[6:]
        f = safe_join(DOCS, "classes/class_" + base + ".rst")
        if f is not None and f.is_file():
            return f
    f = safe_join(DOCS, key + ".rst")
    if f is not None and f.is_file():
        return f
    return None


def not_found(key):
    k = key.rstrip("/")
    print(f"no such doc: {key}", file=sys.stderr)

    d = safe_join(DOCS, k)
    if d is not None and d.is_dir():
        print(f"  did you mean: docs.sh {k}/", file=sys.stderr)
        return 1

    tail = k.split("/")[-1].lower()
    near = [kk for kk, _ in iter_docs() if tail in kk.lower()][:10]
    if near:
        print("  did you mean:", file=sys.stderr)
        for kk in near:
            print(f"    {kk}", file=sys.stderr)
    else:
        print("  try: docs.sh ls classes", file=sys.stderr)
    return 1


# --- --clean ------------------------------------------------------------------

def strip_preamble(text):
    lines = text.splitlines(keepends=True)
    i = 0
    while i < len(lines) and not lines[i].strip():
        i += 1
    if i < len(lines) and GITHUB_URL_RE.match(lines[i].rstrip("\r\n")):
        i += 1
        while i < len(lines) and not lines[i].strip():
            i += 1
    if i < len(lines) and DO_NOT_EDIT_RE.match(lines[i].rstrip("\r\n")):
        i += 1
        while i < len(lines):
            s = lines[i]
            lst = s.lstrip()
            if lst.startswith(".. "):
                if lst.startswith(".. _") or lst.startswith(".. |"):
                    break
                i += 1
                continue
            if s.startswith((" ", "\t")) and s.strip():
                i += 1
                continue
            break
        while i < len(lines) and not lines[i].strip():
            i += 1
    return "".join(lines[i:])


def strip_epilogue(text):
    lines = text.splitlines(keepends=True)
    end = len(lines)
    while end > 0 and not lines[end - 1].strip():
        end -= 1
    while end > 0 and SUBST_RE.match(lines[end - 1].rstrip("\r\n")):
        end -= 1
    while end > 0 and not lines[end - 1].strip():
        end -= 1
    return "".join(lines[:end])


def clean_rst(text):
    return strip_epilogue(strip_preamble(text)).rstrip() + "\n"


def take_lines(text, head=None, tail=None):
    lines = text.splitlines(keepends=True)
    if head is not None:
        lines = lines[:head]
    if tail is not None:
        lines = lines[-tail:]
    return "".join(lines)


# --- commands -----------------------------------------------------------------

def cmd_show(key, clean=True, head=None, tail=None):
    if key.endswith("/"):
        return cmd_toc(key.rstrip("/"), head=head, tail=tail)
    f = resolve_doc(key)
    if f is None:
        return not_found(key)
    text = f.read_text(encoding="utf-8")
    if clean:
        text = clean_rst(text)
    if head is not None or tail is not None:
        text = take_lines(text, head=head, tail=tail)
    print(text.rstrip())
    return 0


def cmd_list(prefix):
    prefix = prefix.rstrip("/")
    if prefix == ".":
        prefix = ""
    rows = [(k, short(extract_title(p))) for k, p in iter_docs_prefix(prefix)]
    if not rows:
        print(f"no docs under {prefix!r}", file=sys.stderr)
        return 1
    w = max(len(k) for k, _ in rows)
    for k, t in rows:
        print(f"{k:<{w}}  {t}")
    print(f"\n{len(rows)} docs", file=sys.stderr)
    return 0


def cmd_grep(term, body=False):
    t = term.lower()
    hit = 0
    for key, p in iter_docs():
        title = extract_title(p)
        hay = key + "\n" + title
        if body:
            try:
                hay += "\n" + p.read_text(encoding="utf-8")
            except (OSError, UnicodeDecodeError):
                pass
        if t in hay.lower():
            hit += 1
            print(f"{key}\n    {short(title, 100)}")
    if not hit:
        print(f"no match: {term!r}", file=sys.stderr)
        return 1
    return 0


def cmd_toc(prefix, head=None, tail=None):
    prefix = prefix.rstrip("/")
    if prefix == ".":
        prefix = ""

    idx_rel = (prefix + "/index.rst") if prefix else "index.rst"
    idx = safe_join(DOCS, idx_rel)
    if idx is not None and idx.is_file():
        text = idx.read_text(encoding="utf-8")
        if head is not None or tail is not None:
            text = take_lines(text, head=head, tail=tail)
        print(text.rstrip())
        return 0

    files = [k for k, _ in iter_docs_prefix(prefix)]
    if not files:
        print(f"no docs under {prefix!r}", file=sys.stderr)
        return 1
    if head is not None:
        files = files[:head]
    if tail is not None:
        files = files[-tail:]
    for k in files:
        print(k)
    return 0


def cmd_path(key):
    if key.endswith("/"):
        d = safe_join(DOCS, key.rstrip("/"))
        if d is not None and d.is_dir():
            print(d)
            return 0
        return not_found(key)
    f = resolve_doc(key)
    if f is None:
        return not_found(key)
    print(f)
    return 0


# --- argument parsing ---------------------------------------------------------

def parse_flags(argv):
    head = tail = None
    body = False
    raw = False
    copy_flag = None
    rest = []
    i = 0
    while i < len(argv):
        a = argv[i]
        if a == "-n":
            if i + 1 >= len(argv):
                raise SystemExit("-n needs a number")
            try:
                head = int(argv[i + 1])
            except ValueError:
                raise SystemExit(f"-n: not a number: {argv[i + 1]!r}")
            if head < 0:
                raise SystemExit("-n: must be >= 0")
            i += 2
            continue
        if a == "-t":
            if i + 1 >= len(argv):
                raise SystemExit("-t needs a number")
            try:
                tail = int(argv[i + 1])
            except ValueError:
                raise SystemExit(f"-t: not a number: {argv[i + 1]!r}")
            if tail < 0:
                raise SystemExit("-t: must be >= 0")
            i += 2
            continue
        if a == "-b":
            body = True
            i += 1
            continue
        if a == "--raw":
            raw = True
            i += 1
            continue
        if a == "--copy":
            copy_flag = "copy"
            i += 1
            continue
        if a == "--no-copy":
            copy_flag = "no-copy"
            i += 1
            continue
        rest.append(a)
        i += 1
    return rest, head, tail, body, raw, copy_flag


def dispatch(rest, head, tail, body, raw):
    if not rest:
        print(USAGE, end="", file=sys.stderr)
        return 2

    cmd = rest[0]
    args = rest[1:]

    if cmd == "ls":
        return cmd_list(args[0] if args else "")

    if cmd == "grep":
        if not args:
            print(USAGE, end="", file=sys.stderr)
            return 2
        return cmd_grep(args[0], body=body)

    if cmd == "toc":
        return cmd_toc(args[0] if args else "", head=head, tail=tail)

    if cmd == "path":
        if not args:
            print(USAGE, end="", file=sys.stderr)
            return 2
        return cmd_path(args[0])

    if args:
        print(f"unexpected extra arguments: {args}", file=sys.stderr)
        print("(to show a doc, pass just the key; see --help)", file=sys.stderr)
        return 2
    return cmd_show(cmd, clean=not raw, head=head, tail=tail)


# --- main ---------------------------------------------------------------------

def main(argv):
    if not argv:
        print(USAGE, end="", file=sys.stderr)
        return 2
    if argv[0] in ("-h", "--help", "help"):
        print(USAGE, end="")
        return 0

    try:
        rest, head, tail, body, raw, copy_flag = parse_flags(argv)
    except SystemExit as e:
        print(str(e), file=sys.stderr)
        return 2

    if copy_flag == "no-copy":
        want_copy = False
    elif copy_flag == "copy":
        want_copy = clipboard.has()
    else:
        has_slice = head is not None or tail is not None
        want_copy = clipboard.has() and (has_slice or sys.stdout.isatty())

    if not want_copy:
        try:
            return dispatch(rest, head, tail, body, raw)
        except BrokenPipeError:
            return 0

    buf = io.StringIO()
    try:
        with contextlib.redirect_stdout(buf):
            rc = dispatch(rest, head, tail, body, raw)
    except BrokenPipeError:
        return 0

    out = buf.getvalue()
    try:
        sys.stdout.write(out)
        sys.stdout.flush()
    except BrokenPipeError:
        return 0

    if out:
        clipboard.copy_text(out)
    return rc


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
