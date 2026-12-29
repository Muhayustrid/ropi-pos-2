import json
import math
import re
import shutil
from contextlib import contextmanager
from decimal import Decimal
from pathlib import Path
from uuid import uuid4

import frappe
from frappe.utils import cint, getdate

from ropi_pos_2.naming_policy import build_series_prefix, get_naming_rule, resolve_doc_key


def is_inventory_enabled(outlet: str) -> bool:
	return bool(cint(frappe.db.get_value("POS 2 Outlet", outlet, "enable_inventory")))


def require_inventory_enabled(outlet: str) -> None:
	if not is_inventory_enabled(outlet):
		frappe.throw("Fitur Inventory tidak aktif pada outlet ini.", frappe.ValidationError)

CATALOG_IMAGE_DOCTYPES = frozenset({"POS 2 Outlet", "POS 2 Product", "POS 2 Package"})
MANAGER_ONLY_MEDIA_DOCTYPES = frozenset(
	{
		"POS 2 Supplier",
		"POS 2 Expense Category",
		"POS 2 Purchase Receipt",
		"POS 2 Purchase Payment",
		"POS 2 Expense",
	}
)
ALLOWED_MEDIA_DOCTYPES = CATALOG_IMAGE_DOCTYPES | MANAGER_ONLY_MEDIA_DOCTYPES
_PROOF_HOLDER_DOCTYPES = frozenset({"POS 2 Supplier", "POS 2 Expense Category"})
_PROOF_TARGET_DOCTYPES = frozenset({"POS 2 Purchase Receipt", "POS 2 Purchase Payment", "POS 2 Expense"})
_NUMBERED_DOC_FIELDS = {
	"POS 2 Order": "order_no",
	"POS 2 Stock Entry": "entry_no",
	"POS 2 Purchase Order": "po_no",
	"POS 2 Purchase Receipt": "receipt_no",
	"POS 2 Purchase Payment": "payment_no",
	"POS 2 Expense": "expense_no",
}
_FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r", "\n")
_CONTROL_CHARS_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f]")
_DOC_PREFIX_RE = re.compile(r"[A-Za-z0-9-]+")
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
	target_doctype, target_name = _resolve_media_target(
		outlet, attached_to_doctype, attached_to_name, purpose=purpose
	)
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
	*,
	purpose: str = "image",
) -> str | None:
	allowed_extensions = _ALLOWED_EXTENSIONS_BY_PURPOSE.get(purpose)
	if not allowed_extensions:
		frappe.throw(f"Tujuan file tidak valid: {purpose}.", frappe.ValidationError)

	outlet = require_str(outlet, "Outlet")
	cleaned = optional_str(file_url, field_label)
	if cleaned is None:
		return None
	if not cleaned.startswith("/private/files/"):
		frappe.throw(f"{field_label} harus berupa file privat outlet.", frappe.PermissionError)

	allowed_doctypes = MANAGER_ONLY_MEDIA_DOCTYPES if purpose == "proof" else CATALOG_IMAGE_DOCTYPES
	rows = frappe.get_all(
		"File",
		filters={"file_url": cleaned, "is_private": 1},
		fields=["name", "attached_to_doctype", "attached_to_name"],
	)
	if not any(
		_is_file_in_outlet(row, outlet) and row.attached_to_doctype in allowed_doctypes
		for row in rows
	):
		frappe.throw(
			f"{field_label} tidak valid atau bukan milik outlet {outlet}.",
			frappe.PermissionError,
		)
	filename = cleaned.rsplit("/", 1)[-1]
	ext = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
	if ext not in allowed_extensions:
		frappe.throw(
			f"Format file '.{ext or '-'}' tidak diizinkan untuk {field_label}.",
			frappe.ValidationError,
		)
	return cleaned


