"""Self-hosted OTA web bundle and APK release distribution APIs for ROPI POS 2."""

import hashlib
import json
import os
import re
from pathlib import Path
from uuid import uuid4

import frappe
from frappe.utils import cint, now_datetime

from ropi_pos_2.api.common import optional_str, parse_flag, parse_optional_int, require_str
from ropi_pos_2.apk_metadata import inspect_apk_bytes
from ropi_pos_2.security import get_user_access, require_global_admin

APK_RELEASE_DOCTYPE = "POS 2 APK Release"
MAX_APK_BYTES = 32 * 1024 * 1024
MAX_OTA_ZIP_BYTES = 16 * 1024 * 1024

_MAX_VERSION_NAME_LENGTH = 64
_MAX_RELEASE_NOTES_LENGTH = 2000
_MAX_VERSION_CODE = 2_147_483_647
_BUNDLE_ID_RE = re.compile(r"^[0-9a-f]{16}$")
_SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
_INT_STR_RE = re.compile(r"^[+-]?\d+$")
_ZIP_MAGIC = b"PK\x03\x04"
_UPLOAD_SAVEPOINT = "pos2_upload_apk"


@frappe.whitelist(methods=["GET"])
def check_ota_update() -> dict | None:
	"""Return the verified OTA web bundle manifest, or explicit null."""
	_no_store()
	_require_active_pos2_user()
	manifest, _bundle_path = _load_verified_manifest()
	if not manifest:
		# Frappe drops `message` when returning None; set explicitly for {"message": null}.
		frappe.local.response["message"] = None
		return None
	return manifest


@frappe.whitelist(methods=["GET"])
def download_ota_bundle(bundle_id: str) -> None:
	"""Stream the current verified OTA web bundle archive."""
	_no_store()
	_require_active_pos2_user()
	requested = bundle_id.strip().lower() if isinstance(bundle_id, str) else ""
	if not _BUNDLE_ID_RE.fullmatch(requested):
		frappe.throw("OTA bundle_id tidak valid.", frappe.ValidationError)

	manifest, bundle_path = _load_verified_manifest()
	if not manifest or not bundle_path or manifest["bundle_id"] != requested:
		frappe.throw(
			"Bundel pembaruan web ini sudah tidak berlaku. Silakan periksa pembaruan kembali.",
			frappe.ValidationError,
		)

	with open(bundle_path, "rb") as fh:
		content = fh.read(MAX_OTA_ZIP_BYTES + 1)

	if len(content) != manifest["size_bytes"]:
		frappe.throw(
			"Bundel OTA yang dipublikasikan gagal melewati pemeriksaan integritas.",
			frappe.ValidationError,
		)
	if hashlib.sha256(content).hexdigest() != manifest["sha256"]:
		frappe.throw(
			"Bundel OTA yang dipublikasikan gagal melewati pemeriksaan integritas.",
			frappe.ValidationError,
		)

	frappe.local.response.filename = f"ropi-pos-2-ota-{requested}.zip"
	frappe.local.response.filecontent = content
	frappe.local.response.type = "download"
	frappe.local.response.content_type = "application/zip"
	frappe.local.response.display_content_as = "attachment"


@frappe.whitelist(methods=["GET"])
def check_apk_update(current_version_code: bool | int | str | None = None) -> dict:
	"""Return minimum supported APK policy and latest published APK release summary."""
	_no_store()
	_require_active_pos2_user()

	raw_min = frappe.db.get_single_value("POS 2 Settings", "min_supported_apk_version_code")
	min_supported = max(1, cint(raw_min or 1))
	parsed_current = _parse_optional_positive_int(current_version_code, "current_version_code")
	force_update = parsed_current is not None and parsed_current < min_supported

	release = _current_published_release()
	if not release:
		return {
			"min_supported_apk_version_code": min_supported,
			"force_update": force_update,
			"release": None,
		}

	return {
		"min_supported_apk_version_code": min_supported,
		"force_update": force_update,
		"release": {
			"name": release.name,
			"version_name": _checked_version_name(release),
			"version_code": cint(release.version_code),
			"size_bytes": _checked_apk_size(release),
			"sha256": _checked_sha256(release),
			"min_ota_compatible": cint(release.min_ota_compatible),
			"release_notes": release.release_notes or "",
			"published_at": str(release.published_at) if release.published_at else None,
		},
	}


