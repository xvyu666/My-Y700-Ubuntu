import copy
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from tools import agent

TARGET = dict(model="Lenovo TB321FU", compatible="lenovo,tb321fu", architecture="aarch64",
              panels=["lenovo,tb321fu-kirby-csot"], kernel="test",
              partition_labels=dict(userdata=True, linux_esp=True, linxroot=True),
              root_is_linxroot=True)


class Handoff(unittest.TestCase):
    def test_android_never_writes(self):
        fields = {"ro.product.model":"TB321FU", "ro.product.device":"tablet",
                  **dict(zip(agent.KEYS, ["1","locked","green"]))}
        with patch.object(agent.device, "android", return_value=fields), patch.object(subprocess,"run") as run:
            result, code = agent.android()
            run.assert_not_called()
        self.assertEqual((code, result["next"], result["writes"]), (0, "stop_android", []))
        self.assertTrue(result["reports_locked_green"])

    def test_unknown_profile(self):
        self.assertTrue(all(agent.profile(TARGET).values()))
        for k,v in [("architecture","x86_64"), ("panels",["csot"]), ("root_is_linxroot",False),
                    ("partition_labels", {"userdata":True})]:
            self.assertFalse(all(agent.profile({**TARGET,k:v}).values()))
        self.assertFalse(agent.is_board("TB321FU2"))

    def test_no_command_in_inspect(self):
        with patch.object(agent,"assess",return_value=dict(blockers=[],status="ready")), \
             patch.object(subprocess,"run") as run:
            agent.operate("all","inspect")
            run.assert_not_called()

    def test_blocker_before_change(self):
        with patch.object(agent,"assess",return_value=dict(blockers=["session"],status="blocked")), \
             patch.object(subprocess,"run") as run:
            self.assertEqual(agent.operate("all","install")[1], 3)
            self.assertEqual(agent.operate("desktop","layout")[1], 3)
            run.assert_not_called()

    def test_install_verifies_again(self):
        ready = dict(blockers=[],status="ready",pending=["keyboard"])
        done = dict(blockers=[],status="files_verified",pending=[])
        with patch.object(agent,"assess",side_effect=[ready,done]), patch.object(subprocess,"run") as run:
            run.return_value.returncode = 0
            r, code = agent.operate("keyboard","install")
            self.assertEqual(run.call_args.args[0][-2:], ["install","keyboard"])
        self.assertEqual(code,0)
        self.assertEqual(r["next"], "save_work_and_relogin_manually")

    def test_incomplete_install(self):
        ready = dict(blockers=[],status="ready",pending=["sidebar"])
        with patch.object(agent,"assess",side_effect=[ready,copy.deepcopy(ready)]), \
             patch.object(subprocess,"run") as run:
            run.return_value.returncode = 0
            self.assertEqual(agent.operate("sidebar","install")[1],4)

    def test_layout_does_not_replace(self):
        done = dict(blockers=[],status="files_verified",pending=[],panels={"top":"occupied"})
        with patch.object(agent,"assess",return_value=done), patch.object(subprocess,"run") as run:
            self.assertEqual(agent.operate("desktop","layout")[0]["next"], "review_existing_panels")
            self.assertEqual(agent.operate("all","layout")[1],3)
            run.assert_not_called()

    def test_unmanaged_desktop(self):
        with tempfile.TemporaryDirectory() as d:
            home = Path(d).resolve()
            path = home/agent.app.BASE/"desktop/metrics"
            path.parent.mkdir(parents=True)
            path.write_bytes(b"old")
            state = agent.module_state(home, "desktop", False)
            self.assertEqual(state["state"],"unmanaged")
            self.assertEqual(path.read_bytes(), b"old")

    def test_live_legacy_service(self):
        def fake(*cmd):
            if "NameHasOwner" in cmd:
                return "b true"
            if cmd[-1] == "y700-side.service":
                return "enabled" if "is-enabled" in cmd else "active"
        with tempfile.TemporaryDirectory() as d, patch.object(agent, "read",side_effect=fake):
            state = agent.module_state(Path(d).resolve(),"sidebar",True)
            self.assertTrue(state["old_unit_active"])
            self.assertIn("existing_provider",state["blockers"])

    def test_reference_is_not_live_input(self):
        source = json.loads((agent.ROOT/"docs/reference.json").read_text(encoding="utf8"))
        self.assertFalse(source["automated_os_install"])
        observations = source["android_observations"]
        self.assertIsNone(observations[1]["device_state"])
        self.assertIsNone(observations[2]["flash_locked"])
        self.assertNotIn("reference.json",Path(agent.__file__).read_text(encoding="utf8"))
