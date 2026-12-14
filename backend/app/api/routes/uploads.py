from fastapi import APIRouter, HTTPException, status

from ...services.storage import get_storage, run_storage


router = APIRouter(tags=["uploads"])


@router.get("/uploads/{filename}")
async def get_uploaded_image(filename: str):
    """Serve exam images through the configured storage adapter.

    Image URLs remain application-relative and public in this MVP. Private
    authorization/signed URLs are a separate security enhancement.
    """
    try:
        return await run_storage(get_storage().image_response, filename)
    except (FileNotFoundError, ValueError):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Image not found.",
        )