@frappe.whitelist(methods=["GET"])
def download_apk(version_code: bool | int | str) -> None:
	"""Stream the current latest published APK release as raw bytes."""
	_no_store()
	_require_active_pos2_user()

	requested = _parse_positive_int(version_code, "version_code")
	release = _current_published_release()
	if not release or cint(release.version_code) != requested:
		frappe.throw(
			"Pembaruan APK ini sudah tidak berlaku. Silakan periksa pembaruan kembali.",
			frappe.ValidationError,
		)

	expected_size = _checked_apk_size(release)
	expected_sha256 = _checked_sha256(release)
	path = _validate_attached_apk(release.name, release.apk_file)
	content = _read_private_apk(path)
	if len(content) != expected_size or hashlib.sha256(content).hexdigest() != expected_sha256:
		frappe.throw(
			"File APK yang dipublikasikan gagal melewati pemeriksaan integritas.",
			frappe.ValidationError,
		)

	frappe.local.response.filename = f"ropi-pos-2-{requested}.apk"
	frappe.local.response.filecontent = content
	frappe.local.response.type = "download"
	frappe.local.response.content_type = "application/vnd.android.package-archive"
	frappe.local.response.display_content_as = "attachment"


@frappe.whitelist(methods=["GET", "POST"])
def list_apk_releases() -> list:
	"""List all APK release records ordered by version_code descending."""
	_no_store()
	_require_global_admin()

	rows = frappe.get_all(
		APK_RELEASE_DOCTYPE,
		fields=[
			"name",
			"version_name",
			"version_code",
			"apk_file",
			"size_bytes",
			"sha256",
			"min_ota_compatible",
			"release_notes",
			"is_published",
			"published_at",
			"creation",
			"modified",
		],
		order_by="version_code desc",
		limit=0,
	)
	return [_serialize_apk_release(row) for row in rows]


@frappe.whitelist(methods=["POST"])
def inspect_apk_file(file_url: str | None = None) -> dict:
	"""Inspect an uploaded or attached private APK and return auto-detected release metadata."""
	_no_store()
	_require_global_admin()

	clean_url = (file_url or "").strip() if isinstance(file_url, str) else ""
	if clean_url:
		disk_path = _resolve_private_apk_for_inspection(clean_url)
		data = _read_private_apk(disk_path)
	else:
		data = _read_uploaded_apk()

	try:
		meta = inspect_apk_bytes(data)
	except ValueError as exc:
		frappe.throw(str(exc), frappe.ValidationError)

	already_exists = False
	if meta["version_code"] > 0:
		already_exists = bool(
			frappe.db.exists(APK_RELEASE_DOCTYPE, {"version_code": meta["version_code"]})
		)
	return {**meta, "already_exists": already_exists}


