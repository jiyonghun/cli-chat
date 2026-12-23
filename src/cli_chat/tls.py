"""HTTPS/WSS 인증서 확인 설정."""

import ssl

import certifi


def client_context() -> ssl.SSLContext:
    # python.org의 macOS용 Python은 인증서가 없을 수 있어 certifi 인증서를 함께 쓴다.
    context = ssl.create_default_context()
    context.load_verify_locations(certifi.where())
    return context
