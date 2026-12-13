"""Document storage in MongoDB GridFS (proof of delivery, proof of transfer, delivery documents).

Kept in Mongo so Emergent needs no outside bucket. Each file records the module it belongs to;
downloading it needs view access to that module and the owning document's company.
"""

import hashlib

from bson import ObjectId
from fastapi import HTTPException, UploadFile
from motor.motor_asyncio import AsyncIOMotorGridFSBucket

from app.core import audit
from app.core.db import db
from app.core.ids import new_id, now

MAX_BYTES = 15 * 1024 * 1024
ALLOWED = {"application/pdf", "image/png", "image/jpeg", "image/webp", "image/heic",
           "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
           "application/vnd.openxmlformats-officedocument.wordprocessingml.document"}
AUDIO = {"audio/webm", "audio/ogg", "audio/mpeg", "audio/mp4", "audio/x-m4a", "audio/m4a", "audio/wav", "audio/x-wav",
         "audio/aac", "video/webm"}  # MediaRecorder in Chrome reports audio/webm (sometimes video/webm)
MAX_AUDIO_BYTES = 50 * 1024 * 1024
# Shown in the browser; anything else downloads, so an uploaded file can never run as a page on the app's origin.
INLINE_TYPES = {"image/png", "image/jpeg", "image/webp", "image/gif", "image/heic", "application/pdf"}


async def read_capped(upload, max_bytes: int = MAX_BYTES) -> bytes:
    """P24 (SEC-B-12): read an upload into memory only up to the limit, so a huge file is refused, not loaded."""
    data = await upload.read(max_bytes + 1)
    if len(data) > max_bytes:
        raise HTTPException(413, f"File is over {max_bytes // (1024 * 1024)} MB")
    return data


def serve_headers(name: str | None, content_type: str | None) -> tuple[str, dict]:
    """(media type, headers) for sending a stored upload: escaped filename, inline only for images, PDFs and audio,
    and a sandbox CSP on everything but PDFs (Chrome's PDF viewer will not open inside a sandboxed document)."""
    from urllib.parse import quote
    ctype = (content_type or "application/octet-stream").split(";")[0].strip().lower()
    inline = ctype in INLINE_TYPES or ctype.startswith("audio/") or ctype == "video/webm"
    headers = {"Content-Disposition": f"{'inline' if inline else 'attachment'}; filename*=UTF-8''{quote(name or 'file')}"}
    if ctype != "application/pdf":
        headers["Content-Security-Policy"] = "sandbox; default-src 'none'"
    return (ctype if inline else "application/octet-stream"), headers

# first bytes of each image type, so a renamed file can't pass as a photo
MAGIC = {"image/png": (b"\x89PNG\r\n\x1a\n",), "image/jpeg": (b"\xff\xd8\xff",), "image/webp": (b"RIFF",),
         "image/heic": (b"ftyp",)}


OFFICE_ZIP = {"application/vnd.openxmlformats-officedocument.wordprocessingml.document",
              "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
              "application/vnd.openxmlformats-officedocument.presentationml.presentation"}


def looks_like(ctype: str, data: bytes) -> bool:
    if ctype in OFFICE_ZIP:  # P28 (SEC4-15): .docx and .xlsx are zip containers
        return data.startswith(b"PK\x03\x04")
    sigs = MAGIC.get(ctype)
    if not sigs:
        return True
    if ctype == "image/heic":
        return data[4:8] == b"ftyp"
    if ctype == "image/webp":
        return data[:4] == b"RIFF" and data[8:12] == b"WEBP"
    return any(data.startswith(s) for s in sigs)


bucket = AsyncIOMotorGridFSBucket(db, bucket_name="files")


def backend() -> str:
    """P26D: "gridfs" (default, inside MongoDB) or "sharepoint" (the bytes live in the company's SharePoint site; the
    file's row, metadata and access rules stay here, so every route and serve_headers work unchanged)."""
    from app.core.settings_store import get_setting
    return "sharepoint" if get_setting("FILES_BACKEND", "gridfs") == "sharepoint" else "gridfs"


