import json
import re
import shutil
from pathlib import Path
from uuid import uuid4

import frappe

ALLOWED_MEDIA_DOCTYPES = frozenset({"POS 2 Outlet", "POS 2 Product", "POS 2 Package"})
MAX_UPLOAD_BYTES = 5 * 1024 * 1024

_IMAGE_EXTENSIONS = frozenset({"jpg", "jpeg", "png", "webp"})
_PROOF_EXTENSIONS = _IMAGE_EXTENSIONS | frozenset({"pdf"})
_ALLOWED_EXTENSIONS_BY_PURPOSE = {
	"image": _IMAGE_EXTENSIONS,
	"proof": _PROOF_EXTENSIONS,
}


def require_str(value, label: str) -> str:
	if not isinstance(value, str):
		frappe.throw(f"{label} harus berupa teks.", frappe.ValidationError)
	cleaned = value.strip()
	if not cleaned:
		frappe.throw(f"{label} wajib diisi.", frappe.ValidationError)
	return cleaned


def optional_str(value, label: str) -> str | None:
	if value is None:
		return None
	if not isinstance(value, str):
		frappe.throw(f"{label} harus berupa teks.", frappe.ValidationError)
	cleaned = value.strip()
	return cleaned or None


def parse_dict_arg(value, label: str) -> dict:
	parsed = _parse_json_arg(value, label)
	if not isinstance(parsed, dict):
		frappe.throw(f"{label} harus berupa objek JSON.", frappe.ValidationError)
	return parsed


def parse_list_arg(value, label: str) -> list:
	parsed = _parse_json_arg(value, label)
	if not isinstance(parsed, list):
		frappe.throw(f"{label} harus berupa daftar JSON.", frappe.ValidationError)
	return parsed


def delete_or_archive(
	doctype: str,
	name: str,
	reference_checks: list[tuple[str, dict]],
	*,
	extra_archive_fields: dict | None = None,
) -> dict:
	referenced = False
	for ref_doctype, ref_filters in reference_checks:
		# Skip future-phase DocTypes whose tables have not been migrated yet.
		if not frappe.db.table_exists(ref_doctype):
			continue
		if frappe.db.exists(ref_doctype, ref_filters):
			referenced = True
			break

	if referenced:
		doc = frappe.get_doc(doctype, name)
		doc.is_active = 0
		if extra_archive_fields:
			for fieldname, value in extra_archive_fields.items():
				doc.set(fieldname, value)
		doc.save()
		return {"action": "archived", "name": name}

	frappe.delete_doc(doctype, name)
	return {"action": "deleted", "name": name}


def save_private_outlet_file(
	outlet: str,
	filename: str,
	content: bytes,
	*,
	purpose: str = "image",
	attached_to_doctype: str | None = None,
	attached_to_name: str | None = None,
) -> dict:
	outlet = require_str(outlet, "Outlet")
	if not frappe.db.exists("POS 2 Outlet", outlet):
		frappe.throw(f"Outlet '{outlet}' tidak ditemukan.", frappe.ValidationError)

	ext = _validate_upload(filename, content, purpose=purpose)
	target_doctype, target_name = _resolve_media_target(outlet, attached_to_doctype, attached_to_name)
	safe_outlet = re.sub(r"[^a-z0-9-]+", "-", outlet.lower()).strip("-") or "outlet"
	safe_name = f"pos2-{safe_outlet}-{uuid4().hex[:12]}.{ext}"

	# Bypass Frappe content-hash dedup so outlets never share a private file_url.
	file_doc = frappe.get_doc(
		{
			"doctype": "File",
			"file_name": safe_name,
			"is_private": 1,
			"attached_to_doctype": target_doctype,
			"attached_to_name": target_name,
			"content": bytes(content),
		}
	)
	# File.is_remote_file is True when both file_url and content are empty, so content must be set first.
	file_doc.flags.new_file = True
	file_doc.set_file_type()
	file_doc.save_file(content=bytes(content), ignore_existing_file_check=True)
	file_doc.flags.copy_from_existing_file = True
	file_doc.insert(ignore_permissions=True)
	# Reset owner so revoked users cannot retain access via Frappe's doc.owner == user check.
	file_doc.db_set("owner", "Administrator", update_modified=False)

	return {
		"file_url": file_doc.file_url,
		"file_name": file_doc.file_name,
		"name": file_doc.name,
	}