@frappe.whitelist(methods=["POST"])
def upload_apk_release(
	version_name: str | None = None,
	version_code: bool | int | str | None = None,
	min_ota_compatible: bool | int | str = 0,
	release_notes: str | None = "",
	publish: bool | int | str = 0,
) -> dict:
	"""Upload a private APK release (auto-reading version metadata from APK) and optionally publish."""
	_no_store()
	_require_global_admin()

	data = _read_uploaded_apk()
	try:
		meta = inspect_apk_bytes(data)
	except ValueError as exc:
		frappe.throw(str(exc), frappe.ValidationError)

	has_explicit_name = version_name is not None and not (
		isinstance(version_name, str) and not version_name.strip()
	)
	has_explicit_code = version_code is not None and not (
		isinstance(version_code, str) and not version_code.strip()
	)

	if has_explicit_name:
		clean_version_name = _validate_version_name(version_name)
	elif meta["manifest_detected"]:
		clean_version_name = _validate_version_name(meta["version_name"])
	else:
		clean_version_name = _validate_version_name(version_name)

	if has_explicit_code:
		clean_version_code = _parse_positive_int(version_code, "Version code")
		if meta["manifest_detected"] and clean_version_code != meta["version_code"]:
			frappe.throw(
				f"Version code ({clean_version_code}) tidak cocok dengan APK ({meta['version_code']}).",
				frappe.ValidationError,
			)
	elif meta["manifest_detected"]:
		clean_version_code = _parse_positive_int(meta["version_code"], "Version code")
	else:
		clean_version_code = _parse_positive_int(version_code, "Version code")

	clean_min_ota = parse_optional_int(min_ota_compatible, "Min OTA compatible", default=0)
	if clean_min_ota < 0 or clean_min_ota > _MAX_VERSION_CODE:
		frappe.throw(
			f"Min OTA compatible harus di antara 0 dan {_MAX_VERSION_CODE}.",
			frappe.ValidationError,
		)
	clean_notes = "" if release_notes is None else (optional_str(release_notes, "Catatan rilis") or "")
	if len(clean_notes) > _MAX_RELEASE_NOTES_LENGTH:
		frappe.throw(
			f"Catatan rilis maksimal {_MAX_RELEASE_NOTES_LENGTH} karakter.",
			frappe.ValidationError,
		)
	should_publish = bool(parse_flag(publish, "Publikasikan langsung"))

	if frappe.db.exists(APK_RELEASE_DOCTYPE, {"version_code": clean_version_code}):
		frappe.throw(
			f"Version code {clean_version_code} sudah terdaftar.",
			frappe.ValidationError,
		)

	sha256 = meta["sha256"]
	size_bytes = meta["size_bytes"]
	safe_name = f"ropi-pos-2-v{clean_version_code}-{uuid4().hex[:12]}.apk"
	saved_path: Path | None = None

	frappe.db.savepoint(_UPLOAD_SAVEPOINT)
	try:
		doc = frappe.get_doc(
			{
				"doctype": APK_RELEASE_DOCTYPE,
				"version_name": clean_version_name,
				"version_code": clean_version_code,
				"min_ota_compatible": clean_min_ota,
				"release_notes": clean_notes,
				"is_published": 0,
			}
		).insert(ignore_permissions=True)

		# Bypass content-hash dedup so each release owns an isolated private File row.
		file_doc = frappe.get_doc(
			{
				"doctype": "File",
				"file_name": safe_name,
				"is_private": 1,
				"attached_to_doctype": APK_RELEASE_DOCTYPE,
				"attached_to_name": doc.name,
				"attached_to_field": "apk_file",
				"content": data,
			}
		)
		file_doc.flags.new_file = True
		# _read_uploaded_apk() enforces MAX_APK_BYTES (32 MiB), above Frappe's 25 MiB default.
		file_doc.flags.skip_file_size_check = True
		file_doc.set_file_type()
		file_doc.save_file(content=data, ignore_existing_file_check=True)
		saved_path = _private_disk_path(file_doc.file_url)
		file_doc.flags.copy_from_existing_file = True
		file_doc.insert(ignore_permissions=True)
		# Reset owner so revoked users cannot retain access via Frappe's doc.owner == user check.
		file_doc.db_set("owner", "Administrator", update_modified=False)

		doc.apk_file = file_doc.file_url
		doc.sha256 = sha256
		doc.size_bytes = size_bytes
		if should_publish:
			doc.is_published = 1
			doc.published_at = now_datetime()
		doc.save(ignore_permissions=True)
	except Exception:
		frappe.db.rollback(save_point=_UPLOAD_SAVEPOINT)
		if saved_path is not None and (saved_path.exists() or saved_path.is_symlink()):
			saved_path.unlink()
		raise

	return _serialize_apk_release(doc)


@frappe.whitelist(methods=["POST"])
def publish_apk_release(name: str) -> dict:
	"""Verify and publish a draft APK release."""
	_no_store()
	_require_global_admin()

	clean_name = require_str(name, "ID rilis APK")
	rows = frappe.db.sql(
		f"SELECT name, version_name, version_code, apk_file, sha256, size_bytes, "
		f"min_ota_compatible, release_notes, is_published, published_at, creation, modified "
		f"FROM `tab{APK_RELEASE_DOCTYPE}` WHERE name = %s FOR UPDATE",
		(clean_name,),
		as_dict=True,
	)
	if not rows:
		frappe.throw(f"Rilis APK '{clean_name}' tidak ditemukan.", frappe.DoesNotExistError)
	row = rows[0]
	if cint(row.is_published) == 1:
		frappe.throw("Rilis APK ini sudah dipublikasikan.", frappe.ValidationError)

	_checked_version_name(row)
	if cint(row.version_code) <= 0:
		frappe.throw("Version code harus lebih dari 0.", frappe.ValidationError)
	if cint(row.min_ota_compatible) < 0:
		frappe.throw("Min OTA compatible tidak boleh bernilai negatif.", frappe.ValidationError)
	expected_size = _checked_apk_size(row)
	expected_sha256 = _checked_sha256(row)
	path = _validate_attached_apk(row.name, row.apk_file, for_update=True)
	content = _read_private_apk(path)
	if len(content) != expected_size or hashlib.sha256(content).hexdigest() != expected_sha256:
		frappe.throw(
			"File APK terlampir gagal melewati pemeriksaan integritas.",
			frappe.ValidationError,
		)

	published_at = now_datetime()
	frappe.db.set_value(
		APK_RELEASE_DOCTYPE,
		row.name,
		{"is_published": 1, "published_at": published_at},
	)
	row.is_published = 1
	row.published_at = published_at
	row.modified = frappe.db.get_value(APK_RELEASE_DOCTYPE, row.name, "modified") or published_at
	return _serialize_apk_release(row)