def sp_path(meta: dict, name: str, fid: str) -> str:
    from app.integrations.m365.sharepoint import folder, safe
    return "/".join([folder(), safe(meta.get("module") or "files"), safe(meta.get("entity") or "file"),
                     safe(meta.get("entity_id") or "none"), f"{fid[-6:]}-{safe(name)}"])


async def save(upload: UploadFile, *, user: dict, module: str, entity: str, entity_id: str, kind: str,
               company_id: str | None, allowed: set[str] | None = None, max_bytes: int = MAX_BYTES,
               data: bytes | None = None) -> dict:
    # read at most one byte past the limit, so an oversized upload is refused without loading it all into memory
    data = data if data is not None else await upload.read(max_bytes + 1)
    if not data:
        raise HTTPException(400, "Empty file")
    if len(data) > max_bytes:
        raise HTTPException(413, f"File is over {max_bytes // (1024 * 1024)} MB")
    ctype = (upload.content_type or "application/octet-stream").split(";")[0].strip()
    if ctype not in (allowed or ALLOWED):
        msg = ("Upload an audio file" if allowed is AUDIO else
               "Upload a photo (JPEG, PNG, WebP or HEIC)" if allowed and not allowed & {"application/pdf"} else
               "Upload a PDF, image, Word or Excel file")
        raise HTTPException(415, msg)
    if not looks_like(ctype, data):
        raise HTTPException(415, f"That file is not a real {ctype.split('/')[1].upper()} image")
    meta = {"module": module, "entity": entity, "entity_id": entity_id, "kind": kind, "company_id": company_id,
            "content_type": ctype, "uploaded_by": {"id": user["_id"], "name": user.get("name")}, "uploaded_at": now()}
    meta["size"] = len(data)  # P27 (SEC3-15): the real size and a checksum, kept even when the bytes live in SharePoint
    meta["sha256"] = hashlib.sha256(data).hexdigest()
    if backend() == "sharepoint":
        from app.integrations.m365.sharepoint import sharepoint
        key = new_id("sp")
        try:
            meta["sp"] = await sharepoint().put(sp_path(meta, upload.filename or "file", key), data, ctype)
        except Exception:  # never lose an upload because SharePoint is down: keep it here and say so
            meta["sp_error"] = True
        else:
            data = b""  # the row stays here, the bytes live in SharePoint
    fid = await bucket.upload_from_stream(upload.filename or "file", data, metadata=meta)
    ref = {"id": str(fid), "name": upload.filename or "file", "kind": kind, "size": meta["size"], "content_type": ctype,
           "uploaded_at": meta["uploaded_at"], "uploaded_by": meta["uploaded_by"]}
    await audit.log(user, "file.uploaded", entity, entity_id, after=ref, company_id=company_id)
    return ref


async def find(file_id: str) -> dict:
    try:
        oid = ObjectId(file_id)
    except Exception:
        raise HTTPException(404, "File not found")
    doc = await db["files.files"].find_one({"_id": oid})
    if not doc:
        raise HTTPException(404, "File not found")
    return doc


async def read(file_id: str) -> bytes:
    doc = await find(file_id)
    sp = (doc.get("metadata") or {}).get("sp")
    if sp and not doc.get("length"):  # the bytes are in SharePoint
        from app.integrations.m365.sharepoint import sharepoint
        try:
            body = await sharepoint().get(sp["item_id"], sp.get("drive_id"))
        except FileNotFoundError:
            raise HTTPException(404, "File not found")
        except Exception:
            raise HTTPException(502, "The file store is not answering. Try again in a moment.")
        want = (doc.get("metadata") or {}).get("sha256")
        if want and hashlib.sha256(body).hexdigest() != want:
            raise HTTPException(502, "The stored file does not match its checksum")
        return body
    stream = await bucket.open_download_stream(ObjectId(file_id))
    return await stream.read()
