# SPDX-License-Identifier: GPL-2.0-only
"""Build in a temporary workspace from the tagged checkout."""
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

def main():
    here = Path(__file__).resolve().parent
    root = here.parent
    if len(sys.argv) != 2:
        raise SystemExit('Usage: python build.py OUTPUT_DIRECTORY')
    out = Path(sys.argv[1]).resolve()
    if out == root or root in out.parents:
        raise SystemExit('Select a directory outside the repository.')
    with tempfile.TemporaryDirectory() as temp:
        stage = Path(temp)
        for name in ('main.py', 'engine.py', 'UltraWRT.spec'):
            shutil.copyfile(here / name, stage / name)
        shutil.copyfile(root / 'LICENSE', stage / 'LICENSE')
        (stage/'desktop').mkdir()
        for helper in ('__init__.py','alpha3.py','assistant_ui.py','core_engine.py','github_update.py','window.py'):
            shutil.copyfile(root/'desktop'/helper, stage/'desktop'/helper)
        res = stage / 'resources'
        res.mkdir()
        shutil.copyfile(here / 'resources/build.sh', res / 'build.sh')
        # Never collect arbitrary files from a developer's integration folder.
        for name in (root/'linux/resources.txt').read_text(encoding='utf-8').splitlines():
            target = res/name
            target.parent.mkdir(parents=True,exist_ok=True)
            shutil.copyfile(root/name, target)
        subprocess.run([sys.executable, '-B', '-c',
            "from main import QApplication,logo; app=QApplication([]); raise SystemExit(0 if logo().save('ultra.ico') else 1)"], cwd=stage, check=True)
        subprocess.run([sys.executable, '-m', 'PyInstaller', '--clean', '--distpath', str(out), 'UltraWRT.spec'], cwd=stage, check=True)

if __name__ == '__main__':
    main()
