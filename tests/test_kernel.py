import hashlib
import json
import runpy
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from unittest.mock import patch

tool = runpy.run_path(str(Path(__file__).resolve().parents[1]/"tools/kernel-reference.py"))


class KernelReference(unittest.TestCase):
    def test_reference(self):
        ref = json.loads(tool["REFERENCE"].read_text(encoding="utf8"))
        self.assertEqual(len(ref["recipe_sha256"]), 10)
        self.assertEqual(ref["modules_count"], 1635)
        self.assertIsNone(ref["armada_commit"])
        for name, digest in ref["recipe_sha256"].items():
            self.assertEqual(Path(name).name,name)
            self.assertRegex(digest,r"^[0-9a-f]{64}$")

    def test_files(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d)
            (p/"A").write_bytes(b"hello")
            (p/"B").write_bytes(b"other")
            values = dict.fromkeys("ABC", hashlib.sha256(b"hello").hexdigest())
            self.assertEqual(tool["compare_files"](p,values),
                             {"A":"match","B":"different","C":"missing"})
            self.assertEqual(sorted(x.name for x in p.iterdir()),["A","B"])

    def test_modules(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d)
            (p/"kernel").mkdir()
            for name in ["z.ko","a.ko","modules.alias"]:
                (p/"kernel"/name).write_bytes(name.encode())
            n, digest = tool["module_summary"](p)
            lines = "".join(hashlib.sha256(x.encode()).hexdigest()+"  kernel/"+x+"\n"
                            for x in ("a.ko","z.ko"))
            self.assertEqual(n,2)
            self.assertEqual(digest,hashlib.sha256(lines.encode()).hexdigest())

    def test_wrong_release(self):
        with patch("platform.system",return_value="Linux"), patch("platform.release",return_value="other"):
            self.assertEqual(tool["running"]({"release":"ref"}),{"release":"different"})

    def test_extra_patch(self):
        with tempfile.TemporaryDirectory() as d:
            (Path(d)/"0999-extra.patch").write_bytes(b"")
            out = StringIO()
            with redirect_stdout(out), patch.object(sys,"argv",["tool","--recipe",d]):
                self.assertEqual(tool["main"](),1)
            self.assertEqual(json.loads(out.getvalue())["checks"]["0999-extra.patch"],"unexpected")