def reattach_outlet_file(
	outlet: str,
	file_url: str | None,
	target_doctype: str,
	target_name: str,
	*,
	purpose: str = "image",
) -> None:
	cleaned = optional_str(file_url, "File")
	if cleaned is None:
		return
	outlet = require_str(outlet, "Outlet")
	target_doctype = require_str(target_doctype, "Tipe dokumen target")
	target_name = require_str(target_name, "Dokumen target")
	if purpose == "proof":
		if target_doctype not in _PROOF_TARGET_DOCTYPES:
			frappe.throw(
				f"Dokumen target '{target_doctype}' tidak diizinkan untuk bukti transaksi.",
				frappe.PermissionError,
			)
	elif target_doctype not in CATALOG_IMAGE_DOCTYPES:
		frappe.throw(
			f"Dokumen target '{target_doctype}' tidak diizinkan untuk gambar katalog.",
			frappe.PermissionError,
		)
	_assert_media_target_in_outlet(outlet, target_doctype, target_name)
	validated_url = validate_outlet_media_url(outlet, cleaned, "File", purpose=purpose)

	if purpose == "proof":
		# FOR UPDATE avoids stale REPEATABLE READ checks when concurrent payments claim one proof.
		rows = frappe.db.sql(
			"SELECT name, attached_to_doctype, attached_to_name FROM `tabFile` "
			"WHERE file_url = %s AND is_private = 1 FOR UPDATE",
			(validated_url,),
			as_dict=True,
		)
		outlet_rows = [row for row in rows if _is_file_in_outlet(row, outlet)]
		if not outlet_rows:
			frappe.throw(
				f"File bukti tidak valid atau bukan milik outlet {outlet}.",
				frappe.PermissionError,
			)
		other_rows = [
			row
			for row in outlet_rows
			if row.attached_to_doctype not in _PROOF_HOLDER_DOCTYPES
			and not (row.attached_to_doctype == target_doctype and row.attached_to_name == target_name)
		]
		if other_rows:
			frappe.throw("File bukti sudah terpasang pada dokumen lain.", frappe.PermissionError)
		file_names = [row.name for row in outlet_rows if row.attached_to_doctype in _PROOF_HOLDER_DOCTYPES]
	else:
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


def next_document_number(
	doctype: str,
	fieldname: str,
	outlet: str,
	prefix: str,
	doc_date,
	*,
	doc_key: str | None = None,
) -> str:
	if (
		not isinstance(doctype, str)
		or not isinstance(fieldname, str)
		or _NUMBERED_DOC_FIELDS.get(doctype) != fieldname
	):
		frappe.throw("Jenis dokumen penomoran tidak valid.", frappe.ValidationError)
	clean_outlet = require_str(outlet, "Outlet")
	clean_prefix = require_str(prefix, "Prefix dokumen")
	if not _DOC_PREFIX_RE.fullmatch(clean_prefix):
		frappe.throw("Prefix dokumen hanya boleh berisi huruf, angka, atau tanda hubung.", frappe.ValidationError)

	# Global lock order: callers must lock POS 2 Outlet before rows in tab{doctype}.
	locked = frappe.db.sql(
		"SELECT name, outlet_name FROM `tabPOS 2 Outlet` WHERE name = %s FOR UPDATE",
		(clean_outlet,),
	)
	if not locked:
		frappe.throw(f"Outlet '{clean_outlet}' tidak ditemukan.", frappe.DoesNotExistError)
	clean_outlet, outlet_name = locked[0][0], locked[0][1]

	resolved_key = doc_key or resolve_doc_key(doctype, clean_prefix)
	if resolved_key:
		rule = get_naming_rule(resolved_key)
		pattern_prefix, digits = build_series_prefix(
			rule,
			clean_outlet,
			posting_date=doc_date,
			outlet_name=outlet_name,
		)
		scope_globally = (not rule["include_outlet"]) or rule["outlet_format"] == "Short3"
	else:
		date_token = getdate(doc_date).strftime("%Y%m%d")
		pattern_prefix = f"{clean_outlet}-{clean_prefix}-{date_token}-"
		digits = 4
		scope_globally = False

	escaped_prefix = pattern_prefix.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
	# FOR UPDATE bypasses stale MariaDB REPEATABLE READ snapshots during concurrent numbering.
	if scope_globally:
		rows = frappe.db.sql(
			f"SELECT `{fieldname}` FROM `tab{doctype}` "
			f"WHERE `{fieldname}` LIKE %s ESCAPE '\\\\' FOR UPDATE",
			(f"{escaped_prefix}%",),
		)
	else:
		rows = frappe.db.sql(
			f"SELECT `{fieldname}` FROM `tab{doctype}` "
			f"WHERE outlet = %s AND `{fieldname}` LIKE %s ESCAPE '\\\\' FOR UPDATE",
			(clean_outlet, f"{escaped_prefix}%"),
		)
	max_seq = 0
	for (doc_no,) in rows:
		if not doc_no or not doc_no.startswith(pattern_prefix):
			continue
		suffix = doc_no[len(pattern_prefix):]
		if suffix.isascii() and suffix.isdigit():
			max_seq = max(max_seq, int(suffix))
	return f"{pattern_prefix}{max_seq + 1:0{digits}d}"


