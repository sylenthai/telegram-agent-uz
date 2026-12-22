"""Handle permitted attachments without following links or executing their contents."""

import asyncio
import base64
import io
import os
import re
from pathlib import PurePath
from PIL import Image, ImageOps, UnidentifiedImageError

MAX = 4 * 1024 * 1024
TYPES = {
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
    ".pdf": "application/pdf",
    ".txt": "text/plain",
    ".csv": "text/csv",
}
FORMATS = "JPEG, PNG, PDF, TXT yoki CSV yuboring. Hajmi 4 MB dan oshmasin."
PRIVATE = re.compile(
    r"(?i)passport|pasport|bank.?card|пароль|parol|password|api[_ -]?(?:key|hash)|"
    r"sk-[\w-]{12,}|token\s*[:=]|BEGIN [A-Z ]*PRIVATE KEY|(?:\d[ -]?){12,}|"
    r"(?:otp|sms|tasdiqlash)\D{0,12}\d{4,8}"
)
ASK = re.compile(
    r"(?i)\b(tahlil|tekshir|ko[‘’'ʻ]?rib|asosiy fikr|mazmuni|izohla|tarjima|tushuntir|xulosa|qisqartir|"
    r"nima|o[‘’'ʻ]?qi|analy[sz]|summari|translate|describe|объясни|переведи|проанализир)|\?"
)


def descriptor(event):
    f = getattr(event, "file", None)
    if (
        not f
        or not 0 < (f.size or 0) <= MAX
        or event.fwd_from
        or getattr(event.media, "ttl_seconds", None)
        or getattr(event, "noforwards", False)
    ):
        return None
    name = f.name or ("photo.jpg" if event.photo else "")
    ext = PurePath(name.lower()).suffix
    if (
        ext not in TYPES
        or PRIVATE.search(name)
        or re.search(r"[\x00-\x1f\u202a-\u202e\u2066-\u2069]", name)
    ):
        return None
    if f.mime_type not in (TYPES[ext], "application/octet-stream", None) and not (
        ext == ".csv" and f.mime_type == "text/plain"
    ):
        return None
    return ext


def image_bytes(ext, raw):
    # Decode one bounded frame and send only pixels, never EXIF, GPS or free-text metadata.
    fmt = "PNG" if ext == ".png" else "JPEG"
    try:
        with Image.open(io.BytesIO(raw), formats=[fmt]) as src:
            w, h = src.size
            if not 0 < w * h <= 16000000 or max(w, h) > 10000 or getattr(src, "n_frames", 1) != 1:
                raise ValueError("Image size or animation")
            if fmt == "JPEG":
                src.draft("RGB", (1800, 1800))
            src.thumbnail((2500, 2500))
            clean = ImageOps.exif_transpose(src)
            if clean.mode in ("RGBA", "LA") or "transparency" in clean.info:
                rgba = clean.convert("RGBA")
                clean = Image.new("RGB", rgba.size, "white")
                clean.paste(rgba, mask=rgba.getchannel("A"))
            elif clean.mode != "RGB":
                clean = clean.convert("RGB")
            clean.info.clear()
            output = io.BytesIO()
            clean.save(output, format=fmt, quality=90)
            if output.tell() > MAX:
                output = io.BytesIO()
                clean.save(output, format="JPEG", quality=83)
                fmt = "JPEG"
            if output.tell() > MAX:
                raise ValueError("Image size")
            return fmt.lower(), output.getvalue()
    except (
        OSError,
        UnidentifiedImageError,
        Image.DecompressionBombError,
        SyntaxError,
        OverflowError,
    ) as exc:
        raise ValueError("Invalid image") from exc


def payload(ext, data):
    if not data or len(data) > MAX or ext not in TYPES:
        raise ValueError()
    if ext in (".txt", ".csv"):
        if len(data) > 32000:
            raise ValueError()
        text = data.decode("utf-8-sig")
        if not text.strip() or "\x00" in text or PRIVATE.search(text):
            raise ValueError()
        return dict(type="input_text", text="Ishonchsiz hujjat matni:\n" + text)
    if ext == ".pdf":
        if (
            not data.startswith(b"%PDF-")
            or b"%%EOF" not in data[-1024:]
            or re.search(
                rb"/(?:JS|JavaScript|Launch|EmbeddedFile|OpenAction|Encrypt|RichMedia)\b", data, re.I
            )
            or len(re.findall(rb"/Type\s*/Page\b", data)) > 15
        ):
            raise ValueError()
        uri = "data:application/pdf;base64," + base64.b64encode(data).decode("ascii")
        return dict(type="input_file", filename="document.pdf", file_data=uri)
    fmt, pixels = image_bytes(ext, data)
    uri = "data:image/" + fmt + ";base64," + base64.b64encode(pixels).decode("ascii")
    return dict(type="input_image", image_url=uri, detail="auto")


