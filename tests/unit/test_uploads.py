"""Chapter 9: what customers upload, what they say, and storage that is slow or down."""

import asyncio
from types import SimpleNamespace

import pytest
from google.adk.apps import App
from google.adk.artifacts import InMemoryArtifactService
from google.genai import types

from services import payments
from tests.fakes import JPEG, ScriptedLlm
from tests.helpers import run_app
from tests.unit.test_artifacts import PHOTO, REFUND, tool_results
from tests.unit.test_refund_timing import SlowCtx
from wendlow_support import archive, tools, uploads
from wendlow_support.agent import app
from wendlow_support.tools import _has_photo, _needs_photo, issue_refund
from wendlow_support.uploads import checked, photo_type, safe_name


def the_bot(*replies):
    """The bot's own App, with scripted models."""
    root = app.root_agent.model_copy(deep=True)
    for node in root.graph.nodes:
        if node.name == "classifier":
            node.model = ScriptedLlm(replies=['{"category": "refund"}'] * 2)
        if node.name == "refund_agent":
            node.model = ScriptedLlm(replies=list(replies))
    return App(name=app.name, root_agent=root, plugins=app.plugins)


def upload(name, label, data=JPEG):
    return types.Part(inline_data=types.Blob(mime_type=label, data=data, display_name=name))


HEIC = b"\x00\x00\x00\x18ftypheic" + b"x" * 2000


@pytest.mark.parametrize(
    "file, paid",
    [
        (PHOTO, True),
        (upload("IMG_1.heic", "image/heif", HEIC), True),  # an iPhone photo
        (upload("IMG_2.HEIC", "", HEIC), True),
        (upload("../../jug.jpg", "image/jpeg"), True),
        (upload("T-0001.txt", "image/jpeg"), True),
        (upload("jug.jpg", "image/jpeg", b"This is only text."), False),
        (upload("jug.jpg", "image/jpeg", b""), False),
        (upload("notes.txt", "text/plain", b"Here is my photo."), False),
    ],
)
@pytest.mark.asyncio
async def test_the_bots_own_app_checks_what_is_in_an_upload(file, paid):
    events, _ = await run_app(
        the_bot(REFUND, "Done."),
        [types.Part(text="My jug cracked"), file],
        artifact_service=InMemoryArtifactService(),
    )
    assert tool_results(events)[-1]["status"] == ("refunded" if paid else "needs_photo")
    assert len(payments.REFUNDS) == paid


def test_photo_types():
    assert photo_type(b"\x89PNG\r\n\x1a\n....") == "image/png"
    assert photo_type(b"RIFF\x00\x00\x00\x00WEBPVP8 ") == "image/webp"
    assert photo_type(b"GIF89a......") is None
    assert photo_type(None) is None


def test_customers_cannot_choose_a_special_name():
    assert safe_name("cracked-jug.jpg") == "cracked-jug.jpg"
    assert safe_name("user:cat.jpg") == "user_cat.jpg"
    assert safe_name("T-0001.txt") == "upload T-0001.txt"
    assert safe_name("") is None and safe_name(None) is None
    long = "a" + " " * 70 + "T-0001.txt"  # one character is cut, and then only spaces are left
    assert safe_name(long) == "upload T-0001.txt"


def test_a_label_with_a_space_in_front_is_checked_too():
    file = checked(upload("jug.jpg", " image/jpeg", b"This is only text."))
    assert file.inline_data.mime_type == "application/octet-stream"


class Files:
    """A pretend tool context that holds these files."""

    def __init__(self, **files):
        self.files = {name.replace("_", ":", 1): data for name, data in files.items()}

    async def list_artifacts(self):
        return list(self.files)

    async def load_artifact(self, name):
        return types.Part.from_bytes(data=self.files[name], mime_type="image/jpeg")


@pytest.mark.asyncio
async def test_every_file_of_this_session_is_checked_and_no_other():
    assert await _has_photo(Files(ticket=b"ticket_id: T-0001", jug=JPEG))
    assert not await _has_photo(Files(user_cat=JPEG))  # "user:cat", from another session
    assert not await _has_photo(Files(jug=b"only text"))  # whatever its label says


@pytest.mark.parametrize(
    "said, reason, needed",
    [
        ("I'd like a refund", "SMASHED jug", True),
        ("I'd like a refund", "customer request", True),  # an unknown reason
        ("It arrived in pieces", "wrong item", True),
        ("I'd like a refund", "wrong item, and it is cracked", True),
        ("It doesn\u2019t work", "change of mind", True),
        ("Not damaged, but one mug is cracked", "change of mind", True),
        ("Nothing is broken, I just don't need them", "change of mind", False),
        ("They're unopened and undamaged", "change-of-mind return", False),
        ("It isn't damaged or scratched", "Customer doesn't want it", False),
        ("You sent a toaster", "wrong item sent", False),
        ('[Uploaded Artifact: "damaged-box.jpg"]', "missing item", False),
        ("[Uploaded a photo] My jug is cracked", "missing item", True),  # the customer's words
        ('[Uploaded Artifact: "jug.jpg"] It is cracked', "missing item", True),
    ],
)
def test_which_refunds_need_a_photo(said, reason, needed):
    assert _needs_photo(reason, SlowCtx("olivia", said)) is needed


