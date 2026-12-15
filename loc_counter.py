#!/usr/bin/env python3
"""code-line-counter: cuenta lineas de codigo, comentarios y en blanco por lenguaje.

Solo usa la libreria estandar de Python 3.8+.
"""

import argparse
import csv
import fnmatch
import io
import json
import os
import sys
from dataclasses import dataclass, field
from typing import Dict, Iterable, List, Optional, Sequence, Tuple

__version__ = "1.0.0"


@dataclass(frozen=True)
class Language:
    name: str
    line_comments: Tuple[str, ...] = ()
    block_comments: Tuple[Tuple[str, str], ...] = ()


_C_STYLE = (("/*", "*/"),)

LANGUAGES: Dict[str, Language] = {}
EXTENSIONS: Dict[str, str] = {}
FILENAMES: Dict[str, str] = {}


def _register(lang: Language, extensions: Iterable[str] = (), filenames: Iterable[str] = ()) -> None:
    LANGUAGES[lang.name] = lang
    for ext in extensions:
        EXTENSIONS[ext.lower()] = lang.name
    for fname in filenames:
        FILENAMES[fname.lower()] = lang.name


_register(Language("Python", ("#",), (('"""', '"""'), ("'''", "'''"))), [".py", ".pyw", ".pyi"])
_register(Language("JavaScript", ("//",), _C_STYLE), [".js", ".mjs", ".cjs", ".jsx"])
_register(Language("TypeScript", ("//",), _C_STYLE), [".ts", ".tsx", ".mts", ".cts"])
_register(Language("Java", ("//",), _C_STYLE), [".java"])
_register(Language("Kotlin", ("//",), _C_STYLE), [".kt", ".kts"])
_register(Language("C", ("//",), _C_STYLE), [".c", ".h"])
_register(Language("C++", ("//",), _C_STYLE), [".cpp", ".cc", ".cxx", ".hpp", ".hh", ".hxx"])
_register(Language("C#", ("//",), _C_STYLE), [".cs"])
_register(Language("Go", ("//",), _C_STYLE), [".go"])
_register(Language("Rust", ("//",), _C_STYLE), [".rs"])
_register(Language("Swift", ("//",), _C_STYLE), [".swift"])
_register(Language("PHP", ("//", "#"), _C_STYLE), [".php"])
_register(Language("Ruby", ("#",), (("=begin", "=end"),)), [".rb"], ["Rakefile", "Gemfile"])
_register(Language("Shell", ("#",)), [".sh", ".bash", ".zsh"])
_register(Language("PowerShell", ("#",), (("<#", "#>"),)), [".ps1", ".psm1"])
_register(Language("Batch", ("REM ", "::")), [".bat", ".cmd"])
_register(Language("SQL", ("--",), _C_STYLE), [".sql"])
_register(Language("HTML", (), (("<!--", "-->"),)), [".html", ".htm"])
_register(Language("XML", (), (("<!--", "-->"),)), [".xml", ".svg"])
_register(Language("CSS", (), _C_STYLE), [".css"])
_register(Language("SCSS", ("//",), _C_STYLE), [".scss", ".sass", ".less"])
_register(Language("Lua", ("--",), (("--[[", "]]"),)), [".lua"])
_register(Language("R", ("#",)), [".r"])
_register(Language("YAML", ("#",)), [".yml", ".yaml"])
_register(Language("TOML", ("#",)), [".toml"])
_register(Language("INI", (";", "#")), [".ini", ".cfg"])
_register(Language("JSON"), [".json"])
_register(Language("Markdown"), [".md", ".markdown"])
_register(Language("Makefile", ("#",)), [".mk"], ["Makefile", "GNUmakefile"])
_register(Language("Dockerfile", ("#",)), [], ["Dockerfile"])

DEFAULT_EXCLUDED_DIRS = (
    ".git", ".hg", ".svn", "node_modules", "__pycache__", ".venv", "venv", "env",
    ".tox", ".mypy_cache", ".pytest_cache", "dist", "build", ".idea", ".vscode",
    "target", "vendor", ".next",
)


@dataclass
class Counts:
    files: int = 0
    code: int = 0
    comment: int = 0
    blank: int = 0

    @property
    def total(self) -> int:
        return self.code + self.comment + self.blank

    def add(self, other: "Counts") -> None:
        self.files += other.files
        self.code += other.code
        self.comment += other.comment
        self.blank += other.blank

    def to_dict(self) -> Dict[str, int]:
        return {"files": self.files, "code": self.code, "comment": self.comment,
                "blank": self.blank, "total": self.total}


@dataclass
class Report:
    languages: Dict[str, Counts] = field(default_factory=dict)
    skipped: List[Tuple[str, str]] = field(default_factory=list)

    def totals(self) -> Counts:
        total = Counts()
        for counts in self.languages.values():
            total.add(counts)
        return total


