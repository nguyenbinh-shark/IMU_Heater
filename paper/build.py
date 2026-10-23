"""Build the draft with latexmk, using an existing Perl on Windows if needed.

No global PATH, package or system settings are changed. Full output is retained
in build_console.log. Run: python -X utf8 paper/build.py
"""
from pathlib import Path
import os
import shutil
import subprocess
import sys

HERE = Path(__file__).resolve().parent
env = os.environ.copy()
if not shutil.which("perl"):
    for directory in (Path("C:/Program Files/Git/usr/bin"),
                      Path("C:/msys64/usr/bin"), Path("C:/Strawberry/perl/bin")):
        if (directory / "perl.exe").is_file():
            env["PATH"] = str(directory) + os.pathsep + env.get("PATH", "")
            print("Using existing Perl for this build:", directory / "perl.exe")
            break
if not shutil.which("latexmk", path=env.get("PATH")):
    sys.exit("latexmk was not found. Install a TeX distribution and make its tools available on PATH.")
if "--refresh" in sys.argv:
    subprocess.run([sys.executable, "-X", "utf8", str(HERE / "generated/refresh_comparison.py")],
                   cwd=HERE, check=True)
else:
    print("Building the frozen draft snapshot; use --refresh only after reviewing completed new outputs.")
command = ["latexmk", "-pdf", "-interaction=nonstopmode", "-halt-on-error", "main.tex"]
result = subprocess.run(command, cwd=HERE, env=env, stdout=subprocess.PIPE,
                        stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace")
(HERE / "build_console.log").write_text(result.stdout, encoding="utf-8")
if result.returncode:
    print("\n".join(result.stdout.splitlines()[-70:]))
    sys.exit(result.returncode)
print("latexmk completed:", HERE / "main.pdf")
print("Full build output:", HERE / "build_console.log")
sys.exit(subprocess.call([sys.executable, "-X", "utf8", str(HERE / "validate_draft.py")], cwd=HERE))
