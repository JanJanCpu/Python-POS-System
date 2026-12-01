"""Build the standalone Windows application and its optional Inno Setup installer."""

from pathlib import Path
import os
import shutil
import struct
import subprocess
import sys
import venv


ROOT = Path(__file__).resolve().parent


def find_inno_setup():
    compiler = shutil.which("ISCC.exe")
    if compiler:
        return Path(compiler)
    for directory in (os.environ.get("LOCALAPPDATA", ""),
                      os.environ.get("ProgramFiles(x86)", ""),
                      os.environ.get("ProgramFiles", "")):
        if not directory:
            continue
        base = Path(directory)
        if directory == os.environ.get("LOCALAPPDATA"):
            base /= "Programs"
        for version in ("7", "6"):
            compiler = base / f"Inno Setup {version}" / "ISCC.exe"
            if compiler.is_file():
                return compiler
    return None


def run(*args):
    subprocess.run([str(arg) for arg in args], cwd=ROOT, check=True)


def main():
    if sys.platform != "win32":
        raise SystemExit("Run this build on Windows to create a Windows executable.")
    if sys.version_info < (3, 10):
        raise SystemExit("Python 3.10 or later is required.")
    if struct.calcsize("P") != 8:
        raise SystemExit("Use 64-bit Python to build this 64-bit Windows installer.")
    environment = ROOT / ".build-venv"
    python = environment / "Scripts" / "python.exe"
    if not python.is_file():
        print("Creating a separate environment for build tools...", flush=True)
        venv.EnvBuilder(with_pip=True).create(environment)
    run(python, "-m", "pip", "install", "--disable-pip-version-check",
        "--retries", "1", "--timeout", "20", "-r", ROOT / "requirements-build.txt")
    run(python, "-m", "unittest", "discover", "-s", "tests", "-v")
    run(python, "-m", "PyInstaller", "--noconfirm", "--clean", "--onefile", "--windowed",
        "--name", "PLM-POS", "--distpath", ROOT / "dist", "--workpath", ROOT / "build",
        "--specpath", ROOT / "build", "--version-file", ROOT / "packaging" / "version_info.txt",
        ROOT / "PLM-Point-of-Sale.py")
    print(f"\nStandalone app: {ROOT / 'dist' / 'PLM-POS.exe'}", flush=True)
    compiler = find_inno_setup()
    if compiler is None:
        print("\nThe standalone EXE is ready. To also create the installer, install Inno Setup")
        print("from https://jrsoftware.org/isdl.php and run Build-POS.cmd again.")
        return
    run(compiler, ROOT / "packaging" / "PLM-POS.iss")
    print(f"\nInstaller created in: {ROOT / 'dist'}")


if __name__ == "__main__":
    try:
        main()
    except (OSError, subprocess.CalledProcessError) as error:
        print(f"\nBuild failed: {error}", file=sys.stderr)
        print("Check your internet connection, Python installation, and the error above.", file=sys.stderr)
        raise SystemExit(1)
