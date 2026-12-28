"""Chapter 9 exercise: list the customer's photos, and ignore those too small to show anything."""

from google.adk.tools.tool_context import ToolContext

from wendlow_support.uploads import photo_type

MIN_PHOTO_BYTES = 1024


async def list_my_photos(tool_context: ToolContext) -> dict:
    """List the photos the customer has uploaded in this conversation.

    Use this when the customer asks which photos you have received.

    Returns:
        A dict with "status" ("found" or "none") and "photos", a list of file names.
    """
    photos = []
    for name in await tool_context.list_artifacts():
        if name.startswith("user:"):
            continue  # it belongs to all their sessions, not to this one
        part = await tool_context.load_artifact(name)
        if part and part.inline_data and photo_type(part.inline_data.data):
            photos.append(name)
    return {"status": "found" if photos else "none", "photos": photos}


async def has_usable_photo(tool_context: ToolContext) -> bool:
    """Like _has_photo in wendlow_support/tools.py, but a photo must be at least 1 KB."""
    for name in await tool_context.list_artifacts():
        if name.startswith("user:"):
            continue
        part = await tool_context.load_artifact(name)
        data = part.inline_data.data if part and part.inline_data else None
        if photo_type(data) and len(data) >= MIN_PHOTO_BYTES:
            return True
    return False