@pytest.mark.asyncio
async def test_the_bot_said_damaged_but_the_customer_did_not():
    ctx = SlowCtx("olivia", "I changed my mind")
    reply = types.Content(role="model", parts=[types.Part(text="Is it damaged?")])
    ctx.session.events.append(SimpleNamespace(author="refund_agent", content=reply))
    assert not _needs_photo("change of mind", ctx)


@pytest.mark.asyncio
async def test_someone_elses_order_never_reaches_the_photo_check():
    ctx = SlowCtx("olivia", "The leg is cracked", photo=False)
    result = await issue_refund("WH-10452", "10.00", "cracked leg", ctx)
    assert result["status"] == "error" and "No order" in result["message"]


class Down(InMemoryArtifactService):
    """Storage that fails, or hangs, when one of its methods is called."""

    def __init__(self, method, hangs):
        super().__init__()

        async def broken(**kwargs):
            if hangs:
                await asyncio.Event().wait()  # for ever
            raise ConnectionError("storage is down")

        object.__setattr__(self, method, broken)


@pytest.mark.parametrize("hangs", [False, True])
@pytest.mark.parametrize("method", ["save_artifact", "list_artifact_keys", "load_artifact"])
@pytest.mark.asyncio
async def test_the_customer_gets_a_reply_and_a_ticket_when_storage_is_down(
    method, hangs, monkeypatch
):
    for module in (archive, tools, uploads):
        monkeypatch.setattr(module, "WAIT_SECONDS", 0.05)
    async with asyncio.timeout(10):
        _, session = await run_app(
            the_bot(REFUND, "I'll pass this to the team."),
            [types.Part(text="My jug cracked"), PHOTO],
            artifact_service=Down(method, hangs),
        )
    assert session.state["last_reply"] == "I'll pass this to the team."
    assert session.state["last_ticket"] in session.state["user:open_tickets"]
    assert payments.REFUNDS == []


class HasTicket(InMemoryArtifactService):
    """Storage that already holds the copy of an earlier ticket."""

    async def list_artifact_keys(self, **kwargs):
        return ["T-0042.txt", *await super().list_artifact_keys(**kwargs)]


@pytest.mark.asyncio
async def test_the_model_is_told_about_uploads_but_not_ticket_copies():
    bot, artifacts = the_bot("Thank you."), HasTicket()
    file = upload("user:cat.jpg", "image/jpeg")
    _, session = await run_app(
        bot, [types.Part(text="My jug cracked"), file], artifact_service=artifacts
    )
    agent = next(n for n in bot.root_agent.graph.nodes if n.name == "refund_agent")
    asked = agent.model.requests[0]
    assert "load_artifacts" in asked.tools_dict
    told = f"{asked.config.system_instruction} {asked.contents}"
    assert '["user_cat.jpg"]' in told and "T-0042" not in told
    where = {"app_name": app.name, "user_id": "olivia", "session_id": session.id}
    assert "user_cat.jpg" in await artifacts.list_artifact_keys(**where)
    name = f"{session.state['last_ticket']}.txt"
    copy = await artifacts.load_artifact(filename=name, **where)
    assert b"My jug cracked" in copy.inline_data.data


@pytest.mark.parametrize("hangs", [False, True])
@pytest.mark.asyncio
async def test_a_model_that_opens_a_file_while_storage_is_down_gets_an_answer(hangs, monkeypatch):
    for module in (archive, tools, uploads):
        monkeypatch.setattr(module, "WAIT_SECONDS", 0.05)
    load = ("load_artifacts", {"artifact_names": ["jug.jpg"]})
    async with asyncio.timeout(10):
        events, session = await run_app(
            the_bot(load, "I'll pass this to the team."),
            [types.Part(text="My jug cracked"), PHOTO],
            artifact_service=Down("list_artifact_keys", hangs),
        )
    assert tool_results(events)[-1]["status"] == "error"
    assert session.state["last_reply"] == "I'll pass this to the team."


@pytest.mark.asyncio
async def test_a_file_that_cannot_be_saved_still_gets_a_safe_name_and_a_true_label():
    file = upload("user:cat.jpg", "image/jpeg", b"This is only text.")
    _, session = await run_app(
        the_bot("Thank you."),
        [types.Part(text="My jug cracked"), file],
        artifact_service=Down("save_artifact", hangs=False),
    )
    kept = session.events[0].content.parts[1].inline_data
    assert (kept.display_name, kept.mime_type) == ("user_cat.jpg", "application/octet-stream")
