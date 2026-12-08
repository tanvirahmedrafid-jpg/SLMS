from django.db import models
from django.conf import settings
from apps.catalog.models import Book


class SearchLog(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True)
    query = models.CharField(max_length=255, db_index=True)
    results_count = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"Search: {self.query} ({self.results_count})"


class BorrowingInterest(models.Model):
    student = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='borrowing_interests')
    book = models.ForeignKey(Book, on_delete=models.CASCADE, related_name='survey_interests')
    voted_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ('student', 'book')

    def __str__(self):
        return f"{self.student.email} -> {self.book.title}"


class Recommendation(models.Model):
    student = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='recommendations')
    book = models.ForeignKey(Book, on_delete=models.CASCADE, related_name='recommendations')
    score = models.FloatField(default=0.0)
    reason = models.TextField()
    generated_at = models.DateTimeField(auto_now=True)

    class Meta:
        unique_together = ('student', 'book')
        ordering = ['-score']

    def __str__(self):
        return f"Rec({self.student.email}, {self.book.title}: {self.score:.2f})"
