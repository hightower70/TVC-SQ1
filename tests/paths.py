"""Paths for the test scripts (import paths): S (this folder, tests), ROOT (the project), GAME
(the AGI game files: manifest.json's "game"), and yate() (YATE's command line tool, found as
tests/paths.sh finds it: the YATE environment variable (the exe), else
YATE_DIR/YATE.Cli/bin/Release/net10.0/yate.exe, else that path under a folder named YATE in the
project's folder or any folder above it)."""
import json
import os
import sys

S = os.path.dirname(os.path.abspath(__file__)).replace('\\', '/')
ROOT = os.path.dirname(S)
TOOLS = ROOT + '/tools'
with open(ROOT + '/manifest.json') as _f:
    GAME = os.path.normpath(os.path.join(ROOT, json.load(_f)['game'])).replace('\\', '/')
YATE_CLI = 'YATE.Cli/bin/Release/net10.0/yate.exe'


def yate():
    if os.environ.get('YATE'):
        y = os.environ['YATE']
    elif os.environ.get('YATE_DIR'):
        y = os.path.join(os.environ['YATE_DIR'], YATE_CLI)
    else:
        y, d = '', ROOT
        while True:
            if os.path.isfile(os.path.join(d, 'YATE', YATE_CLI)):
                y = os.path.join(d, 'YATE', YATE_CLI)
                break
            p = os.path.dirname(d)
            if p == d:
                break
            d = p
    if not os.path.isfile(y):
        sys.exit("paths.py: YATE's yate.exe not found (%r): build YATE.Cli (Release), then check YATE "
                 "out beside this repository, or set YATE_DIR (the checkout) or YATE (the exe)" % y)
    return y.replace('\\', '/')
