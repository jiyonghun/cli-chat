"""접속한 모든 사람에게 메시지를 전달하는 채팅 서버."""

import argparse
import asyncio
import hmac
import logging
import os
import secrets
import signal
import time

from websockets.asyncio.server import ServerConnection, broadcast, serve
from websockets.exceptions import ConnectionClosed

from . import protocol as p
from .tunnel import TunnelError, open_tunnel

log = logging.getLogger("cli_chat.server")
JOIN_TIMEOUT = 10


class ChatServer:
    def __init__(self, code: str | None = None) -> None:
        self.code = code
        self.clients: dict[str, ServerConnection] = {}

    @property
    def users(self) -> list[str]:
        return sorted(self.clients)

    def send_all(self, type_: str, **fields) -> None:
        broadcast(self.clients.values(), p.encode(type_, **fields))

    async def handle(self, ws: ServerConnection) -> None:
        try:
            nick = await self._join(ws)
        except (p.ProtocolError, TimeoutError) as exc:
            await self._reject(ws, str(exc) or "입장 시간이 초과되었습니다.")
            return
        except ConnectionClosed:
            return

        log.info("입장: %s", nick)
        try:
            await ws.send(p.encode("welcome", nick=nick, users=self.users))
            broadcast(
                [c for n, c in self.clients.items() if n != nick],
                p.encode("joined", nick=nick, users=self.users),
            )
            async for raw in ws:
                try:
                    data = p.decode(raw)
                    if data["type"] != "message":
                        raise p.ProtocolError("알 수 없는 메시지 종류입니다.")
                    text = p.clean_text(data.get("text"))
                except p.ProtocolError as exc:
                    await ws.send(p.encode("error", text=str(exc)))
                    continue
                self.send_all("message", nick=nick, text=text, time=time.time())
        except ConnectionClosed:
            pass
        finally:
            del self.clients[nick]
            log.info("퇴장: %s", nick)
            self.send_all("left", nick=nick, users=self.users)

    async def _join(self, ws: ServerConnection) -> str:
        data = p.decode(await asyncio.wait_for(ws.recv(), JOIN_TIMEOUT))
        if data["type"] != "join":
            raise p.ProtocolError("먼저 입장해야 합니다.")
        if self.code is not None:
            given = data.get("code")
            if not isinstance(given, str) or not hmac.compare_digest(
                given.encode(errors="replace"), self.code.encode()
            ):
                raise p.ProtocolError("참가 코드가 올바르지 않습니다.")
        nick = p.clean_nick(data.get("nick"))
        # 확인과 등록 사이에 await가 없어야 같은 닉네임이 동시에 들어오지 못한다.
        if nick in self.clients:
            raise p.ProtocolError(f"'{nick}'은(는) 이미 사용 중인 닉네임입니다.")
        self.clients[nick] = ws
        return nick

    @staticmethod
    async def _reject(ws: ServerConnection, reason: str) -> None:
        try:
            await ws.send(p.encode("error", text=reason))
            await ws.close(1008)
        except ConnectionClosed:
            pass


def start(host: str, port: int, code: str | None = None):
    return serve(ChatServer(code).handle, host, port, max_size=p.MAX_FRAME)


async def run(host: str, port: int, code: str | None, public: bool) -> None:
    # kill로 종료해도 Ctrl+C처럼 정리해서 터널이 남지 않게 한다.
    signal.signal(signal.SIGTERM, signal.getsignal(signal.SIGINT))
    async with start(host, port, code) as server:
        log.info("서버 시작: ws://%s:%d (종료: Ctrl+C)", host, port)
        if not public:
            await server.serve_forever()
            return
        log.info("인터넷 주소를 만들고 접속되는지 확인하는 중... (최대 몇 분)")
        async with open_tunnel(port, log.info) as (url, tunnel):
            print(
                "\n다른 네트워크에서도 아래 명령으로 들어올 수 있습니다."
                "\n참가 코드가 들어 있으니 초대할 사람에게만 보내세요.\n"
                f"\n  cli-chat 닉네임 --server {url} --code={code}\n",
                flush=True,
            )
            await tunnel.wait()
            raise TunnelError("인터넷 연결 터널이 끊어졌습니다. 서버를 다시 시작하세요.")


def main() -> None:
    parser = argparse.ArgumentParser(description="cli-chat 서버")
    parser.add_argument(
        "--public",
        action="store_true",
        help="다른 네트워크에서도 접속할 수 있는 임시 인터넷 주소 만들기 (cloudflared 필요)",
    )
    parser.add_argument(
        "--code",
        default=os.environ.get("CLI_CHAT_CODE") or None,
        help=f"참가 코드, {p.MIN_CODE}자 이상 (환경 변수 CLI_CHAT_CODE도 가능, --public이면 자동 생성)",
    )
    parser.add_argument(
        "--host",
        default="127.0.0.1",
        help="같은 네트워크의 다른 PC도 받으려면 0.0.0.0 (기본: 이 PC만)",
    )
    parser.add_argument("--port", type=int, default=p.DEFAULT_PORT)
    args = parser.parse_args()
    if args.code is not None and len(args.code) < p.MIN_CODE:
        parser.error(f"참가 코드는 {p.MIN_CODE}자 이상이어야 합니다.")
    if args.public and args.host not in ("127.0.0.1", "0.0.0.0"):
        parser.error("--public은 --host 127.0.0.1 또는 0.0.0.0과만 쓸 수 있습니다.")
    code = args.code or (secrets.token_hex(8) if args.public else None)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
    logging.getLogger("websockets").setLevel(logging.WARNING)
    try:
        asyncio.run(run(args.host, args.port, code, args.public))
    except KeyboardInterrupt:
        pass
    except TunnelError as exc:
        parser.exit(1, f"{exc}\n")
    except OSError as exc:
        parser.exit(1, f"서버를 시작할 수 없습니다: {exc}\n")


if __name__ == "__main__":
    main()
