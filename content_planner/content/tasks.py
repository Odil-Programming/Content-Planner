import time
from datetime import timedelta

import requests
from celery import shared_task
from django.conf import settings
from django.utils import timezone

from .models import Post, Reminder, SocialAccount

TELEGRAM_API = "https://api.telegram.org/bot{token}/sendMessage"
TELEGRAM_LIMIT = 4000


def split_message(text, limit=TELEGRAM_LIMIT):
    parts = []
    while len(text) > limit:
        cut = text.rfind("\n", 0, limit)
        if cut == -1:
            cut = limit
        parts.append(text[:cut].strip())
        text = text[cut:].strip()
    if text:
        parts.append(text)
    return parts


def send_telegram(chat_id, text):
    url = TELEGRAM_API.format(token=settings.TELEGRAM_BOT_TOKEN)

    for part in split_message(text):
        for attempt in range(3):
            try:
                response = requests.post(
                    url,
                    json={"chat_id": chat_id, "text": part},
                    timeout=15,
                )
                data = response.json()

                if response.status_code == 429:
                    wait = data.get("parameters", {}).get("retry_after", 3)
                    time.sleep(wait)
                    continue

                if not response.ok or not data.get("ok"):
                    return False
                break
            except requests.RequestException:
                if attempt == 2:
                    raise
                time.sleep(2 ** attempt)

    return True


def notify_admin(text):
    chat_id = getattr(settings, "TELEGRAM_ADMIN_CHAT_ID", None)
    if not chat_id:
        return
    try:
        send_telegram(chat_id, text)
    except requests.RequestException:
        pass


@shared_task
def publish_due_posts():
    now = timezone.now()

    stuck_before = now - timedelta(minutes=10)
    Post.objects.filter(
        status=Post.Status.SENDING,
        updated_at__lt=stuck_before,
    ).update(
        status=Post.Status.FAILED,
        updated_at=now,
    )

    post_ids = list(
        Post.objects.filter(
            status=Post.Status.SCHEDULED,
            scheduled_at__lte=now,
        ).values_list("id", flat=True)
    )
    results = []

    for post_id in post_ids:
        claimed = Post.objects.filter(
            pk=post_id,
            status=Post.Status.SCHEDULED,
        ).update(
            status=Post.Status.SENDING,
            updated_at=timezone.now(),
        )

        if not claimed:
            continue

        post = Post.objects.get(pk=post_id)
        accounts = post.accounts.filter(
            is_active=True,
            platform=SocialAccount.Platform.TELEGRAM,
        )

        if not accounts.exists():
            post.status = Post.Status.FAILED
            post.save(update_fields=["status", "updated_at"])
            notify_admin(
                f"Не удалось опубликовать пост #{post.id} «{post.title}»: "
                f"нет активных Telegram-аккаунтов."
            )
            results.append({"id": post.id, "status": "failed", "reason": "no accounts"})
            continue

        message = f"{post.title}\n\n{post.text}".strip()
        all_ok = True

        for account in accounts:
            try:
                if not send_telegram(account.chat_id, message):
                    all_ok = False
            except requests.RequestException:
                all_ok = False

        if all_ok:
            post.status = Post.Status.PUBLISHED
            post.published_at = timezone.now()
        else:
            post.status = Post.Status.FAILED
            notify_admin(
                f"Не удалось опубликовать пост #{post.id} «{post.title}»: "
                f"Telegram вернул ошибку. Проверьте статус аккаунтов и лог worker."
            )

        post.save(update_fields=["status", "published_at", "updated_at"])
        results.append({"id": post.id, "status": post.status})

    return results


@shared_task
def send_due_reminders():
    now = timezone.now()

    stuck_before = now - timedelta(minutes=10)
    Reminder.objects.filter(
        status=Reminder.Status.SENDING,
        updated_at__lt=stuck_before,
    ).update(
        status=Reminder.Status.FAILED,
        updated_at=now,
    )

    reminder_ids = list(
        Reminder.objects.filter(
            status=Reminder.Status.PENDING,
            remind_at__lte=now,
        ).values_list("id", flat=True)
    )
    results = []
    admin_chat = getattr(settings, "TELEGRAM_ADMIN_CHAT_ID", None)

    for reminder_id in reminder_ids:
        claimed = Reminder.objects.filter(
            pk=reminder_id,
            status=Reminder.Status.PENDING,
        ).update(
            status=Reminder.Status.SENDING,
            updated_at=now,
        )

        if not claimed:
            continue

        reminder = Reminder.objects.get(pk=reminder_id)

        if not admin_chat:
            reminder.status = Reminder.Status.FAILED
            reminder.save(update_fields=["status", "updated_at"])
            results.append({"id": reminder.id, "status": "failed", "reason": "no chat"})
            continue

        text = f"Напоминание\n\n{reminder.message}"
        try:
            ok = send_telegram(admin_chat, text)
        except requests.RequestException:
            ok = False

        if ok:
            reminder.status = Reminder.Status.SENT
            reminder.sent_at = timezone.now()
        else:
            reminder.status = Reminder.Status.FAILED

        reminder.save(update_fields=["status", "sent_at", "updated_at"])
        results.append({"id": reminder.id, "status": reminder.status})

    return results

@shared_task
def daily_digest():
    today = timezone.localdate()

    published = Post.objects.filter(
        status=Post.Status.PUBLISHED,
        published_at__date=today,
    ).count()
    failed = Post.objects.filter(
        status=Post.Status.FAILED,
        updated_at__date=today,
    ).count()
    scheduled = Post.objects.filter(
        status=Post.Status.SCHEDULED,
        scheduled_at__date=today,
    ).count()
    reminders = Reminder.objects.filter(
        remind_at__date=today,
        status=Reminder.Status.PENDING,
    ).count()

    text = (
        f"Сводка за {today:%d.%m.%Y}\n\n"
        f"Опубликовано: {published}\n"
        f"С ошибкой: {failed}\n"
        f"Запланировано на сегодня: {scheduled}\n"
        f"Напоминаний ожидает: {reminders}"
    )
    notify_admin(text)
    return text