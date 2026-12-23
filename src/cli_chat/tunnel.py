"""cloudflared로 이 PC의 서버에 임시 인터넷 주소를 붙인다."""

import asyncio
import re
import shutil
from contextlib import asynccontextmanager

URL = re.compile(r"https://(?!api\.)[a-z0-9-]+\.trycloudflare\.com")
START_TIMEOUT = 40


class TunnelError(RuntimeError):
    pass


async def _wait_ready(stream: asyncio.StreamReader) -> str:
    """주소가 발급되고 터널이 실제로 연결될 때까지 로그를 읽는다."""
    url = None
    last = ""
    while raw := await stream.readline():
        last = raw.decode(errors="replace").strip() or last
        if url is None and (found := URL.search(last)):
            url = found.group()
        if url and "Registered tunnel connection" in last:
            return url
    raise TunnelError(f"cloudflared가 종료되었습니다: {last}")


async def _drain(stream: asyncio.StreamReader) -> None:
    # 계속 읽지 않으면 파이프가 가득 차서 cloudflared가 멈춘다.
    while await stream.read(4096):
        pass


@asynccontextmanager
async def open_tunnel(port: int):
    """(공개 주소, 프로세스)를 돌려주고, 끝나면 터널을 닫는다."""
    exe = shutil.which("cloudflared")
    if exe is None:
        raise TunnelError("cloudflared가 필요합니다. README의 설치 방법을 참고하세요.")
    proc = await asyncio.create_subprocess_exec(
        exe, "tunnel", "--no-autoupdate", "--url", f"http://127.0.0.1:{port}",
        stdout=asyncio.subprocess.DEVNULL,
        stderr=asyncio.subprocess.PIPE,
    )
    drain = None
    try:
        try:
            url = await asyncio.wait_for(_wait_ready(proc.stderr), START_TIMEOUT)
        except asyncio.TimeoutError:
            raise TunnelError("터널 연결 시간이 초과되었습니다. 네트워크를 확인하세요.") from None
        drain = asyncio.create_task(_drain(proc.stderr))
        yield url, proc
    finally:
        if drain:
            drain.cancel()
        if proc.returncode is None:
            proc.terminate()
        await proc.wait()
