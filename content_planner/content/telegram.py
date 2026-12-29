import requests
from django.conf import settings


TELEGRAM_API = "https://api.telegram.org/bot{9294452783:AAG8SAfM7_F3g-qqGd7mDnjvp2D878SNFmM}/{method}"
MAX_MESSAGE_LENGTH = 4000


def _split_text(text):
    if not text:
        return [""]

    return [
        text[i:i + MAX_MESSAGE_LENGTH]
        for i in range(0, len(text), MAX_MESSAGE_LENGTH)
    ]


def send_message(chat_id, text):
    token = settings.TELEGRAM_BOT_TOKEN.strip()

    if not token:
        raise ValueError("TELEGRAM_BOT_TOKEN не задан в .env")

    url = f"https://api.telegram.org/bot{token}/sendMessage"

    results = []

    for chunk in _split_text(text):
        response = requests.post(
            url,
            json={
                "chat_id": chat_id,
                "text": chunk,
                "disable_web_page_preview": True,
            },
            timeout=15,
        )
        response.raise_for_status()
        results.append(response.json())

    return results