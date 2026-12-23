"""서버와 클라이언트가 주고받는 JSON 메시지 형식.

클라이언트 -> 서버
    {"type": "join", "nick": "...", "code": "..."}   접속 후 첫 메시지
    {"type": "message", "text": "..."}

서버 -> 클라이언트
    {"type": "welcome", "nick": "...", "users": [...]}
    {"type": "message", "nick": "...", "text": "...", "time": 유닉스초}
    {"type": "joined" | "left", "nick": "...", "users": [...]}
    {"type": "error", "text": "..."}
"""

import json

DEFAULT_PORT = 8765
MAX_NICK = 20
MAX_TEXT = 2000
MIN_CODE = 8
MAX_FRAME = 16 * 1024


class ProtocolError(ValueError):
    """상대가 형식에 맞지 않는 메시지를 보냈을 때."""


def encode(type_: str, **fields) -> str:
    return json.dumps({"type": type_, **fields}, ensure_ascii=False)


def decode(raw: str | bytes) -> dict:
    try:
        data = json.loads(raw)
    except ValueError as exc:
        raise ProtocolError("JSON 형식이 아닙니다.") from exc
    if not isinstance(data, dict) or not isinstance(data.get("type"), str):
        raise ProtocolError("type이 없는 메시지입니다.")
    return data


def _printable(value: str) -> str:
    # 터미널 제어 문자(ESC 등)로 상대 화면을 조작하지 못하게 제거한다.
    # 한글 조합과 이모지에 쓰이는 ZWJ(U+200D)는 남긴다.
    return "".join(c for c in value if c.isprintable() or c == "\u200d")


def clean_nick(value: object) -> str:
    nick = _printable(value).strip() if isinstance(value, str) else ""
    if not nick or len(nick) > MAX_NICK or any(c.isspace() for c in nick):
        raise ProtocolError(f"닉네임은 공백 없이 1~{MAX_NICK}자여야 합니다.")
    return nick


def clean_text(value: object) -> str:
    text = _printable(value).strip() if isinstance(value, str) else ""
    if not text:
        raise ProtocolError("빈 메시지는 보낼 수 없습니다.")
    if len(text) > MAX_TEXT:
        raise ProtocolError(f"메시지는 {MAX_TEXT}자까지 보낼 수 있습니다.")
    return text
