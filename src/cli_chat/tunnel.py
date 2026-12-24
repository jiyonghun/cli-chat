"""cloudflared로 이 PC의 서버에 임시 인터넷 주소를 붙인다."""

import asyncio
import json
import re
import shutil
import urllib.parse
import urllib.request
from collections import deque
from contextlib import asynccontextmanager

from .tls import client_context

URL = re.compile(r"https://(?!api\.)[a-z0-9-]+\.trycloudflare\.com")
START_TIMEOUT = 40
# Cloudflare가 새 주소를 DNS에 올리는 데 20분 넘게 걸린 사례가 있다.
DNS_TIMEOUT = 30 * 60
DNS_INTERVAL = 5
NOTIFY_INTERVAL = 60
# 기본 방식(QUIC, UDP)을 막는 네트워크가 있어 실패하면 HTTP/2(TCP)로 다시 시도한다.
PROTOCOLS = ("quic", "http2")


class TunnelError(RuntimeError):
    pass


class AddressError(TunnelError):
    """터널은 연결됐지만 주소가 열리지 않았을 때. 연결 방식을 바꿔도 소용없다."""


def _lookup(host: str) -> bool | None:
    """주소가 등록됐으면 True, 없으면 False, 확인할 수 없으면 None.

    운영체제로 조회하면 "없는 주소"라는 답이 PC에 저장되어 이후 접속까지 막히므로
    HTTPS로 Cloudflare DNS에 직접 물어본다.
    """
    query = urllib.parse.urlencode({"name": host, "type": "A"})
    request = urllib.request.Request(
        f"https://cloudflare-dns.com/dns-query?{query}",
        headers={"Accept": "application/dns-json"},
    )
    try:
        with urllib.request.urlopen(request, timeout=5, context=client_context()) as res:
            return bool(json.load(res).get("Answer"))
    except (OSError, ValueError):
        return None


async def _wait_dns(host: str, proc: asyncio.subprocess.Process, notify) -> None:
    now = asyncio.get_running_loop().time
    started = now()
    next_notice = started + NOTIFY_INTERVAL
    while True:
        if proc.returncode is not None:
            raise TunnelError("주소를 기다리는 동안 cloudflared가 종료되었습니다.")
        found = await asyncio.to_thread(_lookup, host)
        if found:
            return
        if now() - started >= DNS_TIMEOUT:
            if found is None:
                return  # 확인할 방법이 없을 뿐이므로 막지 않는다.
            raise AddressError("주소를 받았지만 인터넷에 등록되지 않았습니다.")
        if now() >= next_notice:
            next_notice += NOTIFY_INTERVAL
            notify(f"Cloudflare가 주소를 여는 중... ({(now() - started) / 60:.0f}분 지남)")
        await asyncio.sleep(DNS_INTERVAL)


async def _read_log(stream: asyncio.StreamReader, log: deque, ready: asyncio.Future) -> None:
    # 끝까지 계속 읽지 않으면 파이프가 가득 차서 cloudflared가 멈춘다.
    url = None
    while raw := await stream.readline():
        line = raw.decode(errors="replace").strip()
        if line:
            log.append(line)
        if url is None and (found := URL.search(line)):
            url = found.group()
        if url and "Registered tunnel connection" in line and not ready.done():
            ready.set_result(url)
    if not ready.done():
        ready.set_exception(TunnelError("cloudflared가 종료되었습니다."))


async def _start(exe: str, port: int, protocol: str, notify):
    proc = await asyncio.create_subprocess_exec(
        exe, "tunnel", "--no-autoupdate", "--protocol", protocol,
        "--url", f"http://127.0.0.1:{port}",
        stdout=asyncio.subprocess.DEVNULL,
        stderr=asyncio.subprocess.PIPE,
    )
    log: deque[str] = deque(maxlen=200)
    ready = asyncio.get_running_loop().create_future()
    reader = asyncio.create_task(_read_log(proc.stderr, log, ready))
    try:
        try:
            url = await asyncio.wait_for(ready, START_TIMEOUT)
        except asyncio.TimeoutError:
            raise TunnelError("터널 연결 시간이 초과되었습니다.") from None
        notify("터널이 연결되었습니다. 주소가 열릴 때까지 기다립니다. 끄지 마세요.")
        await _wait_dns(urllib.parse.urlsplit(url).hostname, proc, notify)
    except TunnelError as exc:
        lines = list(log)  # 우리가 끄면서 생기는 오류는 제외한다.
        await _stop(proc, reader)
        problems = [x for x in lines if " ERR " in f" {x} " or " WRN " in f" {x} "]
        raise type(exc)("\n    ".join([str(exc), *problems[-4:]])) from None
    except BaseException:
        await _stop(proc, reader)
        raise
    return url, proc, reader


async def _stop(proc: asyncio.subprocess.Process, reader: asyncio.Task) -> None:
    if proc.returncode is None:
        proc.terminate()
    await proc.wait()
    await asyncio.wait([reader], timeout=1)
    reader.cancel()


@asynccontextmanager
async def open_tunnel(port: int, notify=lambda text: None):
    """접속이 확인된 (공개 주소, 프로세스)를 돌려주고, 끝나면 터널을 닫는다."""
    exe = shutil.which("cloudflared")
    if exe is None:
        raise TunnelError("cloudflared가 필요합니다. README의 설치 방법을 참고하세요.")
    errors = []
    for protocol in PROTOCOLS:
        try:
            url, proc, reader = await _start(exe, port, protocol, notify)
            break
        except AddressError as exc:
            errors.append(f"  [{protocol}] {exc}")
            raise TunnelError("인터넷 주소를 만들지 못했습니다.\n" + "\n".join(errors)) from None
        except TunnelError as exc:
            errors.append(f"  [{protocol}] {exc}")
            if protocol != PROTOCOLS[-1]:
                notify("연결되지 않아 다른 방식으로 다시 시도하는 중...")
    else:
        raise TunnelError("인터넷 주소를 만들지 못했습니다.\n" + "\n".join(errors))
    try:
        yield url, proc
    finally:
        await _stop(proc, reader)
