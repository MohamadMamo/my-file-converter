"""Launch the bundled Windows app and exercise its assets and Excel engine."""

import json
import subprocess
import sys
from pathlib import Path
from urllib.request import Request, urlopen

exe = Path(sys.argv[1]).resolve()
with subprocess.Popen([exe, "--no-browser"], stdout=subprocess.PIPE, text=True) as app:
    try:
        start = app.stdout.readline().strip()
        assert start.startswith("Open http://127.0.0.1:"), start
        url = start.split()[1]
        origin = url.rstrip("/")

        def request(route, data=None):
            req = Request(url + route, data=data, headers={"Origin": origin})
            with urlopen(req, timeout=30) as response:
                return response.read()

        assert b"My File Converter" in request("")
        assert b"convertItem" in request("app.js")
        assert b".workspace" in request("style.css")
        csv = 'id,item\n007,"حامل, هاتف"\n'.encode()
        info = json.loads(request("convert?name=test.csv&to=xlsx", csv))
        book = request("download?id=" + info["id"])
        info = json.loads(request("convert?name=test.xlsx&to=json&sheet=Data", book))
        rows = json.loads(request("download?id=" + info["id"]))
        assert rows == [{"id": "007", "item": "حامل, هاتف"}], rows
        request("quit", b"")
        assert app.wait(timeout=45) == 0
        print("Windows app started, converted CSV to Excel to JSON, and exited.")
    finally:
        if app.poll() is None:
            app.kill()