@frappe.whitelist(methods=["POST"])
def delete_apk_release(name: str) -> dict:
	"""Delete an unpublished draft APK release and cascade its attached private File."""
	_no_store()
	_require_global_admin()

	clean_name = require_str(name, "ID rilis APK")
	rows = frappe.db.sql(
		f"SELECT name, is_published, apk_file FROM `tab{APK_RELEASE_DOCTYPE}` WHERE name = %s FOR UPDATE",
		(clean_name,),
		as_dict=True,
	)
	if not rows:
		frappe.throw(f"Rilis APK '{clean_name}' tidak ditemukan.", frappe.DoesNotExistError)
	row = rows[0]
	if cint(row.is_published) == 1:
		frappe.throw(
			"Rilis APK yang sudah dipublikasikan tidak dapat dihapus.",
			frappe.ValidationError,
		)

	attached_rows = frappe.db.sql(
		"SELECT file_url FROM `tabFile` "
		"WHERE attached_to_doctype = %s AND attached_to_name = %s FOR UPDATE",
		(APK_RELEASE_DOCTYPE, clean_name),
		as_dict=True,
	)
	candidate_urls = list(
		dict.fromkeys(
			url for url in [row.apk_file, *(r.file_url for r in attached_rows)] if url
		)
	)
	cleanup_targets: list[tuple[str, Path]] = []
	for file_url in candidate_urls:
		disk_path = _private_disk_path(file_url)
		if disk_path is not None:
			cleanup_targets.append((file_url, disk_path))

	frappe.delete_doc(APK_RELEASE_DOCTYPE, clean_name, ignore_permissions=True)

	# Frappe's File._delete_file_on_disk skips unlinking if another File shares content_hash,
	# even when file_url is unique; unlink after commit once no File row references file_url.
	for file_url, disk_path in cleanup_targets:
		def _unlink_unreferenced_apk(url: str = file_url, path: Path = disk_path) -> None:
			if frappe.db.exists("File", {"file_url": url}):
				return
			private_root = Path(frappe.get_site_path("private", "files")).resolve()
			if path.is_symlink() or path.resolve().parent != private_root:
				return
			if path.is_file():
				path.unlink()

		frappe.db.after_commit.add(_unlink_unreferenced_apk)

	return {"ok": True, "deleted": clean_name}


def _ota_dir() -> str:
	return frappe.get_app_path("ropi_pos_2", "public", "ota")


