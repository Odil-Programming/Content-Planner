from django.db import models


class SocialAccount(models.Model):
    class Platform(models.TextChoices):
        TELEGRAM = "telegram", "Telegram"

    platform = models.CharField(
        max_length=20,
        choices=Platform.choices,
        default=Platform.TELEGRAM,
    )
    name = models.CharField(max_length=200)
    chat_id = models.CharField(
        max_length=100,
        help_text="@Content_Form_bot",
    )
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.get_platform_display()}: {self.name}"


class Post(models.Model):
    class Status(models.TextChoices):
        DRAFT = "draft", "Черновик"
        SCHEDULED = "scheduled", "Запланирован"
        SENDING = "sending", "Отправляется"
        PUBLISHED = "published", "Опубликован"
        FAILED = "failed", "Ошибка"

    title = models.CharField(max_length=200)
    text = models.TextField(blank=True)
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.DRAFT,
    )
    scheduled_at = models.DateTimeField(null=True, blank=True)
    published_at = models.DateTimeField(null=True, blank=True)
    accounts = models.ManyToManyField(
        SocialAccount,
        blank=True,
        related_name="posts",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return self.title


class Reminder(models.Model):
    class Status(models.TextChoices):
        PENDING = "pending", "Ожидает"
        SENDING = "sending", "Отправляется"
        SENT = "sent", "Отправлено"
        FAILED = "failed", "Ошибка"

    post = models.ForeignKey(
        Post,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="reminders",
    )
    message = models.CharField(max_length=300)
    remind_at = models.DateTimeField()
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.PENDING,
    )
    sent_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["remind_at"]

    def __str__(self):
        return self.message