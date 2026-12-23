"""터미널 채팅 클라이언트."""

import argparse
import os
from datetime import datetime

from rich.text import Text
from textual.app import App, ComposeResult
from textual.widgets import Footer, Header, Input, RichLog
from websockets.asyncio.client import ClientConnection, connect
from websockets.exceptions import ConnectionClosed, InvalidHandshake, InvalidURI

from . import protocol as p
from .tls import client_context


def to_ws_url(address: str) -> str:
    """브라우저용 https 주소를 붙여 넣어도 접속되게 바꾼다."""
    for web, ws in (("https://", "wss://"), ("http://", "ws://")):
        if address.startswith(web):
            return ws + address[len(web):]
    return address


class ChatApp(App):
    TITLE = "cli-chat"
    CSS = """
    RichLog { height: 1fr; padding: 0 1; }
    Input { dock: bottom; margin-bottom: 1; }
    """
    BINDINGS = [("ctrl+q", "quit", "종료")]

    def __init__(self, url: str, nick: str, code: str | None = None) -> None:
        super().__init__()
        self.url = url
        self.nick = nick
        self.code = code
        self.ws: ClientConnection | None = None

    def compose(self) -> ComposeResult:
        yield Header()
        yield RichLog(wrap=True, min_width=0)
        yield Input(placeholder="연결 중...", max_length=p.MAX_TEXT, disabled=True)
        yield Footer()

    def on_mount(self) -> None:
        self.run_worker(self.listen())

    async def listen(self) -> None:
        self.notice(f"{self.url} 에 연결하는 중...")
        try:
            tls = client_context() if self.url.startswith("wss://") else None
            async with connect(self.url, ssl=tls) as ws:
                await ws.send(p.encode("join", nick=self.nick, code=self.code))
                async for raw in ws:
                    self.show(p.decode(raw), ws)
        except (OSError, InvalidURI, InvalidHandshake) as exc:
            self.notice(f"연결할 수 없습니다: {exc}", "red")
        except (ConnectionClosed, p.ProtocolError):
            pass
        self.ws = None
        box = self.query_one(Input)
        box.disabled = True
        box.placeholder = "연결이 끊어졌습니다. Ctrl+Q로 종료하세요."
        self.sub_title = "연결 끊김"
        self.notice("연결이 종료되었습니다.", "red")

    def show(self, data: dict, ws: ClientConnection) -> None:
        kind = data["type"]
        if kind == "message":
            when = datetime.fromtimestamp(data["time"]).strftime("%H:%M")
            color = "green" if data["nick"] == self.nick else "cyan"
            self.query_one(RichLog).write(
                Text.assemble(
                    (f"{when} ", "dim"), (data["nick"], f"bold {color}"), f": {data['text']}"
                )
            )
        elif kind == "welcome":
            self.ws = ws
            self.nick = data["nick"]
            box = self.query_one(Input)
            box.disabled = False
            box.placeholder = "메시지를 입력하고 Enter"
            box.focus()
            self.notice(f"입장했습니다. 접속자: {', '.join(data['users'])}")
        elif kind == "joined":
            self.notice(f"{data['nick']} 님이 들어왔습니다.")
        elif kind == "left":
            self.notice(f"{data['nick']} 님이 나갔습니다.")
        elif kind == "error":
            self.notice(data["text"], "red")
        if "users" in data:
            self.sub_title = f"{self.nick} · {len(data['users'])}명 접속 중"

    def notice(self, text: str, style: str = "dim") -> None:
        self.query_one(RichLog).write(Text(f"* {text}", style=style))

    async def on_input_submitted(self, event: Input.Submitted) -> None:
        text = event.value.strip()
        if not text or self.ws is None:
            return
        try:
            await self.ws.send(p.encode("message", text=text))
        except ConnectionClosed:
            return  # 입력한 글은 지우지 않고 남긴다. 안내는 listen()이 한다.
        event.input.clear()


def main() -> None:
    parser = argparse.ArgumentParser(description="cli-chat 클라이언트")
    parser.add_argument("nick", help="채팅에서 쓸 닉네임")
    parser.add_argument(
        "--server", default=f"ws://127.0.0.1:{p.DEFAULT_PORT}", help="서버 주소 (기본: %(default)s)"
    )
    parser.add_argument(
        "--code",
        default=os.environ.get("CLI_CHAT_CODE") or None,
        help="서버의 참가 코드 (환경 변수 CLI_CHAT_CODE도 가능)",
    )
    args = parser.parse_args()
    try:
        nick = p.clean_nick(args.nick)
    except p.ProtocolError as exc:
        parser.error(str(exc))
    ChatApp(to_ws_url(args.server), nick, args.code).run()


if __name__ == "__main__":
    main()