def _load_verified_manifest() -> tuple[dict | None, str | None]:
	ota_root = os.path.realpath(_ota_dir())
	manifest_candidate = os.path.join(ota_root, "manifest.json")
	bundle_candidate = os.path.join(ota_root, "bundle.zip")
	if os.path.islink(manifest_candidate) or os.path.islink(bundle_candidate):
		return None, None
	manifest_path = os.path.realpath(manifest_candidate)
	bundle_path = os.path.realpath(bundle_candidate)
	if os.path.dirname(manifest_path) != ota_root or os.path.dirname(bundle_path) != ota_root:
		return None, None
	if not os.path.isfile(manifest_path) or not os.path.isfile(bundle_path):
		return None, None

	try:
		with open(manifest_path, encoding="utf-8") as fh:
			raw = json.load(fh)
	except Exception:
		return None, None
	if not isinstance(raw, dict):
		return None, None

	bundle_id = raw.get("bundle_id")
	content_hash = raw.get("content_hash")
	sha256 = raw.get("sha256")
	version_name = raw.get("version_name")
	min_apk = raw.get("min_apk_version_code")
	size_bytes = raw.get("size_bytes")

	if not (
		isinstance(bundle_id, str)
		and isinstance(content_hash, str)
		and isinstance(sha256, str)
		and isinstance(version_name, str)
		and isinstance(min_apk, int)
		and not isinstance(min_apk, bool)
		and isinstance(size_bytes, int)
		and not isinstance(size_bytes, bool)
	):
		return None, None

	clean_bundle_id = bundle_id.strip().lower()
	clean_content_hash = content_hash.strip().lower()
	clean_sha256 = sha256.strip().lower()
	clean_version_name = version_name.strip()

	if (
		not _BUNDLE_ID_RE.fullmatch(clean_bundle_id)
		or not _SHA256_RE.fullmatch(clean_content_hash)
		or not _SHA256_RE.fullmatch(clean_sha256)
		or not clean_version_name
		or len(clean_version_name) > _MAX_VERSION_NAME_LENGTH
		or min_apk < 1
		or min_apk > _MAX_VERSION_CODE
		or size_bytes < 1
		or size_bytes > MAX_OTA_ZIP_BYTES
	):
		return None, None

	if os.path.getsize(bundle_path) != size_bytes:
		return None, None

	return (
		{
			"bundle_id": clean_bundle_id,
			"content_hash": clean_content_hash,
			"version_name": clean_version_name,
			"min_apk_version_code": min_apk,
			"size_bytes": size_bytes,
			"sha256": clean_sha256,
		},
		bundle_path,
	)


def _current_published_release():
	rows = frappe.db.sql(
		f"SELECT name, version_name, version_code, apk_file, size_bytes, sha256, "
		f"min_ota_compatible, release_notes, published_at "
		f"FROM `tab{APK_RELEASE_DOCTYPE}` "
		"WHERE is_published = 1 AND version_code > 0 "
		"ORDER BY version_code DESC LIMIT 1",
		as_dict=True,
	)
	return rows[0] if rows else None


def _require_active_pos2_user() -> dict:
	user = frappe.session.user
	if not user or user == "Guest":
		frappe.throw("Autentikasi diperlukan.", frappe.AuthenticationError)
	if user != "Administrator" and not cint(frappe.db.get_value("User", user, "enabled")):
		frappe.throw("Akun pengguna sedang dinonaktifkan.", frappe.PermissionError)
	access = get_user_access(user)
	if not access:
		frappe.throw("Anda tidak memiliki akses POS 2.", frappe.PermissionError)
	return access


def _require_global_admin() -> dict:
	user = frappe.session.user
	if not user or user == "Guest":
		frappe.throw("Autentikasi diperlukan.", frappe.AuthenticationError)
	if user != "Administrator" and not cint(frappe.db.get_value("User", user, "enabled")):
		frappe.throw("Akun pengguna sedang dinonaktifkan.", frappe.PermissionError)
	return require_global_admin(user)


def _no_store() -> None:
	headers = getattr(frappe.local, "response_headers", None)
	if headers is None:
		headers = {}
		frappe.local.response_headers = headers
	headers["Cache-Control"] = "no-store"


def _parse_positive_int(value, label: str) -> int:
	if isinstance(value, bool):
		frappe.throw(f"{label} harus berupa bilangan bulat positif.", frappe.ValidationError)
	if isinstance(value, int):
		parsed = value
	elif isinstance(value, str):
		cleaned = value.strip()
		if not _INT_STR_RE.fullmatch(cleaned):
			frappe.throw(f"{label} harus berupa bilangan bulat positif.", frappe.ValidationError)
		try:
			parsed = int(cleaned)
		except ValueError:
			frappe.throw(f"{label} harus berupa bilangan bulat positif.", frappe.ValidationError)
	else:
		frappe.throw(f"{label} harus berupa bilangan bulat positif.", frappe.ValidationError)
	if parsed < 1 or parsed > _MAX_VERSION_CODE:
		frappe.throw(f"{label} harus berupa bilangan bulat positif.", frappe.ValidationError)
	return parsed


def _parse_optional_positive_int(value, label: str) -> int | None:
	if value is None or (isinstance(value, str) and not value.strip()):
		return None
	return _parse_positive_int(value, label)


