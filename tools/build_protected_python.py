#!/usr/bin/env python3
from __future__ import annotations

import compileall
import shutil
import sys
from pathlib import Path
import os

from Cython.Build import cythonize
from setuptools import Extension, setup

ROOT = Path(__file__).resolve().parents[1]
TARGETS = (
    (ROOT / "app", "app"),
    (ROOT / "engines", "engines"),
    (ROOT / "hostd" / "sg_hostd", "sg_hostd"),
)


def module_name(path: Path, root: Path, prefix: str) -> str:
    rel = path.relative_to(root).with_suffix("")
    return ".".join((prefix, *rel.parts))


def main() -> int:
    extensions: list[Extension] = []
    init_files: list[Path] = []
    source_files: list[Path] = []

    for root, prefix in TARGETS:
        if not root.is_dir():
            raise SystemExit(f"missing protected source tree: {root}")
        for path in sorted(root.rglob("*.py")):
            if path.name == "__init__.py":
                init_files.append(path)
                continue
            extensions.append(Extension(module_name(path, root, prefix), [str(path)]))
            source_files.append(path)

    if not extensions:
        raise SystemExit("no Python modules selected for protection")

    setup(
        name="sg-gateway-protected-runtime",
        packages=[],
        py_modules=[],
        script_args=["build_ext", "--inplace", "--parallel", str(min(4, os.cpu_count() or 1))],
        ext_modules=cythonize(
            extensions,
            compiler_directives={"language_level": 3, "annotation_typing": False},
            annotate=False,
            quiet=True,
            nthreads=min(4, os.cpu_count() or 1),
        ),
    )

    # Package __init__ modules cannot be emitted as ordinary in-package extension
    # modules without changing package layout. Store them as sourceless bytecode.
    for path in init_files:
        if not compileall.compile_file(path, force=True, quiet=1, legacy=True):
            raise SystemExit(f"failed to byte-compile {path}")
        pyc = path.with_suffix(".pyc")
        if not pyc.is_file():
            raise SystemExit(f"missing bytecode output for {path}")

    for path in source_files + init_files:
        path.unlink()

    # Cython-generated C files are build intermediates and must never be shipped.
    for root, _ in TARGETS:
        for path in root.rglob("*.c"):
            path.unlink()
        for path in root.rglob("*.cpp"):
            path.unlink()

    shutil.rmtree(ROOT / "build", ignore_errors=True)

    remaining = []
    for root, _ in TARGETS:
        remaining.extend(root.rglob("*.py"))
    if remaining:
        raise SystemExit("plain Python sources remain: " + ", ".join(map(str, remaining[:20])))

    compiled = []
    for root, _ in TARGETS:
        compiled.extend(root.rglob("*.so"))
        compiled.extend(root.rglob("*.pyc"))

    print(f"[SG-Gateway Protected] compiled runtime files: {len(compiled)}")
    print("[SG-Gateway Protected] plain runtime .py files: 0")
    return 0


if __name__ == "__main__":
    sys.exit(main())
