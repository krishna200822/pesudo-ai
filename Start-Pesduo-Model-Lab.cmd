@echo off
setlocal
set "PESDUO_LAUNCHER=%~f0"
set "PESDUO_PREVIEW_PROJECT=%~dp0PesduoAI"
set "PESDUO_PREVIEW_PYTHON=%PESDUO_PREVIEW_PROJECT%\.venv\Scripts\python.exe"
if not exist "%PESDUO_PREVIEW_PYTHON%" (
    echo Set up PesduoAI using its README before starting this preview.
    pause
    exit /b 1
)
"%PESDUO_PREVIEW_PYTHON%" -B -c "import os,pathlib; p=pathlib.Path(os.environ['PESDUO_LAUNCHER']); exec(compile(p.read_text(encoding='utf-8').split('\n# Python launcher\n',1)[1], str(p), 'exec'))" %*
if errorlevel 1 (
    pause
    exit /b 1
)
exit /b 0
# Python launcher
import base64
import hashlib
import json
import os
from pathlib import Path
import ssl
import subprocess
import sys
import tempfile
import time
from urllib.error import URLError
from urllib.request import ProxyHandler, HTTPSHandler, build_opener


SERVER_ENTRYPOINT = '''
import asyncio
import sys
from uvicorn import Config, Server

port, cert, key = sys.argv[1:]
config = Config('pesduo.api:app', host='127.0.0.1', port=int(port),
                ssl_certfile=cert, ssl_keyfile=key, proxy_headers=False, access_log=False)
asyncio.run(Server(config).serve(), loop_factory=asyncio.SelectorEventLoop)
'''


def existing_workspace(work):
    stable = work / 'model-lab-workspace'
    if stable.is_dir():
        return stable
    candidates = []
    for previous in work.glob('model-lab-*'):
        try:
            data = previous / 'data'
            if (previous / 'chrome').is_dir() and (data / 'pesduo.sqlite3').is_file():
                candidates.append((previous.stat().st_mtime, data))
        except OSError:
            continue
    return max(candidates)[1] if candidates else stable


def run_preview():
    project = Path(os.environ['PESDUO_PREVIEW_PROJECT'])
    work = project.parents[1] / 'work'
    work.mkdir(exist_ok=True)
    session = Path(tempfile.mkdtemp(prefix='model-lab-', dir=work))
    check_only = '--check' in sys.argv
    data_dir = session / 'data' if check_only else existing_workspace(work)
    port = '18445' if check_only else '18444'
    request_ceiling = 6
    openssl = Path(os.environ.get('ProgramFiles', r'C:\Program Files')) / 'Git/usr/bin/openssl.exe'
    chrome = Path(os.environ.get('ProgramFiles', r'C:\Program Files')) / 'Google/Chrome/Application/chrome.exe'
    if not openssl.is_file() or not chrome.is_file():
        raise RuntimeError('This launcher requires Git for Windows and Google Chrome.')

    cert, key = session / 'certificate.pem', session / 'server-key.pem'
    subprocess.run([openssl, 'req', '-x509', '-newkey', 'rsa:2048', '-noenc', '-sha256',
                    '-days', '2', '-subj', '/CN=127.0.0.1', '-addext', 'subjectAltName=IP:127.0.0.1',
                    '-addext', 'extendedKeyUsage=serverAuth', '-keyout', key, '-out', cert],
                   check=True, capture_output=True)
    public_key = subprocess.check_output([openssl, 'x509', '-in', cert, '-pubkey', '-noout'])
    key_der = subprocess.check_output([openssl, 'pkey', '-pubin', '-outform', 'DER'], input=public_key)
    pin = base64.b64encode(hashlib.sha256(key_der).digest()).decode('ascii')

    env = dict(os.environ, PESDUO_DATA=str(data_dir), PESDUO_REMOTE_MAX_REQUESTS=str(request_ceiling),
               PESDUO_PUBLIC_HOST='', PESDUO_DEMO_PASSWORD='', PESDUO_MODEL_ID='',
               PESDUO_LOCAL_MODELS='[]', PESDUO_BLENDER='')
    url = f'https://127.0.0.1:{port}'
    tls = ssl.create_default_context(cafile=str(cert))
    browser_url = url + '/models'
    client = build_opener(ProxyHandler({}), HTTPSHandler(context=tls))
    with subprocess.Popen([sys.executable, '-B', '-c', SERVER_ENTRYPOINT, port, cert, key],
                          cwd=project, env=env) as service:
        try:
            for _ in range(45):
                if service.poll() is not None:
                    raise RuntimeError(f'The preview could not start. Check whether port {port} is in use.')
                try:
                    with client.open(url + '/api/v1/models/providers', timeout=1) as response:
                        settings = json.load(response)
                    if settings['https'] and settings['max_requests'] == request_ceiling:
                        break
                except (URLError, TimeoutError):
                    time.sleep(0.25)
            else:
                raise RuntimeError('HTTPS Model Laboratory did not become ready.')

            print(f'Model Laboratory is ready at {browser_url}', flush=True)
            if check_only:
                return
            subprocess.Popen([chrome, f'--user-data-dir={session / "chrome"}',
                              f'--ignore-certificate-errors-spki-list={pin}',
                              '--no-first-run', '--no-default-browser-check', '--disable-sync',
                              '--new-window', browser_url])
            print('Use the Chrome window that opens. Keep this console open while testing.', flush=True)
            service.wait()
        except KeyboardInterrupt:
            pass
        finally:
            if service.poll() is None:
                service.terminate()


run_preview()
