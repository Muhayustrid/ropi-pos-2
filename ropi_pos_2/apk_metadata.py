"""Pure-Python Android APK manifest (AXML) inspector for ROPI POS 2 releases.

Uses only Python standard library modules (`hashlib`, `io`, `struct`, `zipfile`)
so APK metadata auto-extraction works identically on macOS, Docker, and Frappe
Cloud without requiring Android SDK (`aapt2`).
"""

import hashlib
import io
import struct
import zipfile

EXPECTED_PACKAGE_NAME = "id.ropi.pos2"
MAX_MANIFEST_BYTES = 2 * 1024 * 1024
MAX_VERSION_CODE = 2_147_483_647
MAX_VERSION_NAME_LENGTH = 64

_AXML_MAGIC_TYPE = 0x0003
_CHUNK_STRING_POOL = 0x0001
_CHUNK_RESOURCE_MAP = 0x0180
_CHUNK_START_ELEMENT = 0x0102
_ATTR_TYPE_STRING = 0x03
_ATTR_TYPE_INT_FIRST = 0x10
_ATTR_TYPE_INT_LAST = 0x1F
_RES_ID_VERSION_CODE = 0x0101021B
_RES_ID_VERSION_NAME = 0x0101021C
_STRING_POOL_UTF8_FLAG = 1 << 8


def inspect_apk_bytes(
	data: bytes,
	*,
	expected_package: str = EXPECTED_PACKAGE_NAME,
) -> dict:
	"""Return verified size, SHA-256, and optional AndroidManifest metadata."""
	if not isinstance(data, (bytes, bytearray)) or not data:
		raise ValueError("File APK tidak boleh kosong.")

	raw = bytes(data)
	size_bytes = len(raw)
	sha256 = hashlib.sha256(raw).hexdigest()
	manifest = parse_apk_manifest(raw)

	if manifest is None:
		return {
			"package_name": "",
			"version_name": "",
			"version_code": 0,
			"size_bytes": size_bytes,
			"sha256": sha256,
			"manifest_detected": False,
		}

	package_name = manifest["package_name"]
	if expected_package and package_name != expected_package:
		raise ValueError(
			f"APK ini milik aplikasi '{package_name or '-'}', bukan '{expected_package}'."
		)

	return {
		"package_name": package_name,
		"version_name": manifest["version_name"],
		"version_code": manifest["version_code"],
		"size_bytes": size_bytes,
		"sha256": sha256,
		"manifest_detected": True,
	}


def parse_apk_manifest(data: bytes) -> dict | None:
	"""Extract package_name, version_name, and version_code from an APK's AndroidManifest.xml.

	Returns None when the payload is not a complete APK ZIP archive containing
	AndroidManifest.xml (e.g. minimal ZIP test stubs). Raises ValueError when
	AndroidManifest.xml exists but is malformed or missing required fields.
	"""
	try:
		with zipfile.ZipFile(io.BytesIO(data)) as zf:
			try:
				info = zf.getinfo("AndroidManifest.xml")
			except KeyError:
				return None
			if info.file_size <= 0 or info.file_size > MAX_MANIFEST_BYTES:
				raise ValueError("AndroidManifest.xml di dalam APK tidak valid.")
			manifest_bytes = zf.read(info)
	except zipfile.BadZipFile:
		return None

	return parse_axml_manifest(manifest_bytes)


def parse_axml_manifest(data: bytes) -> dict:
	"""Parse root <manifest> attributes from Android binary XML (AXML) bytes."""
	if len(data) < 8:
		raise ValueError("AndroidManifest.xml di dalam APK rusak.")
	root_type, root_header_size, _root_size = struct.unpack_from("<HHI", data, 0)
	if root_type != _AXML_MAGIC_TYPE or root_header_size < 8:
		raise ValueError("Format AndroidManifest.xml di dalam APK tidak dikenali.")

	pos = root_header_size
	strings: list[str] = []
	res_ids: list[int] = []
	package_name = ""
	version_name = ""
	version_code = 0
	found_manifest = False

	while pos + 8 <= len(data):
		chunk_type, header_size, chunk_size = struct.unpack_from("<HHI", data, pos)
		if chunk_size < 8 or pos + chunk_size > len(data):
			break

		if chunk_type == _CHUNK_STRING_POOL:
			strings = _read_string_pool(data, pos, header_size, chunk_size)
		elif chunk_type == _CHUNK_RESOURCE_MAP:
			res_ids = _read_resource_map(data, pos, header_size, chunk_size)
		elif chunk_type == _CHUNK_START_ELEMENT:
			parsed = _read_manifest_element(data, pos, chunk_size, strings, res_ids)
			if parsed is not None:
				package_name, version_name, version_code = parsed
				found_manifest = True
				break

		pos += chunk_size

	if not found_manifest:
		raise ValueError("Tag <manifest> tidak ditemukan di dalam APK.")
	if not package_name:
		raise ValueError("Package name tidak ditemukan di AndroidManifest.xml APK.")
	if version_code < 1 or version_code > MAX_VERSION_CODE:
		raise ValueError("Version code di dalam APK tidak valid.")
	if not version_name or len(version_name) > MAX_VERSION_NAME_LENGTH:
		raise ValueError("Version name di dalam APK tidak valid.")

	return {
		"package_name": package_name,
		"version_name": version_name,
		"version_code": version_code,
	}


