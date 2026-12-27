#!/usr/bin/env python3
"""FigCraft headless manager. Progressive JSON reading, rendering, and CLI-based edits."""
import argparse
import copy
import json
import pathlib
import shlex
import shutil
import subprocess
import sys
import tempfile
import zipfile

# --- Core ---
HERE = pathlib.Path(__file__).resolve().parent

def _find_scripts_dir(start: pathlib.Path) -> pathlib.Path:
    p = start.resolve()
    while p != p.parent:
        if (p / "Core").is_dir():
            return p
        p = p.parent
    return start

SCRIPTS_DIR = _find_scripts_dir(HERE)
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from Core import args as cargs
from Core import clipboard, report


# --- CLI wrapper --------------------------------------------------------------

def run_cli(cli: str, args: list[str]) -> subprocess.CompletedProcess:
    cmd = shlex.split(cli) + args
    try:
        p = subprocess.run(cmd, capture_output=True, text=True)
        if p.returncode != 0:
            raise RuntimeError(f"figcraft-cli failed:\n{p.stderr}")
        return p
    except FileNotFoundError:
        raise RuntimeError(f"figcraft-cli not found: {cli!r}")
    except OSError as e:
        raise RuntimeError(f"failed to launch figcraft-cli: {e}")


# --- JSON helpers -------------------------------------------------------------

def get_doc_json(path: pathlib.Path) -> dict:
    with zipfile.ZipFile(path) as z:
        return json.loads(z.read("document.json"))


def get_summary(doc: dict) -> dict:
    nodes = doc.get("nodes", {})
    page_ids = doc.get("pages", [])
    pages = []
    for pid in page_ids:
        node = nodes.get(str(pid))
        if node:
            pages.append({"id": node.get("id"), "name": node.get("name")})
    return {
        "name": doc.get("name"),
        "format": doc.get("format"),
        "version": doc.get("version"),
        "pages": pages,
    }


def get_node_tree(doc: dict, node_id: str | int, depth: int) -> dict | None:
    nodes = doc.get("nodes", {})
    node = nodes.get(str(node_id))
    if not node:
        return None
    res = copy.deepcopy(node)
    if depth > 0 and "children" in res and isinstance(res["children"], list):
        child_trees = []
        for child_id in res["children"]:
            child_tree = get_node_tree(doc, child_id, depth - 1)
            if child_tree:
                child_trees.append(child_tree)
        if child_trees:
            res["children"] = child_trees
        else:
            res.pop("children", None)
    else:
        res.pop("children", None)
    return res


def get_frame_tree(doc: dict) -> list[tuple[dict, int]]:
    nodes = doc.get("nodes", {})
    roots = []
    for nid, n in nodes.items():
        if n.get("type") == "frame" and nodes.get(str(n.get("parent")), {}).get("type") == "page":
            roots.append(n)

    def sort_key(n):
        t = n.get("transform", [1.0, 0.0, 0.0, 1.0, 0.0, 0.0])
        return t[4], t[5]

    roots.sort(key=sort_key)
    ordered = []

    def traverse(node, depth):
        ordered.append((node, depth))
        children = []
        for cid in node.get("children", []):
            child = nodes.get(str(cid))
            if child and child.get("type") == "frame":
                children.append(child)
        children.sort(key=sort_key)
        for c in children:
            traverse(c, depth + 1)

    for r in roots:
        traverse(r, 0)
    return ordered


# --- commands -----------------------------------------------------------------

def cmd_list(path: pathlib.Path):
    doc = get_doc_json(path)
    tree = get_frame_tree(doc)
    print(f"File: {doc.get('name')}\n")
    for i, (frame, depth) in enumerate(tree):
        w = frame.get("width", 0)
        h = frame.get("height", 0)
        indent = "  " * depth
        print(f"{indent}[{i+1}] ID: {frame.get('id'):<4} {frame.get('name', 'Unnamed'):<20} ({int(w)}x{int(h)})")


def render_preview(cli: str, path: pathlib.Path, out_png: pathlib.Path, node: str | None, page: str | None, scale: int) -> bool:
    print("-> Rendering preview...", file=sys.stderr)
    if node:
        args = ["export", str(path), "-o", str(out_png), "--scale", str(scale), "--node", node]
    else:
        args = ["render", str(path), "-o", str(out_png), "--scale", str(scale)]
        if page:
            args.extend(["--page", page])

    try:
        run_cli(cli, args)
        if out_png.exists():
            if clipboard.copy_image(out_png):
                print("-> Preview saved (copied to Ctrl+V)", file=sys.stderr)
            else:
                print("-> Preview saved (clipboard unavailable)", file=sys.stderr)
            return True
        else:
            print(f"warning: CLI succeeded, but file not found: {out_png}", file=sys.stderr)
    except Exception as e:
        print(f"warning: render failed: {e}", file=sys.stderr)
    return False


