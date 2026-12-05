"""Build Studio using ordinary Python/Node commands; no PowerShell policy changes."""
import argparse
import shutil
import subprocess
import sys
from pathlib import Path
from ..config import ROOT


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--install',action='store_true');args=parser.parse_args()
    if args.install:subprocess.run([sys.executable,'-m','pip','install','-e',str(ROOT)+'[studio]'],check=True)
    node=shutil.which('node')
    if not node:raise RuntimeError('Install Node.js 22+ first')
    front=ROOT/'frontend'
    if not (front/'node_modules/typescript/bin/tsc').is_file():
        bundled=Path(node).parent.parent/'node_modules/pnpm/bin/pnpm.cjs'
        pnpm=shutil.which('pnpm')
        command=[node,str(bundled)] if bundled.is_file() else [pnpm] if pnpm else None
        if not command:raise RuntimeError('Install pnpm 11, then rerun. No global setup or policy change was made.')
        subprocess.run([*command,'install','--frozen-lockfile','--ignore-scripts','--node-linker=hoisted'],cwd=front,check=True)
    subprocess.run([node,str(front/'node_modules/typescript/bin/tsc'),'-b',str(front)],cwd=ROOT,check=True)
    subprocess.run([node,str(front/'node_modules/vite/bin/vite.js'),'build'],cwd=front,check=True)


if __name__=='__main__':main()
