import httpx
import pytest

from grovelet.config import Settings
from grovelet.notifications import ChannelDown, MessageRejected, Notification
from grovelet.telegram.channel import TelegramChannel
from grovelet.telegram.client import clip, open_telegram
from tests.telegram_fake import OWNER, TOKEN, FakeTelegram


def test_channel_sends_plain_text_to_the_owner() -> None:
    telegram = FakeTelegram()
    channel = TelegramChannel(telegram.client, OWNER)

    message_id = channel.send(Notification(1, "cron", "<b>дуб</b> *", None, None))

    assert message_id == "101"
    expected = {
        "chat_id": OWNER,
        "text": "<b>дуб</b> *",
        "reply_markup": {"inline_keyboard": []},
    }
    assert telegram.calls == [("sendMessage", expected)]


@pytest.mark.parametrize(
    ("status", "error"),
    [
        (400, MessageRejected),
        (401, ChannelDown),
        (403, ChannelDown),
        (429, ChannelDown),
        (502, ChannelDown),
    ],
)
def test_only_a_bad_message_is_given_up(status: int, error: type[Exception]) -> None:
    telegram = FakeTelegram()
    body = {"ok": False, "description": "why"}
    telegram.failure = httpx.Response(status, json=body)

    with pytest.raises(error, match="why"):
        telegram.client.send_message(OWNER, "x")


def test_token_never_appears_in_errors(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level("DEBUG")
    telegram = FakeTelegram()
    for failure in (
        httpx.ConnectError(f"cannot reach https://api.telegram.org/bot{TOKEN}/"),
        httpx.Response(200, text="<html>"),
    ):
        telegram.failure = failure
        with pytest.raises(ChannelDown) as caught:
            telegram.client.send_message(OWNER, "x")
        assert TOKEN not in str(caught.value)
        assert caught.value.__suppress_context__

    assert TOKEN not in caplog.text
    settings = Settings(telegram_token=TOKEN)  # type: ignore[arg-type]
    assert TOKEN not in repr(settings)


def test_long_text_is_clipped_in_utf16_units() -> None:
    assert clip("я" * 4096) == "я" * 4096
    assert clip("я" * 4097) == "я" * 4095 + "…"
    tree = "\N{DECIDUOUS TREE}"
    assert clip(tree * 2049) == tree * 2047 + "…"


def test_bot_is_off_without_a_token() -> None:
    assert open_telegram(Settings(telegram_token="")) is None  # type: ignore[arg-type]
