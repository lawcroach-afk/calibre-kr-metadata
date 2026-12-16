"""Opt-in Calibre integration test (installed plugin, real DB).

Unlike the offline regression tests, this installs the built ZIP
into a throwaway Calibre config directory and drives the installed
plugin through tests/integration_driver.py under calibre-debug:
book add -> postadd hook -> candidate dialog -> cover/DB writes,
with the original sample files' SHA-256 compared before/after.
Disabling the hook, the menu wiring, or cover saving fails it.

Runs only when explicitly enabled and Calibre binaries are present:

    CALIBRE_KR_INTEGRATION=1 python -m pytest \
        tests/test_calibre_integration.py -q
    # binaries: CALIBRE_BIN_DIR=/path/to/calibre (optional),
    # otherwise calibre-debug/calibre-customize must be on PATH.

No network and no real API keys: the driver replaces the API client
with a recorded-shape fake inside the Calibre process.
"""
import ast
import hashlib
import importlib.util
import json
import os
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest
import zlib

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..")

def make_png(width=8, height=8, rgb=(200, 30, 30)):
    """Minimal valid truecolor PNG, built chunk by chunk.

    A hand-copied base64 1x1 PNG previously shipped with a corrupt
    IDAT (bad CRC / zlib check), which Calibre rejected as a cover.
    Generating the bytes keeps every chunk CRC correct by
    construction; the offline test below also validates them.
    """
    def chunk(tag, data):
        return (struct.pack(">I", len(data)) + tag + data
                + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF))
    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    raw = b"".join(b"\x00" + bytes(rgb) * width for _ in range(height))
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr)
            + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b""))


COVER_PNG = make_png()


