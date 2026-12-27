import json
import threading
import unittest
from http.client import HTTPConnection
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import urlencode
from zipfile import ZipFile

from app import LocalApp


class LocalAppTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        directory = TemporaryDirectory()
        cls.addClassCleanup(directory.cleanup)
        cls.server = LocalApp(Path(directory.name))
        cls.addClassCleanup(cls.server.server_close)
        worker = threading.Thread(target=cls.server.serve_forever, daemon=True)
        worker.start()
        cls.addClassCleanup(cls.server.shutdown)

    def request(self, method, path, body=None, **headers):
        conn = HTTPConnection(self.server.host, timeout=10)
        try:
            headers.setdefault("Origin", self.server.origin)
            conn.request(method, path, body=body, headers=headers)
            response = conn.getresponse()
            return response.status, response.read()
        finally:
            conn.close()

    def upload(self, name, data):
        params = urlencode({"name": name, "to": "json"})
        status, body = self.request("POST", "/convert?" + params, data)
        self.assertEqual(status, 200, body)
        return json.loads(body)

    def test_serves_only_application_assets(self):
        for path, content in [("/", b"My File Converter"), ("/app.js", b"convertItem"),
                              ("/style.css", b".workspace")]:
            status, body = self.request("GET", path)
            self.assertEqual(status, 200)
            self.assertIn(content, body)
        self.assertEqual(self.request("GET", "/app.py")[0], 404)

    def test_download_zip_and_clear(self):
        name = "طلبات.csv"
        first = self.upload(name, 'id,item\n007,"حامل, هاتف"\n'.encode())
        second = self.upload(name, b"id\n008\n")
        self.assertEqual(first["rows"], 1)
        self.assertEqual(first["name"], "طلبات.json")
        query = urlencode([("id", item["id"]) for item in (first, second)])
        path = "/download?id=" + first["id"]
        status, result = self.request("GET", path)
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(result), [{"id": "007", "item": "حامل, هاتف"}])
        self.assertEqual(len(result), first["size"])
        status, archive = self.request("GET", "/archive?" + query)
        self.assertEqual(status, 200)
        with ZipFile(BytesIO(archive)) as bundle:
            self.assertEqual(bundle.namelist(), ["طلبات.json", "طلبات (2).json"])
            self.assertEqual(bundle.read("طلبات.json"), result)
            self.assertEqual(json.loads(bundle.read("طلبات (2).json")), [{"id": "008"}])
        self.assertEqual(self.request("POST", "/discard?" + query)[0], 200)
        self.assertEqual(self.request("GET", path)[0], 404)
        self.assertFalse(list(self.server.directory.iterdir()))

    def test_validation_keeps_the_session_usable(self):
        route = "/convert?name=broken.csv&to=json"
        status, body = self.request("POST", route, b"a,b\n1\n")
        self.assertEqual(status, 400)
        self.assertIn("line 2", json.loads(body)["error"])
        self.assertEqual(self.request("POST", route, b"a,b\n1,2\n",
                                      Origin="https://example.org")[0], 403)
        self.assertEqual(self.request("GET", "/", Host="example.org")[0], 403)
        self.assertEqual(self.request("POST", "/convert?name=bad.txt&to=csv", b"")[0], 400)
        self.assertEqual(self.request("POST", "/convert?name=dir%2Fdata.csv&to=json", b"")[0], 400)
        result = self.upload("valid.csv", b"a,b\n1,2\n")
        self.assertEqual(result["rows"], 1)
        self.request("POST", "/discard?id=" + result["id"])
