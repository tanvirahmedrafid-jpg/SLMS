import uuid
from django.db import models
from django.conf import settings
from django.utils import timezone
from apps.catalog.models import Book, BookCopy


class Loan(models.Model):
    class Status(models.TextChoices):
        ACTIVE = 'ACTIVE', 'Active'
        RETURNED = 'RETURNED', 'Returned'
        OVERDUE = 'OVERDUE', 'Overdue'

    student = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name='loans',
    )
    book_copy = models.ForeignKey(
        BookCopy,
        on_delete=models.PROTECT,
        related_name='loans',
    )
    issued_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='issued_loans',
    )
    issue_date = models.DateTimeField(default=timezone.now)
    due_date = models.DateTimeField(db_index=True)
    returned_at = models.DateTimeField(null=True, blank=True)
    duration_days = models.PositiveIntegerField(default=14)
    renewal_count = models.PositiveIntegerField(default=0)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.ACTIVE, db_index=True)

    class Meta:
        ordering = ['-issue_date']
        indexes = [
            models.Index(fields=['student', 'status']),
        ]

    @property
    def is_overdue(self):
        if self.status == self.Status.RETURNED:
            return False
        return timezone.now() > self.due_date

    def __str__(self):
        return f"Loan #{self.pk}: {self.book_copy.book.title} -> {self.student.email}"


class Reservation(models.Model):
    class Status(models.TextChoices):
        WAITING = 'WAITING', 'Waiting'
        READY = 'READY', 'Ready for Pickup'
        FULFILLED = 'FULFILLED', 'Fulfilled'
        CANCELLED = 'CANCELLED', 'Cancelled'
        EXPIRED = 'EXPIRED', 'Expired'

    student = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='reservations',
    )
    book = models.ForeignKey(
        Book,
        on_delete=models.CASCADE,
        related_name='reservations',
    )
    requested_days = models.PositiveIntegerField(default=14)
    queue_position = models.PositiveIntegerField(default=1)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.WAITING, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['created_at']

    def __str__(self):
        return f"Reservation #{self.pk}: {self.book.title} ({self.status})"


class Fine(models.Model):
    class Status(models.TextChoices):
        UNPAID = 'UNPAID', 'Unpaid'
        PAID = 'PAID', 'Paid'
        WAIVED = 'WAIVED', 'Waived'

    loan = models.OneToOneField(Loan, on_delete=models.CASCADE, related_name='fine')
    student = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='fines')
    amount_bdt = models.DecimalField(max_digits=10, decimal_places=2, default=0.00)
    days_overdue = models.PositiveIntegerField(default=0)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.UNPAID, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"Fine #{self.pk}: {self.amount_bdt} BDT ({self.status})"


class PaymentRecord(models.Model):
    fine = models.ForeignKey(Fine, on_delete=models.CASCADE, related_name='payments')
    amount_bdt = models.DecimalField(max_digits=10, decimal_places=2)
    reference = models.CharField(max_length=100, unique=True)
    recorded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        related_name='recorded_payments',
    )
    paid_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"Payment {self.reference}: {self.amount_bdt} BDT"


class QRIssueSlip(models.Model):
    loan = models.OneToOneField(Loan, on_delete=models.CASCADE, related_name='qr_slip')
    token = models.UUIDField(default=uuid.uuid4, unique=True, editable=False, db_index=True)
    qr_image = models.ImageField(upload_to='qr_slips/', null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"QR Slip {self.token} for Loan #{self.loan_id}"
