import pytest
from google.genai import types

from exercises.ch09.files import has_usable_photo, list_my_photos

JPEG_START = b"\xff\xd8\xff"


class Files:
    """A pretend tool context: a JPEG of the size we choose, a ticket's copy, and a file
    that belongs to all the customer's conversations."""

    def __init__(self, size):
        photo = JPEG_START + b"x" * (size - 3)
        self.files = {"T-0001.txt": b"ticket_id: T-0001", "jug.jpg": photo}
        self.files["user:cat.jpg"] = JPEG_START + b"x" * 2000

    async def list_artifacts(self):
        return list(self.files)

    async def load_artifact(self, name):
        return types.Part.from_bytes(data=self.files[name], mime_type="image/jpeg")


@pytest.mark.asyncio
async def test_a_tiny_photo_does_not_count():
    assert not await has_usable_photo(Files(1023))


@pytest.mark.asyncio
async def test_a_bigger_photo_counts():
    assert await has_usable_photo(Files(1024))


@pytest.mark.asyncio
async def test_only_photos_are_listed():
    assert (await list_my_photos(Files(2000)))["photos"] == ["jug.jpg"]
