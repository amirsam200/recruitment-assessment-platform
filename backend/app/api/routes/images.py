
from uuid import uuid4
from pathlib import Path

from fastapi import APIRouter, Depends, File, UploadFile, status

from ...config import get_settings
from ...dependencies import get_current_hr
from ...errors import api_error
from ...models import HRUser


router = APIRouter(prefix="/hr/images", tags=["hr-images"])

MAX_IMAGE_SIZE = 5 * 1024 * 1024

# Validate the actual file content, not only its extension or MIME header.
IMAGE_SIGNATURES = {
    "jpeg": (b"\xff\xd8\xff", ".jpg"),
    "png": (b"\x89PNG\r\n\x1a\n", ".png"),
    "webp": (b"RIFF", ".webp"),
}


@router.post("", status_code=status.HTTP_201_CREATED)
async def upload_image(
    file: UploadFile = File(...),
    user: HRUser = Depends(get_current_hr),
):
    content = await file.read(MAX_IMAGE_SIZE + 1)
    await file.close()

    if not content:
        raise api_error(
            "EMPTY_IMAGE",
            "The uploaded file is empty.",
            status.HTTP_400_BAD_REQUEST,
        )

    if len(content) > MAX_IMAGE_SIZE:
        raise api_error(
            "IMAGE_TOO_LARGE",
            "Image size must not exceed 5 MB.",
            status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
        )

    extension = None

    for image_type, (signature, ext) in IMAGE_SIGNATURES.items():
        if content.startswith(signature):
            if image_type == "webp" and content[8:12] != b"WEBP":
                continue
            extension = ext
            break

    if extension is None:
        raise api_error(
            "INVALID_IMAGE_FORMAT",
            "Only JPEG, PNG, and WebP images are allowed.",
            status.HTTP_400_BAD_REQUEST,
        )

    settings = get_settings()
    upload_dir = Path(settings.IMAGE_UPLOAD_DIR)
    upload_dir.mkdir(parents=True, exist_ok=True)

    filename = f"{uuid4().hex}{extension}"
    destination = upload_dir / filename
    destination.write_bytes(content)

    return {
        "filename": filename,
        "image_url": f"/uploads/{filename}",
    }