def clone_private_file_for_outlet(
	source_file_url: str | None,
	target_outlet: str,
	attached_to_doctype: str,
	attached_to_name: str,
	*,
	source_outlet: str | None = None,
) -> str | None:
	cleaned = optional_str(source_file_url, "File sumber")
	if cleaned is None:
		return None
	if not cleaned.startswith("/private/files/"):
		frappe.throw("File sumber harus berupa file privat.", frappe.PermissionError)
	if attached_to_doctype not in CATALOG_IMAGE_DOCTYPES:
		frappe.throw(
			f"Dokumen target '{attached_to_doctype}' tidak diizinkan untuk gambar katalog.",
			frappe.PermissionError,
		)

	rows = frappe.get_all(
		"File",
		filters={
			"file_url": cleaned,
			"is_private": 1,
			"attached_to_doctype": ["in", list(CATALOG_IMAGE_DOCTYPES)],
		},
		fields=["name", "file_name", "attached_to_doctype", "attached_to_name"],
		order_by="creation asc, name asc",
		limit=1,
	)
	if not rows:
		frappe.throw("File sumber tidak ditemukan atau tidak diizinkan.", frappe.ValidationError)

	source_row = rows[0]
	source_doc = frappe.get_doc("File", source_row.name)
	if source_outlet is not None:
		source_outlet = require_str(source_outlet, "Outlet sumber")
		if not _is_file_in_outlet(source_row, source_outlet):
			frappe.throw(
				"File sumber bukan milik outlet sumber yang ditentukan.",
				frappe.PermissionError,
			)
	else:
		source_doc.check_permission("read")

	if source_doc.is_remote_file:
		frappe.throw("File sumber jarak jauh tidak didukung.", frappe.ValidationError)
	source_doc.validate_file_path()
	# Read raw bytes directly because File.get_content() may decode binary files as windows-1252.
	content = Path(source_doc.get_full_path()).read_bytes()
	saved = save_private_outlet_file(
		target_outlet,
		source_doc.file_name or "clone.png",
		content,
		purpose="image",
		attached_to_doctype=attached_to_doctype,
		attached_to_name=attached_to_name,
	)
	return saved["file_url"]


def clone_local_image_for_outlet(
	source_file_url: str | None,
	target_outlet: str,
	attached_to_doctype: str,
	attached_to_name: str,
) -> str | None:
	"""Best-effort clone of a local ERPNext public/private image into an isolated outlet private file."""
	cleaned = optional_str(source_file_url, "File sumber")
	if not cleaned or attached_to_doctype not in CATALOG_IMAGE_DOCTYPES:
		return None
	if cleaned.startswith("/private/files/"):
		root = Path(frappe.get_site_path("private", "files"))
		rel_name = cleaned.removeprefix("/private/files/")
	elif cleaned.startswith("/files/"):
		root = Path(frappe.get_site_path("public", "files"))
		rel_name = cleaned.removeprefix("/files/")
	else:
		return None

	try:
		full_path = _safe_confined_file_path(root, rel_name)
		if not full_path.is_file():
			return None
		if full_path.stat().st_size > MAX_UPLOAD_BYTES:
			return None
		content = full_path.read_bytes()
		saved = save_private_outlet_file(
			target_outlet,
			full_path.name,
			content,
			purpose="image",
			attached_to_doctype=attached_to_doctype,
			attached_to_name=attached_to_name,
		)
		return saved["file_url"]
	except Exception:
		return None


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
	# Reset owner on direct uploads so revoked users cannot keep access via doc.owner == user.
	doc.owner = "Administrator"
	file_url = doc.file_url or ""
	if not file_url.startswith("/files/"):
		return

	# File.before_insert runs before doc_events and may already have written to public/files.
	public_name = file_url.removeprefix("/files/")
	public_root = Path(frappe.get_site_path("public", "files"))
	private_root = Path(frappe.get_site_path("private", "files"))
	public_path = _safe_confined_file_path(public_root, public_name)
	if not public_path.exists():
		return
	private_path = _safe_confined_file_path(private_root, public_name)

	shared_public = frappe.db.exists(
		"File",
		{"file_url": file_url, "name": ("!=", doc.name or "")},
	)
	if shared_public or private_path.exists():
		raw_bytes = public_path.read_bytes()
		orig_file_name = doc.file_name
		orig_content = doc.get("content")
		# Clear file_url before save_file() so validate_file_path() does not mix is_private=1 with /files/.
		doc.file_url = ""
		doc.file_name = public_name
		doc.content = raw_bytes
		doc.flags.new_file = True
		doc.set_file_type()
		try:
			doc.save_file(content=raw_bytes, ignore_existing_file_check=True)
		except Exception:
			doc.file_url = file_url
			doc.file_name = orig_file_name
			doc.content = orig_content
			raise
		if not shared_public and doc.file_url and doc.file_url != file_url:
			public_path.unlink()
		return

	shutil.move(public_path, private_path)
	doc.file_url = f"/private/files/{public_name}"


_FINITE_FLOAT_RE = re.compile(r"[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?")
_INT_RE = re.compile(r"[+-]?\d+")