def validate_outlet_media_url(
	outlet: str,
	file_url: str | None,
	field_label: str = "Gambar",
) -> str | None:
	outlet = require_str(outlet, "Outlet")
	cleaned = optional_str(file_url, field_label)
	if cleaned is None:
		return None
	if not cleaned.startswith("/private/files/"):
		frappe.throw(f"{field_label} harus berupa file privat outlet.", frappe.PermissionError)

	rows = frappe.get_all(
		"File",
		filters={"file_url": cleaned, "is_private": 1},
		fields=["name", "attached_to_doctype", "attached_to_name"],
	)
	if not any(_is_file_in_outlet(row, outlet) for row in rows):
		frappe.throw(
			f"{field_label} tidak valid atau bukan milik outlet {outlet}.",
			frappe.PermissionError,
		)
	return cleaned


def reattach_outlet_file(
	outlet: str,
	file_url: str | None,
	target_doctype: str,
	target_name: str,
) -> None:
	cleaned = optional_str(file_url, "File")
	if cleaned is None:
		return
	outlet = require_str(outlet, "Outlet")
	target_doctype = require_str(target_doctype, "Tipe dokumen target")
	target_name = require_str(target_name, "Dokumen target")
	_assert_media_target_in_outlet(outlet, target_doctype, target_name)
	validated_url = validate_outlet_media_url(outlet, cleaned, "File")

	file_names = frappe.get_all(
		"File",
		filters={
			"file_url": validated_url,
			"is_private": 1,
			"attached_to_doctype": "POS 2 Outlet",
			"attached_to_name": outlet,
		},
		pluck="name",
	)
	for file_name in file_names:
		file_doc = frappe.get_doc("File", file_name)
		file_doc.db_set(
			{
				"attached_to_doctype": target_doctype,
				"attached_to_name": target_name,
			},
			update_modified=False,
		)


def clone_private_file_for_outlet(
	source_file_url: str | None,
	target_outlet: str,
	attached_to_doctype: str,
	attached_to_name: str,
) -> str | None:
	cleaned = optional_str(source_file_url, "File sumber")
	if cleaned is None:
		return None
	if not cleaned.startswith("/private/files/"):
		frappe.throw("File sumber harus berupa file privat.", frappe.PermissionError)

	rows = frappe.get_all(
		"File",
		filters={"file_url": cleaned, "is_private": 1},
		fields=["name", "file_name", "attached_to_doctype"],
		limit=5,
	)
	source_row = next(
		(row for row in rows if row.attached_to_doctype in ALLOWED_MEDIA_DOCTYPES),
		None,
	)
	if not source_row:
		frappe.throw("File sumber tidak ditemukan atau tidak diizinkan.", frappe.ValidationError)

	source_doc = frappe.get_doc("File", source_row.name)
	raw_content = source_doc.get_content()
	content = raw_content.encode() if isinstance(raw_content, str) else raw_content
	saved = save_private_outlet_file(
		target_outlet,
		source_doc.file_name or "clone.png",
		content,
		purpose="image",
		attached_to_doctype=attached_to_doctype,
		attached_to_name=attached_to_name,
	)
	return saved["file_url"]


def save_public_site_logo(filename: str, content: bytes) -> dict:
	ext = _validate_upload(filename, content, purpose="image")
	safe_name = f"pos2-site-logo-{uuid4().hex[:12]}.{ext}"
	file_doc = frappe.get_doc(
		{
			"doctype": "File",
			"file_name": safe_name,
			"is_private": 0,
			"attached_to_doctype": "POS 2 Settings",
			"attached_to_name": "POS 2 Settings",
			"content": bytes(content),
		}
	).insert(ignore_permissions=True)
	return {
		"file_url": file_doc.file_url,
		"file_name": file_doc.file_name,
		"name": file_doc.name,
	}


def enforce_pos2_private_file(doc, method=None) -> None:
	if doc.attached_to_doctype not in ALLOWED_MEDIA_DOCTYPES:
		return
	doc.is_private = 1
	file_url = doc.file_url or ""
	if not file_url.startswith("/files/"):
		return

	# File.before_insert runs before doc_events and may already have written to public/files.
	public_name = file_url.removeprefix("/files/")
	if "/" in public_name or ".." in public_name:
		frappe.throw("URL file tidak valid.", frappe.ValidationError)
	public_path = Path(frappe.get_site_path("public", "files", public_name))
	if not public_path.exists():
		return

	shared_public = frappe.db.exists(
		"File",
		{"file_url": file_url, "name": ("!=", doc.name or "")},
	)
	if shared_public:
		doc.save_file(content=public_path.read_bytes(), ignore_existing_file_check=True)
		return

	private_path = Path(frappe.get_site_path("private", "files", public_name))
	if private_path.exists():
		data = public_path.read_bytes()
		public_path.unlink()
		doc.save_file(content=data, ignore_existing_file_check=True)
		return

	shutil.move(public_path, private_path)
	doc.file_url = f"/private/files/{public_name}"