def detect_language(path: str) -> Optional[Language]:
    """Devuelve el lenguaje de un archivo segun su nombre o extension."""
    base = os.path.basename(path)
    name = FILENAMES.get(base.lower())
    if name is None:
        name = EXTENSIONS.get(os.path.splitext(base)[1].lower())
    return LANGUAGES.get(name) if name else None


def _find_earliest(line: str, lang: Language, start: int = 0):
    """Busca el primer marcador de comentario en la linea a partir de start.

    Devuelve (posicion, tipo, cierre) donde tipo es "line" o "block".
    """
    best = None
    for marker in lang.line_comments:
        pos = line.find(marker, start)
        if pos != -1 and (best is None or pos < best[0]):
            best = (pos, "line", None, marker)
    for opener, closer in lang.block_comments:
        pos = line.find(opener, start)
        if pos != -1 and (best is None or pos < best[0]):
            best = (pos, "block", closer, opener)
    return best


def count_lines(lines: Iterable[str], lang: Language) -> Counts:
    """Clasifica cada linea como codigo, comentario o en blanco.

    Heuristica: no analiza cadenas de texto, por lo que un marcador de
    comentario dentro de un string se tratara como comentario.
    Una linea con codigo y comentario cuenta como codigo.
    """
    counts = Counts(files=1)
    closer: Optional[str] = None  # cierre pendiente si estamos dentro de un bloque

    for raw in lines:
        line = raw.strip()
        if not line:
            counts.blank += 1
            continue

        has_code = False
        has_comment = False
        pos = 0
        while pos < len(line):
            if closer is not None:
                has_comment = True
                end = line.find(closer, pos)
                if end == -1:
                    pos = len(line)
                    break
                pos = end + len(closer)
                closer = None
                continue

            found = _find_earliest(line, lang, pos)
            if found is None:
                if line[pos:].strip():
                    has_code = True
                break
            mpos, kind, block_closer, opener = found
            if line[pos:mpos].strip():
                has_code = True
            has_comment = True
            if kind == "line":
                break
            closer = block_closer
            pos = mpos + len(opener)

        if has_code:
            counts.code += 1
        elif has_comment:
            counts.comment += 1
        else:
            counts.blank += 1
    return counts


def count_file(path: str, lang: Language) -> Counts:
    with open(path, "r", encoding="utf-8", errors="replace") as fh:
        return count_lines(fh, lang)


def _is_binary(path: str) -> bool:
    with open(path, "rb") as fh:
        return b"\0" in fh.read(4096)


def iter_files(paths: Sequence[str], excluded_dirs: Sequence[str],
               exclude_patterns: Sequence[str]) -> Iterable[str]:
    excluded = set(excluded_dirs)

    def is_excluded(name: str) -> bool:
        return any(fnmatch.fnmatch(name, pat) for pat in exclude_patterns)

    for root_path in paths:
        if os.path.isfile(root_path):
            if not is_excluded(os.path.basename(root_path)):
                yield root_path
            continue
        for dirpath, dirnames, filenames in os.walk(root_path):
            dirnames[:] = sorted(d for d in dirnames if d not in excluded and not is_excluded(d))
            for fname in sorted(filenames):
                if not is_excluded(fname):
                    yield os.path.join(dirpath, fname)


def analyze(paths: Sequence[str], excluded_dirs: Sequence[str] = DEFAULT_EXCLUDED_DIRS,
            exclude_patterns: Sequence[str] = (), only: Optional[Sequence[str]] = None) -> Report:
    """Recorre las rutas y acumula conteos por lenguaje."""
    wanted = {name.lower() for name in only} if only else None
    report = Report()
    for path in iter_files(paths, excluded_dirs, exclude_patterns):
        lang = detect_language(path)
        if lang is None or (wanted is not None and lang.name.lower() not in wanted):
            continue
        try:
            if _is_binary(path):
                report.skipped.append((path, "binario"))
                continue
            counts = count_file(path, lang)
        except OSError as exc:
            report.skipped.append((path, exc.strerror or str(exc)))
            continue
        report.languages.setdefault(lang.name, Counts()).add(counts)
    return report


SORT_KEYS = ("code", "comment", "blank", "files", "total", "name")


def sorted_languages(report: Report, sort_by: str = "code") -> List[Tuple[str, Counts]]:
    items = list(report.languages.items())
    if sort_by == "name":
        return sorted(items, key=lambda kv: kv[0].lower())
    return sorted(items, key=lambda kv: (-getattr(kv[1], sort_by), kv[0].lower()))


