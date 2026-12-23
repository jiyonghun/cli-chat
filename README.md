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

### 같은 네트워크의 다른 PC와 채팅하기

```bash
cli-chat-server --host 0.0.0.0                  # 서버를 켜는 PC
cli-chat 영희 --server ws://서버PC의IP:8765      # 다른 PC
```

아직 로그인과 암호화가 없으므로 믿을 수 있는 네트워크에서만 사용하세요.

## 테스트

```bash
pytest
```

## 구조

| 파일 | 역할 |
|---|---|
| `src/cli_chat/protocol.py` | 메시지 형식과 입력 검사 |
| `src/cli_chat/server.py` | 접속 관리와 메시지 전달 |
| `src/cli_chat/client.py` | 터미널 화면 |

## 로드맵

- [x] 닉네임, 실시간 메시지, 입장·퇴장 알림, 터미널 화면
- [ ] 여러 채팅방
- [ ] 자동 재접속
- [ ] SQLite 대화 기록
- [ ] 로그인과 TLS(`wss://`)