def _validate_version_name(value) -> str:
	cleaned = require_str(value, "Nama versi")
	if len(cleaned) > _MAX_VERSION_NAME_LENGTH:
		frappe.throw(
			f"Nama versi maksimal {_MAX_VERSION_NAME_LENGTH} karakter.",
			frappe.ValidationError,
		)
	return cleaned


def _checked_version_name(release) -> str:
	version_name = (release.version_name or "").strip()
	if not version_name or len(version_name) > _MAX_VERSION_NAME_LENGTH:
		frappe.throw(
			"Data rilis APK yang dipublikasikan tidak valid.",
			frappe.ValidationError,
		)
	return version_name


def _checked_apk_size(release) -> int:
	size = cint(release.size_bytes)
	if size < 1 or size > MAX_APK_BYTES:
		frappe.throw(
			"Ukuran rilis APK tidak valid.",
			frappe.ValidationError,
		)
	return size


def _checked_sha256(release) -> str:
	sha256 = (release.sha256 or "").strip().lower()
	if not _SHA256_RE.fullmatch(sha256):
		frappe.throw(
			"Checksum SHA256 rilis APK tidak valid.",
			frappe.ValidationError,
		)
	return sha256


def _read_uploaded_apk() -> bytes:
	request = getattr(frappe, "request", None)
	upload = request.files.get("file") if request and getattr(request, "files", None) else None
	if upload is None:
		frappe.throw("File APK wajib dikirim pada field 'file'.", frappe.ValidationError)

	raw_filename = require_str(upload.filename or "", "Nama file APK")
	if (
		"\x00" in raw_filename
		or "/" in raw_filename
		or "\\" in raw_filename
		or raw_filename in (".", "..")
	):
		frappe.throw("Nama file APK tidak valid.", frappe.ValidationError)
	if not raw_filename.lower().endswith(".apk"):
		frappe.throw("File yang diunggah wajib berekstensi .apk.", frappe.ValidationError)

	content = upload.read(MAX_APK_BYTES + 1)
	if not isinstance(content, (bytes, bytearray)) or len(content) == 0:
		frappe.throw("File APK tidak boleh kosong.", frappe.ValidationError)
	data = bytes(content)
	if len(data) > MAX_APK_BYTES:
		frappe.throw(
			f"Ukuran file APK melebihi batas maksimum ({MAX_APK_BYTES} byte).",
			frappe.ValidationError,
		)
	if not data.startswith(_ZIP_MAGIC):
		frappe.throw("Isi file bukan arsip APK/ZIP yang valid.", frappe.ValidationError)
	return data


def _validate_attached_apk(release_name: str, apk_file: str | None, *, for_update: bool = False) -> str:
	file_url = (apk_file or "").strip()
	if not file_url.startswith("/private/files/"):
		frappe.throw(
			"File APK harus disimpan di folder file privat situs.",
			frappe.ValidationError,
		)
	relative = file_url.removeprefix("/private/files/")
	if not relative or "\x00" in relative or "/" in relative or "\\" in relative or relative in (".", ".."):
		frappe.throw(
			"URL file APK tidak valid.",
			frappe.ValidationError,
		)
	if for_update:
		has_release_share = bool(
			frappe.db.sql(
				"SELECT 1 FROM `tabDocShare` WHERE share_doctype = %s AND share_name = %s LIMIT 1 FOR UPDATE",
				(APK_RELEASE_DOCTYPE, release_name),
			)
		)
	else:
		has_release_share = bool(
			frappe.db.exists("DocShare", {"share_doctype": APK_RELEASE_DOCTYPE, "share_name": release_name})
		)
	if has_release_share:
		frappe.throw("Rilis APK tidak boleh dibagikan melalui DocShare.", frappe.ValidationError)

	if for_update:
		files = frappe.db.sql(
			"SELECT name, is_private, file_url, file_name, attached_to_doctype, attached_to_name "
			"FROM `tabFile` WHERE file_url = %s FOR UPDATE",
			(file_url,),
			as_dict=True,
		)
	else:
		files = frappe.get_all(
			"File",
			filters={"file_url": file_url},
			fields=["name", "is_private", "file_url", "file_name", "attached_to_doctype", "attached_to_name"],
		)
	if not files:
		frappe.throw("Lampiran file APK tidak ditemukan.", frappe.ValidationError)

	for file_row in files:
		if not cint(file_row.is_private):
			frappe.throw("Lampiran file APK wajib bersifat privat.", frappe.ValidationError)
		if for_update:
			has_file_share = bool(
				frappe.db.sql(
					"SELECT 1 FROM `tabDocShare` WHERE share_doctype = 'File' AND share_name = %s LIMIT 1 FOR UPDATE",
					(file_row.name,),
				)
			)
		else:
			has_file_share = bool(
				frappe.db.exists("DocShare", {"share_doctype": "File", "share_name": file_row.name})
			)
		if has_file_share:
			frappe.throw("Lampiran file APK tidak boleh dibagikan melalui DocShare.", frappe.ValidationError)
		if file_row.attached_to_doctype != APK_RELEASE_DOCTYPE or file_row.attached_to_name != release_name:
			frappe.throw("Lampiran file APK bukan milik rilis ini.", frappe.ValidationError)
		if not (file_row.file_name or "").lower().endswith(".apk"):
			frappe.throw("Lampiran harus berupa file .apk.", frappe.ValidationError)

	private_root = os.path.realpath(frappe.get_site_path("private", "files"))
	candidate = os.path.join(private_root, relative)
	if os.path.islink(candidate):
		frappe.throw("File APK tidak valid.", frappe.ValidationError)
	resolved = os.path.realpath(candidate)
	if os.path.dirname(resolved) != private_root:
		frappe.throw(
			"File APK harus berada di dalam folder file privat situs.",
			frappe.ValidationError,
		)
	if not os.path.isfile(resolved):
		frappe.throw("Lampiran file APK tidak ditemukan.", frappe.ValidationError)
	return resolved


