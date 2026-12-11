from types import SimpleNamespace

import pytest
from google.genai import types

from exercises.ch09.files import has_usable_photo, list_my_files


class FakeArtifacts(SimpleNamespace):
    async def list_artifacts(self):
        return list(self.files)

    async def load_artifact(self, name):
        mime, data = self.files[name]
        return types.Part(inline_data=types.Blob(mime_type=mime, data=data))


@pytest.mark.asyncio
async def test_lists_files():
    ctx = FakeArtifacts(files={"jug.jpg": ("image/jpeg", b"x" * 2000)})
    assert (await list_my_files(ctx))["files"] == [{"name": "jug.jpg", "type": "image/jpeg"}]


@pytest.mark.asyncio
async def test_tiny_photo_does_not_count():
    assert not await has_usable_photo(FakeArtifacts(files={"a.jpg": ("image/jpeg", b"x" * 10)}))
    assert await has_usable_photo(FakeArtifacts(files={"a.jpg": ("image/jpeg", b"x" * 2000)}))