def format_table(report: Report, sort_by: str = "code") -> str:
    headers = ("Lenguaje", "Archivos", "Codigo", "Comentarios", "En blanco", "Total")
    rows = [(name, c.files, c.code, c.comment, c.blank, c.total)
            for name, c in sorted_languages(report, sort_by)]
    t = report.totals()
    footer = ("TOTAL", t.files, t.code, t.comment, t.blank, t.total)
    widths = [max(len(str(r[i])) for r in [headers, footer] + rows) for i in range(len(headers))]

    def fmt(row) -> str:
        cells = [str(row[0]).ljust(widths[0])]
        cells += [str(v).rjust(w) for v, w in zip(row[1:], widths[1:])]
        return "  ".join(cells)

    sep = "-" * len(fmt(headers))
    lines = [fmt(headers), sep] + [fmt(r) for r in rows] + [sep, fmt(footer)]
    return "\n".join(lines)


def format_json(report: Report, sort_by: str = "code") -> str:
    data = {
        "languages": {name: c.to_dict() for name, c in sorted_languages(report, sort_by)},
        "total": report.totals().to_dict(),
        "skipped": [{"path": p, "reason": r} for p, r in report.skipped],
    }
    return json.dumps(data, indent=2, ensure_ascii=False)


def format_csv(report: Report, sort_by: str = "code") -> str:
    buf = io.StringIO()
    writer = csv.writer(buf, lineterminator="\n")
    writer.writerow(["language", "files", "code", "comment", "blank", "total"])
    for name, c in sorted_languages(report, sort_by):
        writer.writerow([name, c.files, c.code, c.comment, c.blank, c.total])
    t = report.totals()
    writer.writerow(["TOTAL", t.files, t.code, t.comment, t.blank, t.total])
    return buf.getvalue()


FORMATTERS = {"table": format_table, "json": format_json, "csv": format_csv}


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="loc_counter",
        description="Cuenta lineas de codigo, comentarios y en blanco por lenguaje.",
        epilog="Ejemplo: python loc_counter.py ./mi_proyecto --sort files --format json",
    )
    parser.add_argument("paths", nargs="*", default=["."],
                        help="carpetas o archivos a analizar (por defecto: .)")
    parser.add_argument("-f", "--format", choices=sorted(FORMATTERS), default="table",
                        help="formato de salida (por defecto: table)")
    parser.add_argument("-s", "--sort", choices=SORT_KEYS, default="code",
                        help="columna por la que ordenar (por defecto: code)")
    parser.add_argument("-e", "--exclude", action="append", default=[], metavar="PATRON",
                        help="patron glob de archivos/carpetas a ignorar (repetible)")
    parser.add_argument("-l", "--lang", action="append", default=None, metavar="LENGUAJE",
                        help="contar solo este lenguaje (repetible), ej. --lang Python")
    parser.add_argument("--no-default-excludes", action="store_true",
                        help="no ignorar carpetas como .git, node_modules o venv")
    parser.add_argument("-o", "--output", metavar="ARCHIVO",
                        help="guardar el resultado en un archivo en lugar de imprimirlo")
    parser.add_argument("--list-languages", action="store_true",
                        help="mostrar los lenguajes soportados y salir")
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    return parser


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.list_languages:
        for name in sorted(LANGUAGES, key=str.lower):
            exts = sorted(e for e, n in EXTENSIONS.items() if n == name)
            names = sorted(f for f, n in FILENAMES.items() if n == name)
            print(f"{name}: {', '.join(exts + names)}")
        return 0

    missing = [p for p in args.paths if not os.path.exists(p)]
    if missing:
        for p in missing:
            print(f"error: la ruta no existe: {p}", file=sys.stderr)
        return 2

    if args.lang:
        known = {n.lower() for n in LANGUAGES}
        unknown = [l for l in args.lang if l.lower() not in known]
        if unknown:
            print(f"error: lenguaje no soportado: {', '.join(unknown)} "
                  "(usa --list-languages)", file=sys.stderr)
            return 2

    excluded_dirs = () if args.no_default_excludes else DEFAULT_EXCLUDED_DIRS
    report = analyze(args.paths, excluded_dirs, args.exclude, args.lang)

    if not report.languages:
        print("No se encontraron archivos de codigo reconocidos.", file=sys.stderr)
        return 1

    output = FORMATTERS[args.format](report, args.sort)
    if args.output:
        try:
            with open(args.output, "w", encoding="utf-8", newline="") as fh:
                fh.write(output if output.endswith("\n") else output + "\n")
        except OSError as exc:
            print(f"error: no se pudo escribir {args.output}: {exc}", file=sys.stderr)
            return 2
        print(f"Resultado guardado en {args.output}")
    else:
        print(output)

    for path, reason in report.skipped:
        print(f"aviso: omitido {path} ({reason})", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