def _parse_json_arg(value, label: str):
	if isinstance(value, (dict, list)):
		return value
	if not isinstance(value, str):
		frappe.throw(f"{label} tidak valid.", frappe.ValidationError)
	cleaned = value.strip()
	if not cleaned:
		frappe.throw(f"{label} wajib diisi.", frappe.ValidationError)
	try:
		return json.loads(cleaned)
	except ValueError:
		frappe.throw(f"{label} harus berupa JSON yang valid.", frappe.ValidationError)


def _validate_upload(filename: str, content: bytes, *, purpose: str = "image") -> str:
	allowed_extensions = _ALLOWED_EXTENSIONS_BY_PURPOSE.get(purpose)
	if not allowed_extensions:
		frappe.throw(f"Tujuan unggahan tidak valid: {purpose}.", frappe.ValidationError)

	clean_name = require_str(filename, "Nama file")
	if not isinstance(content, (bytes, bytearray)) or len(content) == 0:
		frappe.throw("Isi file tidak boleh kosong.", frappe.ValidationError)
	if len(content) > MAX_UPLOAD_BYTES:
		frappe.throw("Ukuran file melebihi batas maksimum 5 MB.", frappe.ValidationError)

	if "." not in clean_name:
		frappe.throw("Ekstensi file wajib ada.", frappe.ValidationError)
	ext = clean_name.rsplit(".", 1)[-1].strip().lower()
	if ext not in allowed_extensions:
		frappe.throw(f"Ekstensi file '.{ext}' tidak diizinkan.", frappe.ValidationError)

	data = bytes(content)
	if not _matches_magic_bytes(ext, data):
		frappe.throw(f"Isi file tidak sesuai dengan format '.{ext}'.", frappe.ValidationError)
	return "jpg" if ext == "jpeg" else ext


def _matches_magic_bytes(ext: str, content: bytes) -> bool:
	if ext in ("jpg", "jpeg"):
		return content.startswith(b"\xff\xd8\xff")
	if ext == "png":
		return content.startswith(b"\x89PNG\r\n\x1a\n")
	if ext == "webp":
		return len(content) >= 12 and content[:4] == b"RIFF" and content[8:12] == b"WEBP"
	if ext == "pdf":
		return content.startswith(b"%PDF-")
	return False


def _resolve_media_target(
	outlet: str,
	attached_to_doctype: str | None,
	attached_to_name: str | None,
) -> tuple[str, str]:
	if attached_to_doctype is None and attached_to_name is None:
		return "POS 2 Outlet", outlet
	target_doctype = require_str(attached_to_doctype, "Tipe dokumen target")
	target_name = require_str(attached_to_name, "Dokumen target")
	_assert_media_target_in_outlet(outlet, target_doctype, target_name)
	return target_doctype, target_name


def _assert_media_target_in_outlet(outlet: str, target_doctype: str, target_name: str) -> None:
	if target_doctype not in ALLOWED_MEDIA_DOCTYPES:
		frappe.throw(f"Dokumen target '{target_doctype}' tidak diizinkan untuk media outlet.", frappe.PermissionError)
	if target_doctype == "POS 2 Outlet":
		if target_name != outlet:
			frappe.throw("Target outlet tidak sesuai dengan outlet aktif.", frappe.PermissionError)
		return
	target_outlet = frappe.db.get_value(target_doctype, target_name, "outlet")
	if not target_outlet:
		frappe.throw(f"{target_doctype} '{target_name}' tidak ditemukan.", frappe.ValidationError)
	if target_outlet != outlet:
		frappe.throw(
			f"{target_doctype} '{target_name}' bukan milik outlet {outlet}.",
			frappe.PermissionError,
		)


def _is_file_in_outlet(file_row, outlet: str) -> bool:
	doctype = file_row.attached_to_doctype
	docname = file_row.attached_to_name
	if not doctype or not docname:
		return False
	if doctype == "POS 2 Outlet":
		return docname == outlet
	if doctype in ("POS 2 Product", "POS 2 Package"):
		return frappe.db.get_value(doctype, docname, "outlet") == outlet
	return False
