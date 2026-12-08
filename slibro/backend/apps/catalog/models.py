from django.db import models
from django.core.validators import MinValueValidator


class Category(models.Model):
    name = models.CharField(max_length=100, unique=True)
    slug = models.SlugField(max_length=110, unique=True)
    description = models.TextField(blank=True)

    class Meta:
        verbose_name_plural = 'Categories'
        ordering = ['name']

    def __str__(self):
        return self.name


class Author(models.Model):
    name = models.CharField(max_length=150, db_index=True)
    bio = models.TextField(blank=True)

    class Meta:
        ordering = ['name']

    def __str__(self):
        return self.name


class Publisher(models.Model):
    name = models.CharField(max_length=150, unique=True)
    website = models.URLField(blank=True)

    class Meta:
        ordering = ['name']

    def __str__(self):
        return self.name


class Course(models.Model):
    code = models.CharField(max_length=30, unique=True, db_index=True)
    title = models.CharField(max_length=200)
    department = models.CharField(max_length=100, default='CSE')

    class Meta:
        ordering = ['code']

    def __str__(self):
        return f"{self.code} - {self.title}"


class Book(models.Model):
    isbn = models.CharField(max_length=20, unique=True, db_index=True)
    title = models.CharField(max_length=255, db_index=True)
    authors = models.ManyToManyField(Author, related_name='books')
    publisher = models.ForeignKey(Publisher, on_delete=models.SET_NULL, null=True, blank=True, related_name='books')
    category = models.ForeignKey(Category, on_delete=models.PROTECT, related_name='books')
    courses = models.ManyToManyField(Course, blank=True, related_name='books')
    description = models.TextField(blank=True)
    cover_image = models.ImageField(upload_to='book_covers/', null=True, blank=True)
    cover_color = models.CharField(max_length=30, default='#0B2259')
    published_year = models.PositiveIntegerField(null=True, blank=True)
    edition = models.CharField(max_length=60, blank=True)
    language = models.CharField(max_length=50, default='English')
    department = models.CharField(max_length=100, blank=True)
    tags = models.CharField(max_length=255, blank=True)
    shelf_location = models.CharField(max_length=60, blank=True)
    is_archived = models.BooleanField(default=False, db_index=True)

    # Demand signals
    borrow_count = models.PositiveIntegerField(default=0)
    reserve_count = models.PositiveIntegerField(default=0)
    survey_votes = models.PositiveIntegerField(default=0)
    search_hits = models.PositiveIntegerField(default=0)
    demand_score = models.FloatField(default=0.0, db_index=True)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-demand_score', 'title']

    @property
    def total_copies(self):
        return self.copies.exclude(status=BookCopy.Status.LOST).count()

    @property
    def available_copies(self):
        return self.copies.filter(status=BookCopy.Status.AVAILABLE).count()

    @property
    def borrowed_copies(self):
        return self.copies.filter(status=BookCopy.Status.BORROWED).count()

    @property
    def reserved_copies(self):
        return self.copies.filter(status=BookCopy.Status.RESERVED).count()

    @property
    def damaged_copies(self):
        return self.copies.filter(status=BookCopy.Status.DAMAGED).count()

    def __str__(self):
        return f"{self.title} ({self.isbn})"


class BookCopy(models.Model):
    class Status(models.TextChoices):
        AVAILABLE = 'AVAILABLE', 'Available'
        BORROWED = 'BORROWED', 'Borrowed'
        RESERVED = 'RESERVED', 'Reserved'
        DAMAGED = 'DAMAGED', 'Damaged'
        LOST = 'LOST', 'Lost'

    book = models.ForeignKey(Book, on_delete=models.CASCADE, related_name='copies')
    accession_number = models.CharField(max_length=50, unique=True, db_index=True)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.AVAILABLE, db_index=True)
    condition_notes = models.CharField(max_length=255, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name_plural = 'Book Copies'

    def __str__(self):
        return f"{self.book.title} [{self.accession_number}] ({self.status})"
