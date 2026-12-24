import asyncio

import pytest
from textual.widgets import Input, RichLog
from websockets.asyncio.client import connect

from cli_chat import protocol as p
from cli_chat import tunnel
from cli_chat.client import ChatApp, to_ws_url
from cli_chat.server import start
from cli_chat.tunnel import TunnelError, open_tunnel


@pytest.fixture
async def url():
    async with start("127.0.0.1", 0) as server:
        yield f"ws://127.0.0.1:{server.sockets[0].getsockname()[1]}"


async def recv(ws):
    return p.decode(await asyncio.wait_for(ws.recv(), 2))


async def join(ws, nick):
    await ws.send(p.encode("join", nick=nick))
    return await recv(ws)


async def test_two_people_chat(url):
    async with connect(url) as a, connect(url) as b:
        assert (await join(a, "철수"))["users"] == ["철수"]
        assert (await join(b, "영희"))["users"] == ["영희", "철수"]
        assert (await recv(a))["type"] == "joined"
        await a.send(p.encode("message", text="안녕"))
        for ws in (a, b):
            got = await recv(ws)
            assert (got["nick"], got["text"]) == ("철수", "안녕")
        await b.close()
        left = await recv(a)
        assert (left["type"], left["users"]) == ("left", ["철수"])


async def test_duplicate_nick_rejected_and_owner_kept(url):
    async with connect(url) as a, connect(url) as b:
        await join(a, "철수")
        assert (await join(b, "철수"))["type"] == "error"
        await b.wait_closed()
        await a.send(p.encode("message", text="아직 있음"))
        assert (await recv(a))["text"] == "아직 있음"


@pytest.mark.parametrize("bad", ["not json", "[]", '{"type":"x"}', '{"type":"message","text":1}'])
async def test_bad_message_keeps_connection(url, bad):
    async with connect(url) as a:
        await join(a, "철수")
        await a.send(bad)
        assert (await recv(a))["type"] == "error"
        await a.send(p.encode("message", text="정상"))
        assert (await recv(a))["text"] == "정상"


def test_control_characters_removed():
    assert p.clean_text("\x1b[2J안녕") == "[2J안녕"


async def wait_for(pilot, check):
    for _ in range(100):
        if check():
            return
        await pilot.pause(0.02)
    raise AssertionError("시간 초과")


def log_text(app):
    return "\n".join(line.text for line in app.query_one(RichLog).lines)


async def test_client_sends_and_shows_messages(url):
    app = ChatApp(url, "철수")
    async with app.run_test() as pilot, connect(url) as other:
        await wait_for(pilot, lambda: app.ws is not None)
        await join(other, "영희")
        await other.send(p.encode("message", text="[bold]반가워[/bold]"))
        await wait_for(pilot, lambda: "영희: [bold]반가워[/bold]" in log_text(app))
        await recv(other)
        app.query_one(Input).value = "나도"
        await pilot.press("enter")
        assert (await recv(other))["text"] == "나도"
        await wait_for(pilot, lambda: "철수: 나도" in log_text(app))
        assert app.query_one(Input).value == ""


async def test_client_reports_refused_connection():
    app = ChatApp("ws://127.0.0.1:1", "철수")
    async with app.run_test() as pilot:
        await wait_for(pilot, lambda: "연결할 수 없습니다" in log_text(app))


@pytest.mark.parametrize("code, ok", [("secret-code", True), ("wrong", False), (None, False), (1, False)])
async def test_join_code(code, ok):
    async with start("127.0.0.1", 0, "secret-code") as server:
        port = server.sockets[0].getsockname()[1]
        async with connect(f"ws://127.0.0.1:{port}") as ws:
            await ws.send(p.encode("join", nick="철수", code=code))
            assert (await recv(ws))["type"] == ("welcome" if ok else "error")


def test_web_address_converted():
    assert to_ws_url("https://a-b.trycloudflare.com") == "wss://a-b.trycloudflare.com"
    assert to_ws_url("ws://127.0.0.1:1") == "ws://127.0.0.1:1"


OK = (
    "echo 'INF | https://a-b-c.trycloudflare.com |' >&2\necho >&2\n"
    "echo 'INF Registered tunnel connection' >&2\nexec sleep 30\n"
)


@pytest.fixture
def cloudflared(tmp_path, monkeypatch):
    def install(script, lookup=lambda host: True):
        exe = tmp_path / "cloudflared"
        exe.write_text("#!/bin/sh\n" + script)
        exe.chmod(0o755)
        monkeypatch.setattr(tunnel.shutil, "which", lambda name: str(exe))
        monkeypatch.setattr(tunnel, "_lookup", lookup)
        monkeypatch.setattr(tunnel, "DNS_INTERVAL", 0.01)
        monkeypatch.setattr(tunnel, "DNS_TIMEOUT", 0.1)

    return install


async def test_tunnel_opens_after_dns_is_ready(cloudflared):
    answers = iter([False, None, True])
    cloudflared(OK, lambda host: next(answers))
    async with open_tunnel(1234) as (url, proc):
        assert url == "https://a-b-c.trycloudflare.com"
        assert proc.returncode is None
        assert next(answers, "모두 사용") == "모두 사용"
    assert proc.returncode is not None


async def test_unregistered_address_is_not_shown(cloudflared, monkeypatch):
    monkeypatch.setattr(tunnel, "NOTIFY_INTERVAL", 0.03)
    cloudflared("echo 'x ERR some problem' >&2\n" + OK, lambda host: False)
    notices = []
    with pytest.raises(TunnelError, match="등록되지 않았습니다") as info:
        async with open_tunnel(1234, notices.append):
            pass
    assert "some problem" in str(info.value)
    assert "http2" not in str(info.value)  # 연결은 됐으므로 새 주소로 다시 시작하지 않는다.
    assert any("분 지남" in n for n in notices)


async def test_exit_while_waiting_is_reported(cloudflared, monkeypatch):
    cloudflared(OK.replace("exec sleep 30", "sleep 0.05"), lambda host: False)
    monkeypatch.setattr(tunnel, "DNS_TIMEOUT", 5)
    with pytest.raises(TunnelError, match="종료되었습니다"):
        async with open_tunnel(1234):
            pass


async def test_falls_back_to_http2(cloudflared):
    cloudflared('case "$*" in *quic*) exit 1;; esac\n' + OK)
    async with open_tunnel(1234) as (url, _):
        assert url == "https://a-b-c.trycloudflare.com"


async def test_unknown_dns_does_not_block(cloudflared):
    cloudflared(OK, lambda host: None)
    async with open_tunnel(1234) as (url, _):
        assert url


async def test_tunnel_failure_is_reported(cloudflared):
    cloudflared("echo 'ERR https://api.trycloudflare.com failed' >&2\nexit 1\n")
    with pytest.raises(TunnelError, match="failed"):
        async with open_tunnel(1234):
            pass
