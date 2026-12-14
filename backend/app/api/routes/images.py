from io import BytesIO
from pathlib import Path
from uuid import uuid4
import warnings

from fastapi import APIRouter, Depends, File, UploadFile, status
from PIL import Image, UnidentifiedImageError

from ...config import get_settings, resolve_storage_dir
from ...dependencies import get_current_hr
from ...errors import api_error
from ...models import HRUser


router = APIRouter(prefix="/hr/images", tags=["hr-images"])

MAX_IMAGE_SIZE = 5 * 1024 * 1024
IMAGE_FORMATS = {
    "JPEG": ".jpg",
    "PNG": ".png",
    "WEBP": ".webp",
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

    image_format = None
    try:
        # Treat Pillow's decompression-bomb warning as a rejection as well.
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            with Image.open(BytesIO(content)) as image:
                image_format = image.format
                image.verify()
    except (
        UnidentifiedImageError,
        OSError,
        SyntaxError,
        ValueError,
        Image.DecompressionBombError,
        Image.DecompressionBombWarning,
    ):
        image_format = None

    extension = IMAGE_FORMATS.get(image_format or "")
    if extension is None:
        raise api_error(
            "INVALID_IMAGE_FORMAT",
            "Only valid JPEG, PNG, and WebP images are allowed.",
            status.HTTP_400_BAD_REQUEST,
        )

    settings = get_settings()
    upload_dir = resolve_storage_dir(settings.IMAGE_UPLOAD_DIR)
    upload_dir.mkdir(parents=True, exist_ok=True)

    filename = f"{uuid4().hex}{extension}"
    destination = upload_dir / filename
    destination.write_bytes(content)

    return {
        "filename": filename,
        "image_url": f"/uploads/{filename}",
    }
