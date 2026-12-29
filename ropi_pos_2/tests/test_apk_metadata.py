"""Standalone unit tests for pure-Python APK manifest (AXML) inspection."""

import hashlib
import io
import struct
import unittest
import zipfile
from pathlib import Path

from ropi_pos_2.apk_metadata import (
	EXPECTED_PACKAGE_NAME,
	inspect_apk_bytes,
	parse_apk_manifest,
)


def build_synthetic_apk(
	*,
	package_name: str = EXPECTED_PACKAGE_NAME,
	version_name: str = "1.2.3",
	version_code: int = 7,
	utf8: bool = True,
) -> bytes:
	"""Construct a minimal valid APK ZIP containing binary AXML AndroidManifest.xml."""
	strings = [
		"versionCode",
		"versionName",
		"package",
		"manifest",
		package_name,
		version_name,
	]
	res_ids = [0x0101021B, 0x0101021C]

	# Build string pool body
	encoded_strings = bytearray()
	offsets = []
	for item in strings:
		offsets.append(len(encoded_strings))
		if utf8:
			raw = item.encode("utf-8")
			encoded_strings.append(len(item))
			encoded_strings.append(len(raw))
			encoded_strings.extend(raw)
			encoded_strings.append(0)
		else:
			raw = item.encode("utf-16le")
			encoded_strings.extend(struct.pack("<H", len(item)))
			encoded_strings.extend(raw)
			encoded_strings.extend(b"\x00\x00")
	while len(encoded_strings) % 4 != 0:
		encoded_strings.append(0)

	sp_header_size = 28
	sp_strings_start = sp_header_size + len(strings) * 4
	sp_chunk_size = sp_strings_start + len(encoded_strings)
	sp_flags = (1 << 8) if utf8 else 0
	sp_chunk = bytearray()
	sp_chunk.extend(struct.pack("<HHI", 0x0001, sp_header_size, sp_chunk_size))
	sp_chunk.extend(struct.pack("<IIIII", len(strings), 0, sp_flags, sp_strings_start, 0))
	for off in offsets:
		sp_chunk.extend(struct.pack("<I", off))
	sp_chunk.extend(encoded_strings)

	# Resource ID map chunk
	rm_chunk = bytearray()
	rm_chunk.extend(struct.pack("<HHI", 0x0180, 8, 8 + len(res_ids) * 4))
	for rid in res_ids:
		rm_chunk.extend(struct.pack("<I", rid))

	# Start element <manifest> with 3 attributes
	attrs = bytearray()
	# package (index 2 -> string 4)
	attrs.extend(struct.pack("<iiiHBBI", -1, 2, 4, 8, 0, 0x03, 4))
	# android:versionCode (index 0 -> int value)
	attrs.extend(struct.pack("<iiiHBBI", -1, 0, -1, 8, 0, 0x10, version_code))
	# android:versionName (index 1 -> string 5)
	attrs.extend(struct.pack("<iiiHBBI", -1, 1, 5, 8, 0, 0x03, 5))

	se_header = struct.pack("<HHIii", 0x0102, 16, 16 + 20 + len(attrs), 1, -1)
	se_ext = struct.pack("<iiHHHHHH", -1, 3, 20, 20, 3, 0, 0, 0)
	se_chunk = se_header + se_ext + attrs

	body = bytes(sp_chunk) + bytes(rm_chunk) + bytes(se_chunk)
	axml = struct.pack("<HHI", 0x0003, 8, 8 + len(body)) + body

	buf = io.BytesIO()
	with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
		zf.writestr("AndroidManifest.xml", axml)
	return buf.getvalue()


class TestApkMetadata(unittest.TestCase):
	def test_inspect_synthetic_utf8_and_utf16_apks(self):
		for utf8 in (True, False):
			apk_bytes = build_synthetic_apk(
				package_name=EXPECTED_PACKAGE_NAME,
				version_name="1.1.1",
				version_code=3,
				utf8=utf8,
			)
			meta = inspect_apk_bytes(apk_bytes)
			self.assertTrue(meta["manifest_detected"])
			self.assertEqual(meta["package_name"], EXPECTED_PACKAGE_NAME)
			self.assertEqual(meta["version_name"], "1.1.1")
			self.assertEqual(meta["version_code"], 3)
			self.assertEqual(meta["size_bytes"], len(apk_bytes))
			self.assertEqual(meta["sha256"], hashlib.sha256(apk_bytes).hexdigest())

	def test_rejects_wrong_package_name(self):
		wrong_apk = build_synthetic_apk(package_name="id.posnext.print", version_name="2.0.0", version_code=9)
		with self.assertRaisesRegex(ValueError, "id.posnext.print"):
			inspect_apk_bytes(wrong_apk)

	def test_minimal_zip_stub_falls_back_gracefully(self):
		stub = b"PK\x03\x04\x14\x00\x00\x00\x00\x00minimal-stub"
		self.assertIsNone(parse_apk_manifest(stub))
		meta = inspect_apk_bytes(stub)
		self.assertFalse(meta["manifest_detected"])
		self.assertEqual(meta["size_bytes"], len(stub))
		self.assertEqual(meta["sha256"], hashlib.sha256(stub).hexdigest())

	def test_reads_built_release_apk_if_present(self):
		apk_path = (
			Path(__file__).resolve().parents[2]
			/ "android-capacitor/app/build/outputs/apk/release/app-release.apk"
		)
		if not apk_path.is_file():
			self.skipTest("app-release.apk not built")
		meta = inspect_apk_bytes(apk_path.read_bytes())
		self.assertTrue(meta["manifest_detected"])
		self.assertEqual(meta["package_name"], EXPECTED_PACKAGE_NAME)
		self.assertGreaterEqual(meta["version_code"], 1)
		self.assertTrue(meta["version_name"])


if __name__ == "__main__":
	unittest.main()
