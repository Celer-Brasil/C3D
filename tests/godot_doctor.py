"""O --doctor confere as ferramentas do CelerOS e, a parte, o que --android e --all precisam."""

import contextlib
import io
from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from platforms.godot import export  # noqa: E402

VERSION = "4.8.stable.official.6b1d9928d"


def executable(path, text):
    path.write_text("#!/bin/sh\n" + text + "\n")
    path.chmod(0o755)
    return path


class AndroidToolsTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.home = Path(self.tmp.name)
        self.env = dict(JAVA_HOME="", ANDROID_HOME=str(self.home / "Sdk"), XDG_DATA_HOME=str(self.home / "share"),
                        ANDROID_SDK_ROOT="", PATH="/sem/bin")

    def tools(self, version=VERSION):
        return {name: (ok, detail, hint) for name, ok, detail, hint in export.android_tools(version, self.env, self.home)}

    def test_nothing_installed(self):
        """Sem JDK, SDK, keystore e modelos: os quatro faltam, cada um com a sua dica."""
        tools = self.tools()
        self.assertEqual([name for name, (ok, _, _) in tools.items() if not ok],
                         ["JDK", "SDK Android", "Keystore de debug", "Templates Android"])
        self.assertIn("JAVA_HOME", tools["JDK"][2])
        self.assertIn("ANDROID_HOME", tools["SDK Android"][2])
        self.assertIn("Manage Export Templates", tools["Templates Android"][2])
        self.assertIn("4.8.stable", tools["Templates Android"][1])

    def test_everything_installed(self):
        jdk = self.home / "jdk"
        (jdk / "bin").mkdir(parents=True)
        executable(jdk / "bin/javac", "echo 'javac 21.0.2 2024-01-16 LTS' 1>&2")
        self.env["JAVA_HOME"] = str(jdk)
        sdk = self.home / "Sdk"
        (sdk / "platform-tools").mkdir(parents=True)
        (sdk / "platform-tools/adb").write_text("")
        (sdk / "build-tools/36.1.0").mkdir(parents=True)
        (sdk / "platforms/android-36").mkdir(parents=True)
        (self.home / ".android").mkdir()
        (self.home / ".android/debug.keystore").write_text("")
        templates = self.home / "share/godot/export_templates/4.8.stable"
        templates.mkdir(parents=True)
        (templates / "android_debug.apk").write_text("")
        tools = self.tools()
        self.assertEqual([name for name, (ok, _, _) in tools.items() if not ok], [])
        self.assertTrue(all(hint == "" for _, _, hint in tools.values()))
        self.assertIn("(javac 21)", tools["JDK"][1])
        self.assertIn("build-tools 36.1.0; platforms android-36", tools["SDK Android"][1])
        self.assertTrue(tools["Templates Android"][1].endswith("4.8.stable/android_debug.apk"))
        # A versao do editor escolhe a pasta dos modelos.
        self.assertFalse(self.tools("4.9.dev.20260101")["Templates Android"][0])

    def test_old_jdk_and_incomplete_sdk(self):
        jdk = self.home / "jdk"
        (jdk / "bin").mkdir(parents=True)
        executable(jdk / "bin/javac", "echo javac 11.0.21 1>&2")
        self.env["JAVA_HOME"] = str(jdk)
        sdk = self.home / "Sdk"
        (sdk / "platform-tools").mkdir(parents=True)
        (sdk / "platform-tools/adb").write_text("")
        tools = self.tools()
        self.assertEqual(tools["JDK"][0:1], (False,))
        self.assertIn("JDK 17", tools["JDK"][2])
        self.assertIn("javac 11", tools["JDK"][1])
        self.assertFalse(tools["SDK Android"][0])
        self.assertIn("Build-Tools ou Platforms", tools["SDK Android"][2])

    def test_env_beats_home(self):
        self.env["JAVA_HOME"] = str(self.home / "nenhum")
        self.assertFalse(self.tools()["JDK"][0])
        self.env["ANDROID_HOME"] = ""
        self.env["ANDROID_SDK_ROOT"] = str(self.home / "Outro")
        self.assertIn(str(self.home / "Outro"), self.tools()["SDK Android"][1])


class GdncToolTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.home = Path(self.tmp.name)
        self.env = dict(GDNC="", PATH="/sem/bin", XDG_DATA_HOME=str(self.home / "share"))

    def test_absent_present_and_wrong_version(self):
        """Sem GDNC falta com a dica; com ele, pronto se a versao for a do editor."""
        name, ok, detail, hint = export.gdnc_tool(None, VERSION, self.env, self.home)
        self.assertEqual((name, ok), ("GDNC", False))
        self.assertIn("GDNC", hint)
        bin_dir = self.home / "toolchain"
        bin_dir.mkdir()
        executable(bin_dir / "gdnc", "echo 4.8.stable.gdnc.6b1d9928d")
        self.env["GDNC"] = str(bin_dir / "gdnc")
        self.assertEqual(export.gdnc_tool(None, VERSION, self.env, self.home)[:2], ("GDNC", True))
        self.assertIn("(4.8.stable.gdnc.6b1d9928d)", export.gdnc_tool(None, VERSION, self.env, self.home)[2])
        self.assertIn("mesma versao", export.gdnc_tool(None, "4.9.stable.official.1", self.env, self.home)[3])
        # --gdnc vem antes da variavel.
        other = executable(self.home / "outro", "echo 4.9.stable.gdnc.1")
        self.assertFalse(export.gdnc_tool(other, VERSION, self.env, self.home)[1])


class DoctorTest(unittest.TestCase):
    def test_doctor_prints_both_groups(self):
        """GDNC é obrigatório para GDScript. O grupo Android é informativo."""
        tools = [("JDK", True, "ok", ""), ("Templates Android", False, "ausente", "instale os modelos")]
        out = io.StringIO()
        with tempfile.TemporaryDirectory() as tmp, \
                mock.patch.dict("os.environ", PATH=tmp, C3D_NODE="node"), \
                mock.patch("platforms.godot.build.sdk_path", return_value="/sdk"), \
                mock.patch("platforms.godot.build.toolchain", return_value="riscv32-esp-elf-gcc"), \
                mock.patch("platforms.godot.device.devices", return_value=[]), \
                mock.patch("platforms.godot.device.executable", return_value="celerctl"), \
                mock.patch.object(export, "android_tools", return_value=tools) as android, \
                mock.patch.object(export, "gdnc_tool", return_value=("GDNC", False, "ausente", "instale o GDNC")) as gdnc, \
                contextlib.redirect_stdout(out):
            executable(Path(tmp) / "godot", f"echo {VERSION}")
            executable(Path(tmp) / "node", "echo v22.0.0")
            executable(Path(tmp) / "c++", "exit 0")
            ready = export.doctor("godot", Path("/bin/gdnc"))
        text = out.getvalue()
        self.assertFalse(ready, text)
        self.assertIn("C3D DOCTOR: 7/8 ferramentas prontas", text)
        self.assertIn("C3D DOCTOR: Android para --android e --all: 1/2 itens prontos", text)
        self.assertIn("FALTA  GDNC", text)
        self.assertEqual(gdnc.call_args.args, (Path("/bin/gdnc"), android.call_args.args[0]))
        self.assertIn("FALTA  Templates Android    ausente", text)
        self.assertIn("-> instale os modelos", text)
        self.assertEqual(android.call_args.args[0], VERSION)


if __name__ == "__main__":
    unittest.main()
