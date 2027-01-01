"""Start or reuse the dashboard. Keep the USB service independent of the cmd window."""
from pathlib import Path
import http.client
import json
import os
import secrets
import subprocess
import sys
import time
import webbrowser

ROOT = Path(__file__).resolve().parent
LOCAL = ROOT.parent / '.local' / 'camera_lab'
PORT = 18461


def endpoint():
    LOCAL.mkdir(parents=True, exist_ok=True)
    path = LOCAL / 'local.route'
    if not path.exists():
        try:
            with path.open('x', encoding='ascii') as output:
                output.write(secrets.token_urlsafe(24))
        except FileExistsError:
            pass
    for attempt in range(10):
        part = path.read_text(encoding='ascii').strip()
        if len(part) == 32 and all(c.isalnum() or c in '-_' for c in part):
            return '/' + part + '/'
        time.sleep(.05)
    raise RuntimeError("Invalid dashboard route file: " + str(path))


def healthy(base):
    conn = http.client.HTTPConnection('127.0.0.1', PORT, timeout=1.5)
    try:
        conn.request('GET', base + 'health')
        response = conn.getresponse()
        if response.status != 200:
            return False
        info = json.loads(response.read(512))
        return info.get('app') == 'ChessVision' and info.get('running') is True
    except (OSError, ValueError, http.client.HTTPException):
        return False
    finally:
        conn.close()


def main():
    base = endpoint()
    if not healthy(base):
        path = LOCAL / 'startup.log'
        with path.open('ab') as output:
            output.write(time.strftime('\n%Y-%m-%d %H:%M:%S launch\n').encode())
            output.flush()
            process = subprocess.Popen(
                [sys.executable, '-B', 'server.py', '--background'], cwd=ROOT,
                stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=output,
                creationflags=subprocess.CREATE_NO_WINDOW | subprocess.CREATE_NEW_PROCESS_GROUP,
                env={**os.environ, 'PYTHONUTF8':'1'})
        for attempt in range(45):
            time.sleep(.25)
            if healthy(base):
                break
            if process.poll() is not None and attempt>4:
                break
        else:
            print("Service start timed out. See", path)
            return 1
        if not healthy(base):
            print("Cannot start ChessVision on 127.0.0.1:%d. See" % PORT, path)
            return 1
    url = 'http://127.0.0.1:%d%s' % (PORT, base)
    if '--no-browser' not in sys.argv and not webbrowser.open(url):
        print("Open locally:", url)
        return 1
    print("ChessVision is running on local port", PORT)
    return 0


if __name__ == '__main__':
    sys.exit(main())