def _read_string_pool(data: bytes, pos: int, header_size: int, chunk_size: int) -> list[str]:
	if header_size < 28 or pos + 28 > len(data):
		return []
	str_count, _style_count, flags, str_start, _style_start = struct.unpack_from(
		"<IIIII", data, pos + 8
	)
	if str_count == 0 or pos + header_size + str_count * 4 > pos + chunk_size:
		return []

	is_utf8 = bool(flags & _STRING_POOL_UTF8_FLAG)
	offsets = struct.unpack_from(f"<{str_count}I", data, pos + header_size)
	pool_base = pos + str_start
	chunk_end = pos + chunk_size
	result: list[str] = []

	for rel_off in offsets:
		cursor = pool_base + rel_off
		if cursor >= chunk_end:
			result.append("")
			continue
		if is_utf8:
			# UTF-8 entries store UTF-16 char length (1-2 bytes), then UTF-8 byte length (1-2 bytes).
			first = data[cursor]
			cursor += 2 if (first & 0x80) else 1
			if cursor >= chunk_end:
				result.append("")
				continue
			len_b0 = data[cursor]
			if len_b0 & 0x80:
				if cursor + 1 >= chunk_end:
					result.append("")
					continue
				byte_len = ((len_b0 & 0x7F) << 8) | data[cursor + 1]
				cursor += 2
			else:
				byte_len = len_b0
				cursor += 1
			end = min(chunk_end, cursor + byte_len)
			result.append(data[cursor:end].decode("utf-8", errors="replace"))
		else:
			if cursor + 2 > chunk_end:
				result.append("")
				continue
			unit0 = struct.unpack_from("<H", data, cursor)[0]
			if unit0 & 0x8000:
				if cursor + 4 > chunk_end:
					result.append("")
					continue
				char_len = ((unit0 & 0x7FFF) << 16) | struct.unpack_from("<H", data, cursor + 2)[0]
				cursor += 4
			else:
				char_len = unit0
				cursor += 2
			end = min(chunk_end, cursor + char_len * 2)
			result.append(data[cursor:end].decode("utf-16le", errors="replace"))

	return result


def _read_resource_map(data: bytes, pos: int, header_size: int, chunk_size: int) -> list[int]:
	body_size = chunk_size - header_size
	if body_size < 4:
		return []
	count = body_size // 4
	return list(struct.unpack_from(f"<{count}I", data, pos + header_size))


def _read_manifest_element(
	data: bytes,
	pos: int,
	chunk_size: int,
	strings: list[str],
	res_ids: list[int],
) -> tuple[str, str, int] | None:
	if chunk_size < 36:
		return None
	_ns_idx, name_idx, attr_start, attr_size, attr_count = struct.unpack_from(
		"<iiHHH", data, pos + 16
	)
	tag_name = _string_at(strings, name_idx)
	if tag_name != "manifest":
		return None

	attr_pos = pos + 16 + attr_start
	chunk_end = pos + chunk_size
	package_name = ""
	version_name = ""
	version_code = 0

	for _ in range(attr_count):
		if attr_size < 20 or attr_pos + 20 > chunk_end:
			break
		_a_ns, a_name, a_raw, _a_size, _a_res0, a_type, a_data = struct.unpack_from(
			"<iiiHBBI", data, attr_pos
		)
		attr_pos += attr_size

		key = _string_at(strings, a_name)
		res_id = res_ids[a_name] if 0 <= a_name < len(res_ids) else 0

		if key == "package":
			package_name = _decode_string_attr(strings, a_type, a_data, a_raw).strip()
		elif res_id == _RES_ID_VERSION_CODE or key == "versionCode":
			if _ATTR_TYPE_INT_FIRST <= a_type <= _ATTR_TYPE_INT_LAST:
				version_code = int(a_data)
			else:
				raw_str = _decode_string_attr(strings, a_type, a_data, a_raw).strip()
				if raw_str.isdigit():
					version_code = int(raw_str)
		elif res_id == _RES_ID_VERSION_NAME or key == "versionName":
			version_name = _decode_string_attr(strings, a_type, a_data, a_raw).strip()

	return package_name, version_name, version_code


def _string_at(strings: list[str], index: int) -> str:
	if 0 <= index < len(strings):
		return strings[index]
	return ""


def _decode_string_attr(strings: list[str], attr_type: int, attr_data: int, raw_idx: int) -> str:
	if attr_type == _ATTR_TYPE_STRING:
		return _string_at(strings, attr_data)
	return _string_at(strings, raw_idx)