def _load_samples_module():
    spec = importlib.util.spec_from_file_location(
        "test_device_regression", os.path.join(HERE, "test_device_regression.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _find_binary(name):
    bin_dir = os.environ.get("CALIBRE_BIN_DIR", "")
    if bin_dir:
        candidate = os.path.join(bin_dir, name)
        if os.path.isfile(candidate):
            return candidate
        candidate += ".exe"
        if os.path.isfile(candidate):
            return candidate
        return None
    return shutil.which(name)


def sha256(path):
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


class CalibreIntegrationTest(unittest.TestCase):
    def setUp(self):
        if os.environ.get("CALIBRE_KR_INTEGRATION") != "1":
            self.skipTest("set CALIBRE_KR_INTEGRATION=1 to run")
        self.calibre_debug = _find_binary("calibre-debug")
        self.calibre_customize = _find_binary("calibre-customize")
        if not self.calibre_debug or not self.calibre_customize:
            self.skipTest("calibre-debug/calibre-customize not found "
                          "(set CALIBRE_BIN_DIR)")

    def test_installed_plugin_end_to_end(self):
        samples = _load_samples_module()
        with tempfile.TemporaryDirectory() as tmp:
            epub = samples.make_epub(os.path.join(tmp, "sample.epub"))
            pdf = samples.make_pdf(os.path.join(tmp, "sample.pdf"))
            noisbn = samples.make_epub(os.path.join(tmp, "noisbn.epub"),
                                       isbn_text="")
            cover = os.path.join(tmp, "cover.png")
            with open(cover, "wb") as f:
                f.write(COVER_PNG)
            originals = {p: sha256(p) for p in (epub, pdf, noisbn)}

            # Build and install the ZIP into a throwaway config dir.
            subprocess.run([sys.executable,
                            os.path.join(ROOT, "tools", "build_zip.py")],
                           check=True, capture_output=True, text=True)
            zip_path = os.path.join(ROOT, "dist", "calibre_kr_metadata.zip")
            env = dict(os.environ,
                       CALIBRE_CONFIG_DIRECTORY=os.path.join(tmp, "config"),
                       QT_QPA_PLATFORM="offscreen")
            subprocess.run([self.calibre_customize, "--add-plugin", zip_path],
                           check=True, capture_output=True, text=True, env=env)

            library = os.path.join(tmp, "library")
            os.makedirs(library)
            proc = subprocess.run(
                [self.calibre_debug, "-e",
                 os.path.join(HERE, "integration_driver.py"), "--",
                 epub, pdf, noisbn, cover, library],
                capture_output=True, text=True, env=env, timeout=300)
            self.assertEqual(
                proc.returncode, 0,
                "integration driver failed:\n" + proc.stdout + proc.stderr)
            facts = json.loads(proc.stdout.strip().splitlines()[-1])
            self.assertTrue(facts["epub_applied"])
            self.assertTrue(facts["pdf_applied"])
            self.assertTrue(facts["existing_preserved"])
            self.assertGreaterEqual(facts["candidates_stashed"], 1)
            self.assertGreaterEqual(facts["dialog_rows"], 1)
            self.assertTrue(facts["candidate_applied"])

            # Originals untouched by add/lookup/apply.
            for path, digest in originals.items():
                self.assertEqual(sha256(path), digest, path)


class SyntheticCoverPngTest(unittest.TestCase):
    """The synthetic cover must be a structurally valid PNG: correct
    signature, chunk CRCs, and a decompressible IDAT scanline block.
    Calibre 9.20 rejected the previous hand-copied bytes."""

    def test_cover_png_is_valid(self):
        data = COVER_PNG
        self.assertEqual(data[:8], b"\x89PNG\r\n\x1a\n")
        pos, idat, ihdr = 8, b"", None
        while pos < len(data):
            (length,) = struct.unpack(">I", data[pos:pos + 4])
            tag = data[pos + 4:pos + 8]
            body = data[pos + 8:pos + 8 + length]
            (crc,) = struct.unpack(
                ">I", data[pos + 8 + length:pos + 12 + length])
            self.assertEqual(crc, zlib.crc32(tag + body) & 0xFFFFFFFF,
                             tag)
            if tag == b"IHDR":
                ihdr = struct.unpack(">IIBBBBB", body)
            elif tag == b"IDAT":
                idat += body
            pos += 12 + length
        self.assertEqual(pos, len(data))
        width, height, depth, color_type = ihdr[:4]
        self.assertEqual((depth, color_type), (8, 2))
        raw = zlib.decompress(idat)  # raises on corrupt data
        self.assertEqual(len(raw), height * (1 + width * 3))


class IntegrationDriverSourceTest(unittest.TestCase):
    """Offline guard: the driver must stay syntactically valid, check
    the wiring whose removal the offline tests cannot see, and do so
    through the real add/toolbar paths with checks that survive
    python -O (Portable calibre-debug strips assert)."""

    def test_driver_compiles_and_checks_wiring(self):
        path = os.path.join(HERE, "integration_driver.py")
        source = open(path, encoding="utf-8").read()
        tree = compile(source, path, "exec", ast.PyCF_ONLY_AST)
        # No bare assert anywhere: -O would silently drop the check.
        asserts = [n for n in ast.walk(tree) if isinstance(n, ast.Assert)]
        self.assertEqual(asserts, [],
                         "driver must use check(), not assert (-O strips it)")
        for needle in ("find_plugin", "isinstance(plugin, FileTypePlugin)",
                       "isinstance(plugin, InterfaceActionBase)",
                       "run_hooks=True", "load_actual_plugin",
                       "do_genesis()", "widgetForAction",
                       "button.click()", "api.cover(",
                       'os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")'):
            self.assertIn(needle, source)
        # The hook and dialog must be reached through Calibre/the
        # toolbar, never by calling them directly from the driver.
        for forbidden in ("plugin.postadd(", "plugin.postimport(",
                          "review.show_dialog(", "review.genesis(",
                          "object.__new__"):
            self.assertNotIn(forbidden, source)


if __name__ == "__main__":
    unittest.main()
