# the 0-terminated text at TEXT_BUF ($FC00) of a saved state, via memdump's reader
import sys, subprocess, re
out = subprocess.run([sys.executable, 'D:/Projects/Retro/TVC/agi/TVCAGI/tests/memdump.py',
                      sys.argv[1], 'FC00', '200'], capture_output=True, text=True).stdout
b = bytearray()
for line in out.splitlines():
    m = re.match(r'\s*[0-9A-F]{4}\s+((?:[0-9A-F]{2} )+)', line)
    if m:
        b += bytes(int(x, 16) for x in m.group(1).split())
print('text:', b.split(b'\0')[0].decode('latin-1'))