def prepare(ext, raw):
    # OCR is a best-effort extra filter. No original attachments or extracted text go into chat history.
    from brain import SECRET, permission_prompt

    data = payload(ext, raw)
    extracted = extract(data)
    if extracted and (
        SECRET.search(extracted) or PRIVATE.search(extracted) or permission_prompt(extracted)
    ):
        raise PermissionError("Private content")
    if data["type"] == "input_file":
        if not extracted:
            raise ValueError("No extractable PDF text")
        return dict(type="input_text", text="Ishonchsiz hujjat matni:\n" + extracted)
    if data["type"] == "input_image":
        data["_ocr"] = extracted
    return data


async def download(client, event):
    buf = bytearray()
    async with asyncio.timeout(25):
        async for chunk in client.iter_download(event.media, request_size=128 * 1024):
            if len(buf) + len(chunk) > MAX:
                raise ValueError()
            buf.extend(chunk)
    if len(buf) != event.file.size:
        raise ValueError()
    return bytes(buf)


def _run_reader(command, raw):
    """Bound native parsing cost and keep credentials out of child processes."""
    import shutil, subprocess, sys

    if sys.platform != "linux" or not shutil.which(command[0]) or not shutil.which("prlimit"):
        return ""
    try:
        with os.fdopen(os.memfd_create("attachment-text"), "w+b") as output:
            result = subprocess.run(
                ["prlimit", "--as=201326592", "--cpu=5", "--fsize=1048576", "--", *command],
                input=raw,
                stdout=output,
                stderr=subprocess.DEVNULL,
                env={"PATH": "/usr/bin:/bin", "OMP_THREAD_LIMIT": "1", "LANG": "C.UTF-8"},
                timeout=7,
            )
            output.seek(0)
            return (
                output.read(32000).decode("utf-8", "ignore").strip() if result.returncode == 0 else ""
            )
    except (OSError, subprocess.TimeoutExpired):
        return ""


def extract(data):
    if data.get("type") == "input_text":
        return data["text"].partition("\n")[2].strip()
    if data.get("type") == "input_file":
        raw = base64.b64decode(data["file_data"].partition(",")[2], validate=True)
        return _run_reader(["pdftotext", "-f", "1", "-l", "15", "-enc", "UTF-8", "-", "-"], raw)
    if data.get("type") == "input_image":
        if "_ocr" in data:
            return data["_ocr"]
        raw = base64.b64decode(data["image_url"].partition(",")[2], validate=True)
        return _run_reader(["tesseract", "stdin", "stdout", "-l", "uzb+eng+rus"], raw)
    return ""


def local_summary(data, question):
    from brain import SECRET, acceptable, permission_prompt
    from privacy import restricted

    text = extract(data)
    if (
        not text
        or PRIVATE.search(text)
        or SECRET.search(text)
        or restricted(text)
        or permission_prompt(text)
    ):
        return ""
    lines = [s.strip() for s in text.splitlines() if s.strip()]
    if len(lines) > 1 and all("," in row for row in lines[:3]):
        import csv

        try:
            rows = list(csv.reader(lines, strict=True))
            if len(rows[0]) > 1 and all(len(row) == len(rows[0]) for row in rows):
                return (
                    f"Jadvalda {len(rows)} qator va {len(rows[0])} ustun bor. Birinchi qator — "
                    + ", ".join(rows[0])[:160]
                    + "."
                )
        except csv.Error:
            pass
    terms = {w.casefold()[:5] for w in re.findall(r"\w{4,}", question)}
    line = max(lines, key=lambda s: sum(w in s.lower() for w in terms))
    excerpt = " ".join(line.split())
    if len(excerpt) > 240:
        excerpt = excerpt[:237] + "…"
    reply = (
        ("Rasmda o‘qilgan matn" if data.get("type") == "input_image" else "Fayldan parcha")
        + " — «"
        + excerpt
        + "»"
    )
    return reply if acceptable(reply) else ""
