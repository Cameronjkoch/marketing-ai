"""Images attached to drafts, so a social post is ready to go with its picture.

Files live on the persistent disk at data/images/<draft id>/<random name>.<ext>, and
the draft's meta["images"] lists them in order. We trust the file's bytes, never its
name or the browser's content type: only real PNG, JPEG, GIF and WebP files are kept.
"""
import re
import shutil
import uuid

from . import config, store

MAX_BYTES = 10 * 1024 * 1024  # per image
MAX_PER_DRAFT = 10
NAME_RE = re.compile(r"^[0-9a-f]{32}\.(png|jpg|gif|webp)$")
MIME = {"png": "image/png", "jpg": "image/jpeg", "gif": "image/gif", "webp": "image/webp"}


def folder(draft_id: int):
    return config.DATA_DIR / "images" / str(int(draft_id))


def kind_of(head: bytes) -> str | None:
    """The real image type from the file's first bytes, or None if it isn't one we accept."""
    if head.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png"
    if head.startswith(b"\xff\xd8\xff"):
        return "jpg"
    if head[:6] in (b"GIF87a", b"GIF89a"):
        return "gif"
    if head[:4] == b"RIFF" and head[8:12] == b"WEBP":
        return "webp"
    return None


def names(draft: dict) -> list[str]:
    return [n for n in draft["meta"].get("images", []) if NAME_RE.match(n)]


def path(draft_id: int, name: str):
    """File path for an image of this draft, or None if the name isn't one of ours."""
    if not NAME_RE.match(name):
        return None
    p = folder(draft_id) / name
    return p if p.is_file() else None


def add(draft: dict, data: bytes) -> str:
    """Save one upload. Raises ValueError with a plain reason if it's refused."""
    if len(names(draft)) >= MAX_PER_DRAFT:
        raise ValueError(f"A draft can hold {MAX_PER_DRAFT} images. Remove one first.")
    if not data:
        raise ValueError("That file was empty.")
    if len(data) > MAX_BYTES:
        raise ValueError(f"Images can be up to {MAX_BYTES // (1024 * 1024)} MB.")
    ext = kind_of(data[:16])
    if not ext:
        raise ValueError("Only PNG, JPEG, GIF and WebP images can be attached.")
    name = f"{uuid.uuid4().hex}.{ext}"
    folder(draft["id"]).mkdir(parents=True, exist_ok=True)
    (folder(draft["id"]) / name).write_bytes(data)
    store.set_meta(draft["id"], images=names(draft) + [name])
    draft["meta"]["images"] = names(draft) + [name]
    return name


def remove(draft: dict, name: str) -> bool:
    if name not in names(draft):
        return False
    p = path(draft["id"], name)
    if p:
        p.unlink()
    left = [n for n in names(draft) if n != name]
    store.set_meta(draft["id"], images=left)
    draft["meta"]["images"] = left
    if not left:
        shutil.rmtree(folder(draft["id"]), ignore_errors=True)
    return True
