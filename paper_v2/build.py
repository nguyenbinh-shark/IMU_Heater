"""Build paper_v2/main.pdf using latexmk (with Git/MSYS Perl on PATH if needed).

    python -X utf8 paper_v2/build.py            # compile existing generated/ snapshot
    python -X utf8 paper_v2/build.py --refresh  # rerun analysis/make_all.py then compile
"""
import os
from pathlib import Path
import shutil
import subprocess
import sys

HERE = Path(__file__).resolve().parent
env = os.environ.copy()
if not shutil.which("perl"):
    for d in (Path("C:/Program Files/Git/usr/bin"),
              Path("C:/msys64/usr/bin"), Path("C:/Strawberry/perl/bin")):
        if (d / "perl.exe").is_file():
            env["PATH"] = str(d) + os.pathsep + env.get("PATH", "")
            break

if "--refresh" in sys.argv or not (HERE / "generated" / "macros.tex").is_file():
    subprocess.run([sys.executable, "-X", "utf8", str(HERE / "analysis" / "make_all.py")],
                   cwd=HERE.parent, check=True)

cmd = ["latexmk", "-pdf", "-interaction=nonstopmode", "-halt-on-error", "main.tex"]
res = subprocess.run(cmd, cwd=HERE, env=env, stdout=subprocess.PIPE,
                     stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace")
(HERE / "build_console.log").write_text(res.stdout, encoding="utf-8")
if res.returncode:
    print("\n".join(res.stdout.splitlines()[-60:]))
    sys.exit(res.returncode)
print("Compiled successfully:", HERE / "main.pdf")

