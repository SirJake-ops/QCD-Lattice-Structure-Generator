#!/usr/bin/env python3
"""Build the simulator, the Python service and the frontend, then start the server.

Works the same on Windows, Linux and macOS (standard library only):

    python scripts/run_local.py               # Windows
    python3 scripts/run_local.py              # Linux / macOS

Options:
    --no-serve      set everything up, but don't start the server
    --serve-only    skip the setup steps and just start the server
Anything else is passed to `analysis.cli serve`, e.g. `--port 8080`.
"""
from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BUILD_DIR = ROOT / "build" / "local-release"
VENV_DIR = ROOT / ".venv"
FRONTEND_DIR = ROOT / "frontend"
WINDOWS = os.name == "nt"
VENV_PYTHON = VENV_DIR / ("Scripts/python.exe" if WINDOWS else "bin/python")


def run(*cmd: str | Path, cwd: Path = ROOT, env: dict[str, str] | None = None) -> None:
    args = [str(part) for part in cmd]
    print("+", " ".join(args), flush=True)
    subprocess.run(args, cwd=cwd, env=env, check=True)


def require(tool: str, env: dict[str, str] | None = None) -> str:
    # shutil.which also finds Windows wrappers such as npm.cmd.
    search_path = None
    if env is not None:
        search_path = next((value for key, value in env.items() if key.upper() == "PATH"), None)
    path = shutil.which(tool, path=search_path)
    if path is None:
        sys.exit(f"error: '{tool}' was not found on PATH")
    return path


def msvc_environment() -> dict[str, str] | None:
    """Environment of an x64 Visual Studio developer prompt, so cl.exe can be used from
    any terminal. Returns None when cl.exe is already available (a developer prompt or IDE)."""
    if shutil.which("cl"):
        return None
    program_files = os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")
    vswhere = Path(program_files) / "Microsoft Visual Studio" / "Installer" / "vswhere.exe"
    if not vswhere.is_file():
        sys.exit("error: Visual Studio was not found (vswhere.exe is missing)")
    install = subprocess.run(
        [str(vswhere), "-latest", "-products", "*",
         "-requires", "Microsoft.VisualStudio.Component.VC.Tools.x86.x64",
         "-property", "installationPath"],
        capture_output=True, text=True, check=True).stdout.strip()
    if not install:
        sys.exit("error: no Visual Studio installation with the C++ build tools (MSVC) was found")
    vsdevcmd = Path(install) / "Common7" / "Tools" / "VsDevCmd.bat"
    # A plain string goes to CreateProcess unchanged, which keeps cmd's quoting intact.
    output = subprocess.run(
        f'cmd /d /s /c ""{vsdevcmd}" -arch=x64 -host_arch=x64 -no_logo && set"',
        capture_output=True, text=True, errors="replace", check=True).stdout
    env = {}
    for line in output.splitlines():
        key, sep, value = line.partition("=")
        if sep and key:
            env[key] = value
    return env


def build_simulator() -> None:
    # Same defaults as CMakeLists.txt: MSVC on Windows, GCC elsewhere.
    env = msvc_environment() if WINDOWS else None
    compiler = "cl" if WINDOWS else "g++"
    cmake = require("cmake", env)
    require("ninja", env)
    require(compiler, env)
    run(cmake, "-S", ROOT, "-B", BUILD_DIR, "-G", "Ninja", f"-DCMAKE_CXX_COMPILER={compiler}",
        "-DCMAKE_BUILD_TYPE=Release", "-DQCD_ENABLE_CUDA=OFF", env=env)
    run(cmake, "--build", BUILD_DIR, "--parallel", str(os.cpu_count() or 4), env=env)


def setup_python() -> None:
    if not VENV_PYTHON.exists():
        run(sys.executable, "-m", "venv", VENV_DIR)
    run(VENV_PYTHON, "-m", "pip", "install", "-e", ".[test]")


def build_frontend() -> None:
    npm = require("npm")
    run(npm, "ci", cwd=FRONTEND_DIR)
    run(npm, "run", "build", cwd=FRONTEND_DIR)


def serve(extra: list[str]) -> None:
    if not VENV_PYTHON.exists():
        sys.exit("error: .venv is missing; run this script without --serve-only first")
    try:
        run(VENV_PYTHON, "-m", "analysis.cli", "serve", *extra)
    except KeyboardInterrupt:
        pass


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--no-serve", action="store_true", help="set up only")
    mode.add_argument("--serve-only", action="store_true", help="skip setup")
    args, extra = parser.parse_known_args()

    try:
        if not args.serve_only:
            build_simulator()
            setup_python()
            build_frontend()
        if not args.no_serve:
            serve(extra)
    except subprocess.CalledProcessError as error:
        sys.exit(f"error: command failed with exit code {error.returncode}")


if __name__ == "__main__":
    main()
