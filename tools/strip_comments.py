"""Code without its comments, for the download (1.4.5: the release zips carry no comments). The sources keep
theirs; nexus_zip.py strips every .lua, .ws and .py it ships. A comment sign inside a string stays (Lua's '..' "..",
[[..]], WitcherScript's ".." and '..' names); a line that held only a comment goes, an empty line stays. Two kinds of
comment line are no comments and stay (KEEP): LuaLS type annotations (---@class, ---@param ...: the editor's
completion for modders is made of them) and a license notice (MIT and BSD want theirs shipped).

    python tools/strip_comments.py --check <folder>    -> every .lua of the folder stripped and compiled (lupa)
"""
import ast
import os
import re
import sys

_LONG = re.compile(r"\[(=*)\[")


def _lua(src):
    out, i, n = [], 0, len(src)
    while i < n:
        c = src[i]
        if src.startswith("--", i):
            m = _LONG.match(src, i + 2)
            if m:
                end = src.find("]" + m.group(1) + "]", m.end())
                i = n if end < 0 else end + len(m.group(1)) + 2
            else:
                end = src.find("\n", i)
                i = n if end < 0 else end
            out.append("\0")
            continue
        if c in "'\"":
            j = i + 1
            while j < n and src[j] != c and src[j] != "\n":
                j += 2 if src[j] == "\\" else 1
            out.append(src[i:j + 1])
            i = j + 1
            continue
        m = _LONG.match(src, i) if c == "[" else None
        if m:
            end = src.find("]" + m.group(1) + "]", m.end())
            j = n if end < 0 else end + len(m.group(1)) + 2
            out.append(src[i:j])
            i = j
            continue
        out.append(c)
        i += 1
    return "".join(out)


def _ws(src):
    out, i, n = [], 0, len(src)
    while i < n:
        c = src[i]
        if src.startswith("//", i):
            end = src.find("\n", i)
            i = n if end < 0 else end
            out.append("\0")
            continue
        if src.startswith("/*", i):
            end = src.find("*/", i + 2)
            i = n if end < 0 else end + 2
            out.append("\0")
            continue
        if c in "'\"":
            j = i + 1
            while j < n and src[j] != c and src[j] != "\n":
                j += 2 if src[j] == "\\" and c == '"' else 1
            out.append(src[i:j + 1])
            i = j + 1
            continue
        out.append(c)
        i += 1
    return "".join(out)


def _tidy(text):
    """Lines that held only a comment go (the marker \\0), trailing blanks off; the line ending as it was."""
    nl = "\r\n" if "\r\n" in text else "\n"
    keep = []
    for line in text.replace("\r\n", "\n").split("\n"):
        had = "\0" in line
        line = line.replace("\0", "").rstrip()
        if had and not line.strip():
            continue
        keep.append(line)
    return nl.join(keep)


def _py(src):
    tree = ast.parse(src)
    for node in ast.walk(tree):
        body = getattr(node, "body", None)
        if isinstance(node, (ast.Module, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and body and \
                isinstance(body[0], ast.Expr) and isinstance(getattr(body[0], "value", None), ast.Constant) and \
                isinstance(body[0].value.value, str):
            node.body = body[1:] or [ast.Pass()]
    return ast.unparse(tree) + "\n"


KEEP = re.compile(r"^\s*(---@|---\s*@|(//|--|#).*\b(licen[cs]e|copyright)\b)", re.I)


def strip_text(name, src):
    """src (the text of a file called name) without its comments, the KEEP lines as they were; None when it is no
    code this knows"""
    ext = os.path.splitext(name)[1].lower()
    if ext not in (".lua", ".ws", ".py"):
        return None
    kept, lines = {}, src.split("\n")
    for i, ln in enumerate(lines):
        if KEEP.match(ln):
            tag = f"__TW3SE_KEEP_{i}__"
            kept[tag] = ln
            lines[i] = ln[:len(ln) - len(ln.lstrip())] + tag
    text = "\n".join(lines)
    text = _py(text) if ext == ".py" else _tidy(_lua(text) if ext == ".lua" else _ws(text))
    # all at once (the generated types hold thousands of annotation lines)
    return re.sub(r"[ \t]*(__TW3SE_KEEP_\d+__)", lambda m: kept.get(m.group(1), m.group(0)), text)


def strip(path):
    """The file at path without its comments (in place). -> True when it is code this knows."""
    ext = os.path.splitext(path)[1].lower()
    if ext not in (".lua", ".ws", ".py"):
        return False
    raw = open(path, "rb").read()
    bom = raw.startswith(b"\xef\xbb\xbf")
    src = raw.decode("utf-8-sig")
    text = _py(src) if ext == ".py" else _tidy(_lua(src) if ext == ".lua" else _ws(src))
    open(path, "wb").write((b"\xef\xbb\xbf" if bom else b"") + text.encode("utf-8"))
    return True


_CHECK = None


def lua_compiles(text):
    """None when the text compiles as Lua 5.4 (TW3SE's), else the error."""
    global _CHECK
    if _CHECK is None:
        try:
            from lupa import lua54 as L
        except ImportError:
            import lupa as L
        _CHECK = L.LuaRuntime().eval("function(s) local f, e = load(s) return e end")
    return _CHECK(text)


def main(argv):
    if len(argv) != 2 or argv[0] != "--check":
        print(__doc__)
        return 2
    bad = 0
    for base, _dirs, files in os.walk(argv[1]):
        for fn in files:
            if fn.endswith(".lua"):
                src = open(os.path.join(base, fn), encoding="utf-8-sig").read()
                before, after = lua_compiles(src), lua_compiles(_tidy(_lua(src)))
                if after and not before:
                    bad += 1
                    print(f"BROKEN {os.path.join(base, fn)}: {after}")
    print("lua: all compile" if not bad else f"lua: {bad} broken")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