def _read_private_apk(path: str) -> bytes:
	if os.path.getsize(path) > MAX_APK_BYTES:
		frappe.throw(
			f"Ukuran file APK melebihi batas maksimum ({MAX_APK_BYTES} byte).",
			frappe.ValidationError,
		)
	with open(path, "rb") as fh:
		content = fh.read(MAX_APK_BYTES + 1)
	if len(content) > MAX_APK_BYTES:
		frappe.throw(
			f"Ukuran file APK melebihi batas maksimum ({MAX_APK_BYTES} byte).",
			frappe.ValidationError,
		)
	if not content:
		frappe.throw("Lampiran file APK kosong.", frappe.ValidationError)
	if not content.startswith(_ZIP_MAGIC):
		frappe.throw("Lampiran bukan arsip APK/ZIP yang valid.", frappe.ValidationError)
	return content


def _resolve_private_apk_for_inspection(file_url: str) -> str:
	"""Resolve a private .apk File URL for metadata inspection (supports unsaved Desk drafts)."""
	clean = (file_url or "").strip()
	if not clean.startswith("/private/files/"):
		frappe.throw(
			"File APK harus diunggah sebagai file Privat (centang Private saat Attach).",
			frappe.ValidationError,
		)
	if not clean.lower().endswith(".apk"):
		frappe.throw("File yang dilampirkan wajib berekstensi .apk.", frappe.ValidationError)

	disk_path = _private_disk_path(clean)
	if disk_path is None or not disk_path.is_file():
		frappe.throw("Lampiran file APK tidak ditemukan di folder file privat.", frappe.ValidationError)
	return str(disk_path)


def _private_disk_path(file_url: str | None) -> Path | None:
	if not file_url or not file_url.startswith("/private/files/"):
		return None
	relative = file_url.removeprefix("/private/files/")
	if not relative or "\x00" in relative or "/" in relative or "\\" in relative or relative in (".", ".."):
		return None
	private_root = Path(frappe.get_site_path("private", "files"))
	candidate = private_root / relative
	if candidate.is_symlink() or candidate.resolve().parent != private_root.resolve():
		return None
	return candidate


def _serialize_apk_release(row) -> dict:
	return {
		"name": row.name,
		"version_name": row.version_name or "",
		"version_code": cint(row.version_code),
		"apk_file": row.apk_file or "",
		"size_bytes": cint(row.size_bytes),
		"sha256": (row.sha256 or "").strip().lower(),
		"min_ota_compatible": cint(row.min_ota_compatible),
		"release_notes": row.release_notes or "",
		"is_published": 1 if cint(row.is_published) else 0,
		"published_at": str(row.published_at) if row.published_at else None,
		"creation": str(row.creation) if row.creation else None,
		"modified": str(row.modified) if row.modified else None,
	}
