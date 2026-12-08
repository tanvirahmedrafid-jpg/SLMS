from datetime import timedelta
from django.core.management.base import BaseCommand
from django.core.mail import send_mail
from django.conf import settings
from django.utils import timezone

from apps.circulation.models import Loan
from apps.notifications.models import Notification


class Command(BaseCommand):
    help = 'Run idempotent due-date reminders and overdue notifications.'

    def handle(self, *args, **options):
        now = timezone.now()
        today = now.date()
        reminders_sent = 0
        overdue_sent = 0

        # 1. Due within 2 days
        soon_loans = Loan.objects.select_related('student', 'book_copy__book').filter(
            status=Loan.Status.ACTIVE,
            due_date__date__lte=today + timedelta(days=2),
            due_date__date__gte=today,
        )
        for loan in soon_loans:
            dedup = f"due_reminder_{loan.pk}_{today.isoformat()}"
            _, created = Notification.objects.get_or_create(
                dedup_key=dedup,
                defaults={
                    'user': loan.student,
                    'notif_type': Notification.Type.DUE_REMINDER,
                    'title': 'Book Due Soon',
                    'message': f'"{loan.book_copy.book.title}" is due on {loan.due_date:%Y-%m-%d}.',
                },
            )
            if created:
                reminders_sent += 1
                send_mail(
                    subject='S-liBro Due Date Reminder',
                    message=f'Reminder: "{loan.book_copy.book.title}" is due on {loan.due_date:%Y-%m-%d}.',
                    from_email=settings.DEFAULT_FROM_EMAIL,
                    recipient_list=[loan.student.email],
                    fail_silently=True,
                )

        # 2. Overdue loans
        overdue_loans = Loan.objects.select_related('student', 'book_copy__book').filter(
            status__in=[Loan.Status.ACTIVE, Loan.Status.OVERDUE],
            due_date__lt=now,
        )
        for loan in overdue_loans:
            if loan.status != Loan.Status.OVERDUE:
                loan.status = Loan.Status.OVERDUE
                loan.save(update_fields=['status'])

            dedup = f"overdue_{loan.pk}_{today.isoformat()}"
            _, created = Notification.objects.get_or_create(
                dedup_key=dedup,
                defaults={
                    'user': loan.student,
                    'notif_type': Notification.Type.OVERDUE,
                    'title': 'Overdue Book Alert',
                    'message': f'"{loan.book_copy.book.title}" was due on {loan.due_date:%Y-%m-%d}. Please return it to avoid additional fines.',
                },
            )
            if created:
                overdue_sent += 1

        self.stdout.write(self.style.SUCCESS(f'Scheduler complete: {reminders_sent} reminders, {overdue_sent} overdue alerts.'))
