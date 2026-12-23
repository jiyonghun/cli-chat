# cli-chat

각자의 터미널에서 접속해 함께 대화하는 실시간 채팅입니다.
중앙 서버가 WebSocket으로 메시지를 전달하고, 클라이언트는 Textual로 만든 터미널 화면을 씁니다.

## 설치

Python 3.10 이상이 필요합니다.

```bash
git clone https://github.com/jiyonghun/cli-chat.git
cd cli-chat
python3 -m venv .venv
source .venv/bin/activate    # Windows: .venv\Scripts\activate
pip install -e ".[dev]"
```

## 실행

터미널을 세 개 열고, 각각 가상환경을 켠 뒤 실행합니다.

```bash
cli-chat-server     # 터미널 1
cli-chat 철수       # 터미널 2
cli-chat 영희       # 터미널 3
```

Enter로 보내고 Ctrl+Q로 종료합니다.

### 다른 와이파이에 있는 사람과 채팅하기

서버를 켜는 한 사람만 cloudflared를 설치합니다.
Cloudflare 계정이나 공유기 설정은 필요 없습니다.

```bash
brew install cloudflared                        # macOS
winget install --id Cloudflare.cloudflared      # Windows

cli-chat-server --public
```

잠시 뒤 초대 명령이 출력됩니다. 이 명령을 상대에게 보내면 됩니다.
상대는 cli-chat만 설치되어 있으면 다른 네트워크에서도 접속할 수 있습니다.

```bash
cli-chat 닉네임 --server https://임의의-단어.trycloudflare.com --code=참가코드
```

- 서버를 켠 사람도 새 터미널에서 같은 명령으로 들어갑니다.
- 서버를 켠 PC가 꺼지거나 잠들면 채팅도 끊깁니다.
- 주소는 서버를 켤 때마다 바뀝니다. 테스트용 무료 주소라 항상 연결된다는 보장은 없습니다.
- 통신 구간은 TLS로 암호화되지만 종단 간 암호화는 아닙니다. 서버와 Cloudflare를 거칩니다.

### 같은 네트워크의 다른 PC와 채팅하기

```bash
cli-chat-server --host 0.0.0.0                  # 서버를 켜는 PC
cli-chat 영희 --server ws://서버PC의IP:8765      # 다른 PC
```

이 방식은 암호화되지 않으므로 믿을 수 있는 네트워크에서만 사용하세요.
`--code`로 참가 코드를 정할 수 있습니다(8자 이상).

## 테스트

```bash
pytest
```

## 구조

| 파일 | 역할 |
|---|---|
| `src/cli_chat/protocol.py` | 메시지 형식과 입력 검사 |
| `src/cli_chat/server.py` | 접속 관리와 메시지 전달 |
| `src/cli_chat/tunnel.py` | 임시 인터넷 주소 연결 |
| `src/cli_chat/client.py` | 터미널 화면 |

## 로드맵

- [x] 닉네임, 실시간 메시지, 입장·퇴장 알림, 터미널 화면
- [x] 다른 네트워크에서 접속, 참가 코드
- [ ] 여러 채팅방
- [ ] 자동 재접속
- [ ] SQLite 대화 기록
- [ ] 고정 주소로 상시 운영
- [ ] 사용자별 로그인
