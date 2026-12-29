from django.contrib import admin
from django.utils import timezone
from django.utils.html import format_html

from .models import Post, Reminder, SocialAccount
from .tasks import split_message


@admin.register(SocialAccount)
class SocialAccountAdmin(admin.ModelAdmin):
    list_display = ("name", "platform", "chat_id", "is_active", "created_at")
    list_filter = ("platform", "is_active")
    search_fields = ("name", "chat_id")


@admin.register(Post)
class PostAdmin(admin.ModelAdmin):
    list_display = ("title", "status", "scheduled_at", "published_at", "created_at")
    list_filter = ("status", "accounts")
    search_fields = ("title", "text")
    date_hierarchy = "created_at"
    filter_horizontal = ("accounts",)
    readonly_fields = (
        "telegram_preview",
        "published_at",
        "created_at",
        "updated_at",
    )
    actions = ("publish_now", "mark_draft", "duplicate")

    @admin.display(description="Предпросмотр в Telegram")
    def telegram_preview(self, obj):
        if not obj.pk:
            return "Сохраните пост, чтобы увидеть предпросмотр."

        text = f"{obj.title}\n\n{obj.text}".strip()

        if not text:
            return "Пост пустой."

        parts = split_message(text)
        blocks = []
        for index, part in enumerate(parts, start=1):
            label = f"Часть {index} из {len(parts)}" if len(parts) > 1 else "Сообщение"
            blocks.append(
                format_html(
                    '<div style="margin-bottom:12px;">'
                    '<div style="font-size:12px;color:#666;margin-bottom:4px;">{}</div>'
                    '<div style="max-width:420px;padding:10px 14px;border-radius:12px;'
                    'background:#e7f3ff;white-space:pre-wrap;font-family:Arial,sans-serif;'
                    'font-size:14px;line-height:1.4;">{}</div>'
                    '</div>',
                    label,
                    part,
                )
            )

        total = len(text)
        summary = f"Символов: {total}, частей: {len(parts)}"
        return format_html(
            '<div>{}</div>'
            '<div style="margin-top:8px;color:#666;font-size:12px;">{}</div>',
            format_html("".join(str(block) for block in blocks)),
            summary,
        )

    @admin.action(description="Опубликовать сейчас")
    def publish_now(self, request, queryset):
        count = 0
        for post in queryset:
            post.status = Post.Status.SCHEDULED
            post.scheduled_at = timezone.now()
            post.save(update_fields=["status", "scheduled_at", "updated_at"])
            count += 1
        self.message_user(
            request,
            f"Поставлено в очередь на публикацию: {count}. "
            f"Отправка в течение минуты.",
        )

    @admin.action(description="Вернуть в черновики")
    def mark_draft(self, request, queryset):
        count = queryset.update(
            status=Post.Status.DRAFT,
            updated_at=timezone.now(),
        )
        self.message_user(request, f"Возвращено в черновики: {count}.")

    @admin.action(description="Дублировать пост")
    def duplicate(self, request, queryset):
        count = 0
        for post in queryset:
            copy = Post.objects.create(
                title=f"{post.title} (копия)",
                text=post.text,
                status=Post.Status.DRAFT,
            )
            copy.accounts.set(post.accounts.all())
            count += 1
        self.message_user(request, f"Создано копий: {count}.")


@admin.register(Reminder)
class ReminderAdmin(admin.ModelAdmin):
    list_display = ("message", "remind_at", "status", "post", "sent_at")
    list_filter = ("status",)
    search_fields = ("message",)
    date_hierarchy = "remind_at"
    readonly_fields = ("sent_at", "created_at", "updated_at")
    actions = ("send_now",)

    @admin.action(description="Отправить сейчас")
    def send_now(self, request, queryset):
        count = 0
        for reminder in queryset:
            reminder.status = Reminder.Status.PENDING
            reminder.remind_at = timezone.now()
            reminder.save(update_fields=["status", "remind_at", "updated_at"])
            count += 1
        self.message_user(
            request,
            f"Поставлено в очередь на отправку: {count}. "
            f"Придёт в течение минуты.",
        )