@contextmanager
def pos2_api_context():
	had_flag = "in_pos2_api" in frappe.flags
	previous = frappe.flags.get("in_pos2_api")
	frappe.flags.in_pos2_api = True
	try:
		yield
	finally:
		if had_flag:
			frappe.flags.in_pos2_api = previous
		else:
			frappe.flags.pop("in_pos2_api", None)


def escape_spreadsheet_cell(value):
	"""Strip unsafe control chars and prefix spreadsheet formula triggers; leave numbers untouched."""
	if value is None:
		return ""
	if isinstance(value, (bool, int, float, Decimal)):
		return value
	# Strip control chars before prefix check so payloads like "\x00=1+1" cannot slip through.
	text = _CONTROL_CHARS_RE.sub("", str(value))
	stripped = text.lstrip(" \t\r\n")
	if text and (text[0] in _FORMULA_PREFIXES or (stripped and stripped[0] in _FORMULA_PREFIXES)):
		return f"'{text}"
	return text


def parse_float(value, field_label: str) -> float:
	if isinstance(value, bool):
		frappe.throw(f"{field_label} harus berupa angka yang valid.", frappe.ValidationError)
	try:
		if isinstance(value, (int, float)):
			parsed = float(value)
		elif isinstance(value, str):
			cleaned = value.strip()
			if not _FINITE_FLOAT_RE.fullmatch(cleaned):
				frappe.throw(f"{field_label} harus berupa angka yang valid.", frappe.ValidationError)
			parsed = float(cleaned)
		else:
			frappe.throw(f"{field_label} harus berupa angka yang valid.", frappe.ValidationError)
	except (OverflowError, ValueError):
		frappe.throw(f"{field_label} harus berupa angka yang valid.", frappe.ValidationError)
	if not math.isfinite(parsed):
		frappe.throw(f"{field_label} harus berupa angka yang valid.", frappe.ValidationError)
	return parsed


def parse_optional_int(value, field_label: str, *, default: int = 0) -> int:
	if value is None or (isinstance(value, str) and not value.strip()):
		return default
	if isinstance(value, bool):
		frappe.throw(f"{field_label} harus berupa bilangan bulat yang valid.", frappe.ValidationError)
	if isinstance(value, int):
		return value
	if isinstance(value, str):
		cleaned = value.strip()
		if _INT_RE.fullmatch(cleaned):
			return int(cleaned)
	frappe.throw(f"{field_label} harus berupa bilangan bulat yang valid.", frappe.ValidationError)


def parse_flag(value, field_label: str) -> int:
	if isinstance(value, bool):
		return 1 if value else 0
	if isinstance(value, int) and value in (0, 1):
		return value
	if isinstance(value, str):
		cleaned = value.strip().lower()
		if cleaned in ("1", "true"):
			return 1
		if cleaned in ("0", "false"):
			return 0
	frappe.throw(f"{field_label} harus berupa nilai boolean yang valid.", frappe.ValidationError)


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
	*,
	purpose: str = "image",
) -> tuple[str, str]:
	if purpose == "proof":
		if not attached_to_doctype or not attached_to_name:
			frappe.throw(
				"Bukti transaksi wajib dikaitkan ke dokumen supplier, kategori biaya, pembayaran, atau pengeluaran.",
				frappe.PermissionError,
			)
		target_doctype = require_str(attached_to_doctype, "Tipe dokumen target")
		target_name = require_str(attached_to_name, "Dokumen target")
		if target_doctype not in MANAGER_ONLY_MEDIA_DOCTYPES:
			frappe.throw(
				f"Dokumen target '{target_doctype}' tidak diizinkan untuk bukti transaksi.",
				frappe.PermissionError,
			)
		_assert_media_target_in_outlet(outlet, target_doctype, target_name)
		return target_doctype, target_name

	if attached_to_doctype is None and attached_to_name is None:
		return "POS 2 Outlet", outlet
	target_doctype = require_str(attached_to_doctype, "Tipe dokumen target")
	target_name = require_str(attached_to_name, "Dokumen target")
	if target_doctype not in CATALOG_IMAGE_DOCTYPES:
		frappe.throw(
			f"Dokumen target '{target_doctype}' tidak diizinkan untuk gambar katalog.",
			frappe.PermissionError,
		)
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
	if doctype in ALLOWED_MEDIA_DOCTYPES and doctype != "POS 2 Outlet":
		return frappe.db.get_value(doctype, docname, "outlet") == outlet
	return False


def _safe_confined_file_path(root: Path, filename: str) -> Path:
	if (
		not filename
		or "\x00" in filename
		or "/" in filename
		or "\\" in filename
		or filename in (".", "..")
	):
		frappe.throw("URL file tidak valid.", frappe.ValidationError)
	candidate = root / filename
	if candidate.is_symlink() or candidate.resolve().parent != root.resolve():
		frappe.throw("URL file tidak valid.", frappe.ValidationError)
	return candidate
