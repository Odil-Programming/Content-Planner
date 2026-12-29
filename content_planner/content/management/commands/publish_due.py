from django.core.management.base import BaseCommand
from django.utils import timezone

from content.models import Post
from content.telegram import send_message


class Command(BaseCommand):
    help = "Публикует запланированные посты, время которых наступило"

    def add_arguments(self, parser):
        parser.add_argument(
            "--dry-run",
            action="store_true",
            help="Показать посты без реальной публикации",
        )

    def handle(self, *args, **options):
        now = timezone.now()

        posts = (
            Post.objects
            .filter(
                status=Post.Status.SCHEDULED,
                scheduled_at__lte=now,
                scheduled_at__isnull=False,
            )
            .prefetch_related("accounts")
            .order_by("scheduled_at")
        )

        if not posts.exists():
            self.stdout.write("Нет постов, готовых к публикации.")
            return

        for post in posts:
            accounts = [
                account
                for account in post.accounts.all()
                if account.is_active
            ]

            if not accounts:
                self.stderr.write(
                    self.style.WARNING(
                        f"Пост «{post.title}» пропущен: нет активного аккаунта."
                    )
                )
                continue

            if options["dry_run"]:
                self.stdout.write(
                    f"[dry-run] «{post.title}» → "
                    f"{', '.join(account.name for account in accounts)}"
                )
                continue

            text = f"{post.title}\n\n{post.text}".strip()

            try:
                for account in accounts:
                    send_message(account.chat_id, text)
            except Exception as exc:
                post.status = Post.Status.FAILED
                post.save(update_fields=["status"])

                self.stderr.write(
                    self.style.ERROR(
                        f"Ошибка публикации «{post.title}»: {exc}"
                    )
                )
                continue

            post.status = Post.Status.PUBLISHED
            post.published_at = timezone.now()
            post.save(update_fields=["status", "published_at"])

            self.stdout.write(
                self.style.SUCCESS(
                    f"Пост «{post.title}» опубликован в "
                    f"{len(accounts)} аккаунт(ов)."
                )
            )