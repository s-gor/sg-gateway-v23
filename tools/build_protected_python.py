#!/usr/bin/env python3
from __future__ import annotations

import compileall
import os
import shutil
import sys
from pathlib import Path

from Cython.Build import cythonize
from setuptools import Extension, setup

ROOT = Path(__file__).resolve().parents[1]
TARGETS = (
    (ROOT / "app", "app"),
    (ROOT / "engines", "engines"),
    (ROOT / "hostd" / "sg_hostd", "sg_hostd"),
)

# Compile the most valuable/high-level logic to native extension modules.
# Smaller support modules are shipped as sourceless bytecode so the public
# package contains no directly reusable Python source while keeping the build
# time reasonable.
NATIVE_FILES = {
    "app/main.py",
    "app/cascade/runtime.py",
    "app/cascade/bundle.py",
    "app/cascade/channel_test.py",
    "app/clients/repository.py",
    "app/clients/exports.py",
    "app/clients/sg_subscription.py",
    "app/routing/runtime.py",
    "app/routing/templates.py",
    "app/routing/geofiles.py",
    "app/security/auth.py",
    "app/security/tls.py",
    "app/mihomo/service.py",
    "app/xray/profiles.py",
    "hostd/sg_hostd/client_runtime.py",
    "hostd/sg_hostd/commands.py",
    "hostd/sg_hostd/full_backup_runtime.py",
    "hostd/sg_hostd/data_backup_runtime.py",
}


def rel(path: Path) -> str:
    return path.relative_to(ROOT).as_posix()


def module_name(path: Path, root: Path, prefix: str) -> str:
    relative = path.relative_to(root).with_suffix("")
    return ".".join((prefix, *relative.parts))


def native_candidate(path: Path) -> bool:
    name = rel(path)
    return name in NATIVE_FILES


def byte_compile(path: Path) -> None:
    if not compileall.compile_file(path, force=True, quiet=1, legacy=True):
        raise SystemExit(f"failed to byte-compile {path}")
    pyc = path.with_suffix(".pyc")
    if not pyc.is_file():
        raise SystemExit(f"missing bytecode output for {path}")


def main() -> int:
    extensions: list[Extension] = []
    native_sources: list[Path] = []
    bytecode_sources: list[Path] = []

    for root, prefix in TARGETS:
        if not root.is_dir():
            raise SystemExit(f"missing protected source tree: {root}")
        for path in sorted(root.rglob("*.py")):
            if path.name == "__init__.py" or not native_candidate(path):
                bytecode_sources.append(path)
                continue
            extensions.append(Extension(module_name(path, root, prefix), [str(path)]))
            native_sources.append(path)

    if extensions:
        setup(
            name="sg-gateway-protected-runtime",
            packages=[],
            py_modules=[],
            script_args=[
                "build_ext",
                "--inplace",
                "--parallel",
                str(min(4, os.cpu_count() or 1)),
            ],
            ext_modules=cythonize(
                extensions,
                compiler_directives={"language_level": 3, "annotation_typing": False},
                annotate=False,
                quiet=True,
                nthreads=min(4, os.cpu_count() or 1),
            ),
        )

    for path in bytecode_sources:
        byte_compile(path)

    for path in native_sources + bytecode_sources:
        path.unlink()

    # Cython-generated C/C++ files are build intermediates and must not ship.
    for root, _ in TARGETS:
        for pattern in ("*.c", "*.cpp"):
            for path in root.rglob(pattern):
                path.unlink()

    shutil.rmtree(ROOT / "build", ignore_errors=True)

    remaining = []
    native = []
    bytecode = []
    for root, _ in TARGETS:
        remaining.extend(root.rglob("*.py"))
        native.extend(root.rglob("*.so"))
        bytecode.extend(root.rglob("*.pyc"))

    if remaining:
        raise SystemExit("plain Python sources remain: " + ", ".join(map(str, remaining[:20])))
    if not native:
        raise SystemExit("protected runtime has no native extension modules")
    if not bytecode:
        raise SystemExit("protected runtime has no sourceless bytecode support modules")

    print(f"[SG-Gateway Protected] native modules: {len(native)}")
    print(f"[SG-Gateway Protected] bytecode modules: {len(bytecode)}")
    print("[SG-Gateway Protected] plain runtime .py files: 0")
    return 0


if __name__ == "__main__":
    sys.exit(main())