# --- main ---------------------------------------------------------------------

def main():
    p = argparse.ArgumentParser(prog="figcraft.sh")
    cargs.add_standard_args(p)
    p.add_argument("--cli", default="figcraft-cli")

    subparsers = p.add_subparsers(dest="command")

    list_p = subparsers.add_parser("list", help="list all frames in the document")
    list_p.add_argument("file", help=".figcraft file")

    read_p = subparsers.add_parser("read", help="render preview & extract targeted JSON")
    read_p.add_argument("file", help=".figcraft file")
    read_p.add_argument("--node", help="node ID to extract JSON for (and render)")
    read_p.add_argument("--frame", type=int, help="1-based frame index to render (from 'list')")
    read_p.add_argument("--slide", type=int, dest="frame", help=argparse.SUPPRESS)  # Alias
    read_p.add_argument("--page", help="page name to render")
    read_p.add_argument("--depth", type=int, default=1, help="depth for --node")
    read_p.add_argument("--full", action="store_true", help="dump entire document.json")
    read_p.add_argument("--scale", type=int, default=1)
    read_p.add_argument("--no-preview", action="store_true")
    read_p.add_argument("--no-json", action="store_true")

    edit_p = subparsers.add_parser("edit", help="apply JSON script via figcraft-cli")
    edit_p.add_argument("file", help="source .figcraft file")
    edit_p.add_argument("script", help="JSON script with commands")
    edit_p.add_argument("--out", help="output file (default: overwrite input)")
    edit_p.add_argument("--scale", type=int, default=1)

    args = p.parse_args()

    if not args.command:
        p.print_help(sys.stderr)
        sys.exit(2)

    path = pathlib.Path(args.file).resolve()
    if not path.is_file():
        report.fail(f"File not found: {path}")
        return 2

    if args.command == "list":
        cmd_list(path)
        return 0

    if args.command == "edit":
        source = path
        script = pathlib.Path(args.script).resolve()
        out_file = pathlib.Path(args.out).resolve() if args.out else source

        if not script.is_file():
            report.fail(f"Script not found: {script}")
            return 2

        print(f"-> Executing script {script.name} on {source.name}...", file=sys.stderr)
        try:
            # Используем TemporaryDirectory (авто-очистка даже при Ctrl+C)
            with tempfile.TemporaryDirectory(prefix=".figcraft_edit_", dir=out_file.parent) as tmp_dir_str:
                tmp_dir = pathlib.Path(tmp_dir_str)
                png_path = tmp_dir / "preview.png"

                run_cli(args.cli, ["run", str(script), "--in", str(source), "--out", str(out_file)])
                print(f"-> Saved: {out_file}", file=sys.stderr)

                render_preview(args.cli, out_file, png_path, node=None, page=None, scale=args.scale)

                if clipboard.copy_text(str(out_file), primary=True):
                    print("-> Path copied to Primary Selection (Middle-click)", file=sys.stderr)

            report.ok(output=str(out_file))
            return 0
        except Exception as e:
            report.fail(str(e))
            return 1

    # --- READ MODE ---
    doc = get_doc_json(path)

    node_id = args.node
    if getattr(args, "frame", None) is not None:
        tree = get_frame_tree(doc)
        idx = args.frame
        if 1 <= idx <= len(tree):
            frame, _ = tree[idx - 1]
            node_id = str(frame.get("id"))
            print(f"-> Selected frame {idx} (ID: {node_id}, Name: {frame.get('name')})", file=sys.stderr)
        else:
            report.fail(f"Frame index {idx} out of range (1-{len(tree)})")
            return 1

    if not args.no_json:
        if args.full:
            out_json = doc
        elif node_id:
            out_json = get_node_tree(doc, node_id, args.depth)
            if not out_json:
                report.fail(f"Node {node_id} not found")
                return 1
        else:
            out_json = get_summary(doc)

        json_str = json.dumps(out_json, indent=2)
        if clipboard.copy_text(json_str, primary=True):
            print("-> JSON copied to Primary Selection (Middle-click)", file=sys.stderr)
        else:
            print("warning: clipboard unavailable, JSON not copied", file=sys.stderr)

    if not args.no_preview:
        # Временная директория для превью (авто-очистка)
        with tempfile.TemporaryDirectory(prefix=".figcraft_tmp_", dir=path.parent) as tmp_dir_str:
            tmp_dir = pathlib.Path(tmp_dir_str)
            png_path = tmp_dir / "preview.png"
            render_preview(args.cli, path, png_path, node=node_id, page=args.page, scale=args.scale)

    return 0


if __name__ == "__main__":
    sys.exit(main())
