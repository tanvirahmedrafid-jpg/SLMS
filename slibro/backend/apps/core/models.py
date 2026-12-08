from django.db import models
from django.conf import settings


class LibrarySettings(models.Model):
    """Singleton-style configuration for library rules, fines, and demand weights."""
    max_active_loans = models.PositiveIntegerField(default=5)
    default_loan_days = models.PositiveIntegerField(default=14)
    min_loan_days = models.PositiveIntegerField(default=3)
    max_loan_days = models.PositiveIntegerField(default=30)
    renewal_extension_days = models.PositiveIntegerField(default=7)
    fine_per_day_bdt = models.DecimalField(max_digits=8, decimal_places=2, default=10.00)

    # Demand Score Weights: D = wB*B + wR*R + wS*S + wQ*Q
    weight_borrow = models.FloatField(default=0.40)
    weight_reserve = models.FloatField(default=0.25)
    weight_survey = models.FloatField(default=0.20)
    weight_search = models.FloatField(default=0.15)

    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = 'Library Settings'
        verbose_name_plural = 'Library Settings'

    @classmethod
    def get_settings(cls):
        obj, _ = cls.objects.get_or_create(pk=1)
        return obj

    def __str__(self):
        return f"LibrarySettings (Max {self.max_active_loans} books, {self.fine_per_day_bdt} BDT/day)"


class AuditLog(models.Model):
    """Audit trail for critical system, auth, and circulation actions."""
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='audit_logs',
    )
    action = models.CharField(max_length=120, db_index=True)
    target_model = models.CharField(max_length=80, blank=True)
    target_id = models.CharField(max_length=80, blank=True)
    details = models.JSONField(default=dict, blank=True)
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f"[{self.created_at:%Y-%m-%d %H:%M}] {self.action}"
