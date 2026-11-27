"""PDF that does not depend on the server reaching its own web address.

Frappe's normal PDF call lets wkhtmltopdf download the print format's CSS,
fonts and images over HTTP from the site URL. In background workers that URL
is often wrong or unreachable (e.g. http://default), and Frappe rejects the
whole PDF if even one file fails with HostNotFoundError.

This module:
1. Reads local CSS / images (/assets/..., /files/..., /private/files/...) from
   disk and embeds them in the HTML, so no download is needed for them.
2. Runs wkhtmltopdf with load errors ignored and accepts the PDF whenever a
   valid file was produced (an unreachable outside image is simply left out).
"""
import base64
import mimetypes
import os
import re
import tempfile
from urllib.parse import unquote

import frappe

# any absolute or relative URL that points to a file of this bench / site
_LOCAL_URL = r"(?:https?://[^/\s\"'()<>]+)?(/(?:assets|files|private/files)/[^\s\"'()<>?#]+)(?:[?#][^\s\"'()<>]*)?"

_LINK_TAG = re.compile(r"<link\b[^>]*>", re.I)
_HREF = re.compile(r"""href\s*=\s*(["'])(.*?)\1""", re.I)
_SRC_ATTR = re.compile(r"""(\bsrc\s*=\s*)(["'])(""" + _LOCAL_URL + r""")\2""", re.I)
_CSS_URL = re.compile(r"""url\(\s*(["']?)(""" + _LOCAL_URL + r""")\1\s*\)""", re.I)
_SCRIPT = re.compile(r"<script\b[^>]*>.*?</script\s*>|<script\b[^>]*/>", re.I | re.S)
_IMPORT = re.compile(r"""@import\s+(?:url\()?\s*["']?[^;]*?["']?\)?\s*;""", re.I)

MAX_EMBED_BYTES = 8 * 1024 * 1024  # skip very large files


def _local_path(path):
	"""Disk path for /assets/..., /files/..., /private/files/... or None (also blocks ../ tricks)."""
	path = unquote(path)
	if path.startswith("/assets/"):
		base = os.path.realpath(os.path.join(frappe.get_site_path(".."), "assets"))
		rel = path[len("/assets/") :]
	elif path.startswith("/private/files/"):
		base = os.path.realpath(frappe.get_site_path("private", "files"))
		rel = path[len("/private/files/") :]
	elif path.startswith("/files/"):
		base = os.path.realpath(frappe.get_site_path("public", "files"))
		rel = path[len("/files/") :]
	else:
		return None
	full = os.path.realpath(os.path.join(base, rel))
	if not full.startswith(base + os.sep) or not os.path.isfile(full):
		return None
	if os.path.getsize(full) > MAX_EMBED_BYTES:
		return None
	return full


def _read(path):
	full = _local_path(path)
	if not full:
		return None, None
	with open(full, "rb") as f:
		data = f.read()
	mime = mimetypes.guess_type(full)[0] or "application/octet-stream"
	if full.lower().endswith(".svg"):
		mime = "image/svg+xml"
	elif full.lower().endswith(".woff2"):
		mime = "font/woff2"
	elif full.lower().endswith(".woff"):
		mime = "font/woff"
	return data, mime


def _data_uri(path):
	data, mime = _read(path)
	if data is None:
		return None
	return f"data:{mime};base64,{base64.b64encode(data).decode('ascii')}"


def _embed_css_urls(css):
	def repl(m):
		uri = _data_uri(m.group(3))
		return f'url("{uri}")' if uri else "none"

	css = _IMPORT.sub("", css)
	return _CSS_URL.sub(repl, css)


def embed_local_assets(html):
	"""Inline local stylesheets, images and CSS url(...) references; drop scripts."""
	html = _SCRIPT.sub("", html)

	def link_repl(m):
		tag = m.group(0)
		if "stylesheet" not in tag.lower():
			return tag
		href = _HREF.search(tag)
		if not href:
			return tag
		local = re.fullmatch(_LOCAL_URL, href.group(2).strip())
		if not local:
			return ""  # outside stylesheet (e.g. web fonts): skip, it cannot be loaded reliably
		data, _mime = _read(local.group(1))
		if data is None:
			return ""
		return "<style>" + _embed_css_urls(data.decode("utf-8", "ignore")) + "</style>"

	html = _LINK_TAG.sub(link_repl, html)

	def src_repl(m):
		uri = _data_uri(m.group(4))
		return f"{m.group(1)}{m.group(2)}{uri}{m.group(2)}" if uri else m.group(0)

	html = _SRC_ATTR.sub(src_repl, html)
	def css_url_repl(m):
		uri = _data_uri(m.group(3))
		return f'url("{uri}")' if uri else m.group(0)

	return _CSS_URL.sub(css_url_repl, html)


def _pdf_options(html):
	"""Page size, margins, header/footer exactly as Frappe sets them (when available)."""
	from frappe.utils import pdf as fpdf

	options = {}
	try:
		html, options = fpdf.prepare_options(html, {})
	except Exception:
		options = {"page-size": "A4", "encoding": "UTF-8", "quiet": None}
	options.update(
		{
			"disable-javascript": None,
			"disable-local-file-access": None,
			"load-error-handling": "ignore",
			"load-media-error-handling": "ignore",
		}
	)
	try:
		from packaging.version import Version

		if Version(fpdf.get_wkhtmltopdf_version()) > Version("0.12.3"):
			options["disable-smart-shrinking"] = None
	except Exception:
		pass
	return html, options


def _cleanup(options):
	try:
		from frappe.utils.pdf import cleanup

		cleanup(options)
	except Exception:
		for key in ("header-html", "footer-html"):
			path = options.get(key)
			if path and os.path.exists(path):
				try:
					os.remove(path)
				except OSError:
					pass


def html_to_pdf(html, extra_options=None):
	"""HTML -> PDF bytes without network access to this site. Raises if no PDF was produced."""
	import pdfkit

	html = embed_local_assets(html)
	html, options = _pdf_options(html)
	if extra_options:
		options.update(extra_options)
	fd, out_path = tempfile.mkstemp(suffix=".pdf", prefix="wup-")
	os.close(fd)
	error = None
	try:
		try:
			pdfkit.from_string(html, out_path, options=options, verbose=True)
		except OSError as e:
			# wkhtmltopdf exits with 1 when an outside file could not be loaded,
			# even though it still wrote a complete PDF: keep that PDF.
			error = e
		with open(out_path, "rb") as f:
			data = f.read()
		if data.startswith(b"%PDF") and b"%%EOF" in data[-2048:]:
			return data
		raise error or OSError("wkhtmltopdf did not produce a PDF")
	finally:
		_cleanup(options)
		try:
			os.remove(out_path)
		except OSError:
			pass
