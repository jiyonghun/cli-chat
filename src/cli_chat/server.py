"""접속한 모든 사람에게 메시지를 전달하는 채팅 서버."""

import argparse
import asyncio
import logging
import time

from websockets.asyncio.server import ServerConnection, broadcast, serve
from websockets.exceptions import ConnectionClosed

from . import protocol as p

log = logging.getLogger("cli_chat.server")
JOIN_TIMEOUT = 10


class ChatServer:
    def __init__(self) -> None:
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


def start(host: str, port: int):
    return serve(ChatServer().handle, host, port, max_size=p.MAX_FRAME)


async def run(host: str, port: int) -> None:
    async with start(host, port) as server:
        log.info("서버 시작: ws://%s:%d (종료: Ctrl+C)", host, port)
        await server.serve_forever()


def main() -> None:
    parser = argparse.ArgumentParser(description="cli-chat 서버")
    parser.add_argument(
        "--host",
        default="127.0.0.1",
        help="같은 네트워크의 다른 PC도 받으려면 0.0.0.0 (기본: 이 PC만)",
    )
    parser.add_argument("--port", type=int, default=p.DEFAULT_PORT)
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
    logging.getLogger("websockets").setLevel(logging.WARNING)
    try:
        asyncio.run(run(args.host, args.port))
    except KeyboardInterrupt:
        pass
    except OSError as exc:
        parser.exit(1, f"서버를 시작할 수 없습니다: {exc}\n")


if __name__ == "__main__":
    main()
