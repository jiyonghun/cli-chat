# cli-chat

터미널에서 바로 접속해 여러 사람과 대화하는 실시간 채팅 프로그램입니다.
한 사람이 서버를 켜면, 같은 PC는 물론 다른 와이파이에 있는 사람도 초대 명령 하나로 들어올 수 있습니다.

```text
 ⭘                 cli-chat — 철수 · 2명 접속 중
 * 입장했습니다. 접속자: 철수
 * 영희 님이 들어왔습니다.
 21:27 영희: 안녕!
 21:27 철수: 반가워

 ┌──────────────────────────────────────────────────┐
 │ 메시지를 입력하고 Enter                          │
 └──────────────────────────────────────────────────┘
 ^q 종료
```

## 주요 기능

- 여러 명이 함께 쓰는 실시간 대화
- 입장·퇴장 알림과 접속자 수 표시
- 중복 닉네임 차단
- `--public` 옵션으로 임시 인터넷 주소 만들기 (공유기 설정 불필요)
- 참가 코드로 초대받은 사람만 입장

## 빠른 시작

### 1. 설치

Python 3.10 이상이 필요합니다. 채팅할 사람 모두 설치합니다.

[최신 릴리즈](https://github.com/jiyonghun/cli-chat/releases/latest)에서 `cli-chat.zip`을 받아 압축을 풀고, 그 폴더에서 아래의 `python3 -m venv .venv`부터 실행합니다.
Git을 쓴다면 처음부터 실행합니다.

```bash
git clone https://github.com/jiyonghun/cli-chat.git
cd cli-chat
python3 -m venv .venv
source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -e .
```

새 터미널을 열 때마다 `cli-chat` 폴더에서 가상환경을 다시 켜야 합니다(`source .venv/bin/activate`).

### 2. 내 PC에서 시험하기

터미널을 세 개 열고 하나씩 실행합니다.

```bash
cli-chat-server     # 터미널 1: 서버
cli-chat 철수       # 터미널 2
cli-chat 영희       # 터미널 3
```

메시지는 Enter로 보내고, 채팅은 Ctrl+Q, 서버는 Ctrl+C로 종료합니다.

## 다른 와이파이에 있는 사람과 채팅하기

1. **서버를 켤 한 사람만** `cloudflared`를 설치합니다. Cloudflare 계정은 필요 없습니다.

   ```bash
   brew install cloudflared                      # macOS
   winget install --id Cloudflare.cloudflared    # Windows
   ```

2. 서버를 켭니다.

   ```bash
   cli-chat-server --public
   ```

3. 주소가 실제로 접속되는지 확인한 뒤 초대 명령이 출력됩니다. Cloudflare 사정에 따라 20분 넘게 걸릴 수도 있으니 끄지 말고 기다립니다.
   이 명령을 상대에게 보냅니다. 서버를 켠 사람도 새 터미널에서 같은 명령으로 들어갑니다.

   ```bash
   cli-chat 닉네임 --server https://임의의-단어.trycloudflare.com --code=참가코드
   ```

> [!IMPORTANT]
> 초대 명령에는 참가 코드가 들어 있습니다. 채팅할 사람에게만 보내세요.

- 서버를 켠 PC가 꺼지거나 잠들면 채팅도 끊깁니다.
- 주소는 서버를 켤 때마다 바뀝니다.
- 테스트용 무료 주소이므로 항상 연결된다는 보장은 없습니다.

## 같은 네트워크의 다른 PC와 채팅하기

```bash
cli-chat-server --host 0.0.0.0 --code 여덟자이상코드                   # 서버를 켜는 PC
cli-chat 영희 --server ws://서버PC의IP:8765 --code 여덟자이상코드      # 다른 PC
```

이 방식은 통신이 암호화되지 않으므로 믿을 수 있는 네트워크에서만 사용하세요.

## 옵션

### `cli-chat 닉네임`

닉네임은 공백 없이 20자까지 쓸 수 있습니다.

| 옵션 | 설명 | 기본값 |
|---|---|---|
| `--server` | 서버 주소 (`ws://`, `wss://`, `https://`) | `ws://127.0.0.1:8765` |
| `--code` | 서버의 참가 코드 | 없음 |

### `cli-chat-server`

| 옵션 | 설명 | 기본값 |
|---|---|---|
| `--public` | 임시 인터넷 주소 만들기 | 꺼짐 |
| `--code` | 참가 코드 (8자 이상) | 없음, `--public`이면 자동 생성 |
| `--host` | 접속을 받을 주소 | `127.0.0.1` (이 PC만) |
| `--port` | 포트 번호 | `8765` |

참가 코드는 환경 변수 `CLI_CHAT_CODE`로도 지정할 수 있습니다.

## 동작 방식

```mermaid
flowchart LR
    A["cli-chat<br/>철수"] <-->|WebSocket| T["Cloudflare 터널<br/>(--public일 때)"]
    B["cli-chat<br/>영희"] <-->|WebSocket| T
    T <--> S["cli-chat-server"]
```

클라이언트가 JSON 메시지를 보내면 서버가 접속자 모두에게 전달합니다.
`--public` 없이 실행하면 터널을 거치지 않고 서버에 바로 연결됩니다.

| 파일 | 역할 |
|---|---|
| [`protocol.py`](src/cli_chat/protocol.py) | 메시지 형식과 입력 검사 |
| [`server.py`](src/cli_chat/server.py) | 접속 관리와 메시지 전달 |
| [`tunnel.py`](src/cli_chat/tunnel.py) | 임시 인터넷 주소 연결 |
| [`client.py`](src/cli_chat/client.py) | 터미널 채팅 화면 |

사용 기술: Python, [websockets](https://websockets.readthedocs.io/), [Textual](https://textual.textualize.io/), cloudflared

## 보안과 개인정보

인터넷 구간은 암호화되지만 **종단 간 암호화는 아닙니다.** 비밀번호나 개인정보는 보내지 마세요.

### 구간별 암호화 (`--public` 기준)

| 구간 | 통신 방식 | 암호화 |
|---|---|---|
| 참가자 ↔ Cloudflare | WebSocket (`wss://`) | TLS |
| Cloudflare ↔ 서버 PC의 `cloudflared` | Cloudflare 터널 | TLS |
| `cloudflared` ↔ `cli-chat-server` | WebSocket (`ws://127.0.0.1`) | 없음 (서버 PC 안에서만 오감) |

`--public` 없이 `--host 0.0.0.0`으로 켜면 모든 통신이 암호화되지 않습니다.

### 입장 과정

1. 클라이언트가 서버 주소의 인증서를 확인하고 TLS로 연결합니다.
2. 암호화된 연결로 닉네임과 참가 코드를 보냅니다.
3. 서버가 참가 코드를 확인하고, 틀리면 연결을 끊습니다.

사용자별 로그인은 없습니다. 참가 코드를 아는 사람은 누구나 비어 있는 닉네임으로 들어올 수 있습니다.

### 대화 내용을 볼 수 있는 사람

| 대상 | 볼 수 있나 |
|---|---|
| 채팅방 참가자 | 들어온 뒤의 대화를 볼 수 있음 |
| 서버를 켠 사람 | 기술적으로 가능 |
| Cloudflare | 기술적으로 가능 (TLS가 이곳에서 풀림) |
| 같은 와이파이 사용자, 통신사 | 볼 수 없음 (접속한 주소는 알 수 있음) |

### 대화 내용이 남는 곳

서버는 대화를 저장하지 않으며, 대화는 각자의 채팅 창에만 표시됩니다.

- 서버를 끄면 연결이 끊기지만, 이미 받은 대화는 각자 창을 닫을 때까지 보입니다.
- 채팅 창을 닫으면 그 화면의 대화가 사라지고, 다시 들어와도 이전 대화는 볼 수 없습니다.
- 서버 터미널에는 입장·퇴장한 닉네임과 시간이 표시됩니다.
- 터미널 명령 기록에는 접속 주소와 참가 코드가 남을 수 있습니다.
- 다른 참가자의 캡처나 복사, Cloudflare의 기록은 이 프로그램이 막을 수 없습니다.

## 문제 해결

| 증상 | 해결 방법 |
|---|---|
| `command not found: cli-chat` | 가상환경을 켰는지 확인합니다. |
| `cloudflared가 필요합니다` | `cloudflared`를 설치하고 터미널을 새로 엽니다. |
| `연결할 수 없습니다` | 서버가 켜져 있는지, 주소가 최신인지 확인합니다. 서버를 다시 켜면 주소가 바뀝니다. |
| `인터넷 주소를 만들지 못했습니다` | 휴대폰 핫스팟 등 다른 네트워크에서 서버를 켜 봅니다. 계속되면 함께 출력된 오류를 확인합니다. |
| `참가 코드가 올바르지 않습니다` | 초대 명령을 끝까지 복사했는지 확인합니다. |
| `이미 사용 중인 닉네임입니다` | 다른 닉네임으로 접속합니다. |
| `서버를 시작할 수 없습니다` | 포트가 사용 중일 수 있습니다. `--port 8766`처럼 바꾸고, 클라이언트의 주소도 맞춥니다. |

## 개발

```bash
pip install -e ".[dev]"
pytest
```

## 로드맵

- [x] 실시간 대화, 입장·퇴장 알림, 터미널 화면
- [x] 다른 네트워크에서 접속, 참가 코드
- [ ] 여러 채팅방
- [ ] 자동 재접속
- [ ] SQLite 대화 기록
- [ ] 고정 주소로 상시 운영
- [ ] 사용자별 로그인
- [ ] 종단 간 암호화

## 라이선스

[MIT](LICENSE)
