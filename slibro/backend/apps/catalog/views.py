import uuid
from django.db.models import Q
from django.utils.text import slugify
from rest_framework import status
from rest_framework.parsers import MultiPartParser, FormParser, JSONParser
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

ALLOWED_COVER_TYPES = {'image/jpeg', 'image/jpg', 'image/png', 'image/webp'}
MAX_COVER_SIZE = 3 * 1024 * 1024  # 3 MB

from apps.accounts.permissions import IsLibrarianOrAdmin
from apps.analytics.models import SearchLog
from .models import Category, Author, Publisher, Course, Book, BookCopy
from .serializers import BookSerializer, CategorySerializer, CourseSerializer


class BookListCreateView(APIView):
    parser_classes = [JSONParser, MultiPartParser, FormParser]

    def get_permissions(self):
        if self.request.method == 'GET':
            return [AllowAny()]
        return [IsLibrarianOrAdmin()]

    def get(self, request):
        qs = Book.objects.filter(is_archived=False).select_related('category', 'publisher').prefetch_related('authors', 'courses', 'copies')
        q = (request.query_params.get('q') or '').strip()
        cat = (request.query_params.get('category') or '').strip()
        course = (request.query_params.get('course') or '').strip()

        if q:
            qs = qs.filter(
                Q(title__icontains=q)
                | Q(isbn__icontains=q)
                | Q(authors__name__icontains=q)
                | Q(description__icontains=q)
            ).distinct()
            SearchLog.objects.create(
                user=request.user if request.user.is_authenticated else None,
                query=q[:255],
                results_count=qs.count(),
            )
            for b in qs[:10]:
                Book.objects.filter(pk=b.pk).update(search_hits=b.search_hits + 1)

        if cat and cat.lower() != 'all':
            qs = qs.filter(Q(category__slug__iexact=cat) | Q(category__name__iexact=cat))
        if course and course.lower() != 'all':
            qs = qs.filter(courses__code__iexact=course)

        return Response({'books': BookSerializer(qs, many=True).data})

    def post(self, request):
        data = request.data
        isbn = (data.get('isbn') or '').strip()
        title = (data.get('title') or '').strip()
        if not isbn or not title:
            return Response({'error': 'ISBN and title are required.'}, status=status.HTTP_400_BAD_REQUEST)
        if Book.objects.filter(isbn=isbn).exists():
            return Response({'error': 'A book with this ISBN already exists.'}, status=status.HTTP_400_BAD_REQUEST)

        cat_name = (data.get('category') or 'General').strip()
        category, _ = Category.objects.get_or_create(
            slug=slugify(cat_name) or 'general',
            defaults={'name': cat_name},
        )
        pub_name = (data.get('publisher') or '').strip()
        publisher = Publisher.objects.get_or_create(name=pub_name)[0] if pub_name else None

        cover_image = request.FILES.get('cover_image')
        if cover_image:
            if cover_image.content_type not in ALLOWED_COVER_TYPES:
                return Response({'error': 'Cover image must be JPG, JPEG, PNG, or WebP.'}, status=status.HTTP_400_BAD_REQUEST)
            if cover_image.size > MAX_COVER_SIZE:
                return Response({'error': 'Cover image must be under 3 MB.'}, status=status.HTTP_400_BAD_REQUEST)

        book = Book.objects.create(
            isbn=isbn,
            title=title,
            category=category,
            publisher=publisher,
            description=data.get('description', ''),
            cover_image=cover_image,
            cover_color=data.get('cover_color', '#0B2259'),
            published_year=int(data['published_year']) if data.get('published_year') else None,
            edition=data.get('edition', ''),
            language=data.get('language', 'English') or 'English',
            department=data.get('department', ''),
            tags=data.get('tags', ''),
            shelf_location=data.get('shelf_location', ''),
        )

        course_code = (data.get('course_code') or '').strip().upper()
        if course_code:
            course_obj, _ = Course.objects.get_or_create(
                code=course_code,
                defaults={'title': course_code, 'department': data.get('department', 'CSE') or 'CSE'},
            )
            book.courses.add(course_obj)

        author_names = data.get('authors') or []
        if isinstance(author_names, str):
            author_names = [a.strip() for a in author_names.split(',') if a.strip()]
        for name in author_names:
            author, _ = Author.objects.get_or_create(name=name)
            book.authors.add(author)

        copies_count = max(1, min(50, int(data.get('copies', 1))))
        for idx in range(copies_count):
            BookCopy.objects.create(
                book=book,
                accession_number=f"ACC-{book.pk}-{idx + 1}-{uuid.uuid4().hex[:4].upper()}",
            )

        return Response({'book': BookSerializer(book).data}, status=status.HTTP_201_CREATED)


class BookDetailView(APIView):
    def get_permissions(self):
        if self.request.method == 'GET':
            return [AllowAny()]
        return [IsLibrarianOrAdmin()]

    def get(self, request, pk):
        try:
            book = Book.objects.get(pk=pk, is_archived=False)
        except Book.DoesNotExist:
            return Response({'error': 'Book not found.'}, status=status.HTTP_404_NOT_FOUND)
        return Response({'book': BookSerializer(book).data})

    def patch(self, request, pk):
        try:
            book = Book.objects.get(pk=pk)
        except Book.DoesNotExist:
            return Response({'error': 'Book not found.'}, status=status.HTTP_404_NOT_FOUND)

        for field in ('title', 'description', 'shelf_location', 'cover_color', 'is_archived'):
            if field in request.data:
                setattr(book, field, request.data[field])
        book.save()
        return Response({'book': BookSerializer(book).data})

    def delete(self, request, pk):
        try:
            book = Book.objects.get(pk=pk)
        except Book.DoesNotExist:
            return Response({'error': 'Book not found.'}, status=status.HTTP_404_NOT_FOUND)
        book.is_archived = True
        book.save(update_fields=['is_archived'])
        return Response({'message': 'Book archived.'})


class RestockBookView(APIView):
    permission_classes = [IsLibrarianOrAdmin]

    def post(self, request, pk):
        try:
            book = Book.objects.get(pk=pk)
        except Book.DoesNotExist:
            return Response({'error': 'Book not found.'}, status=status.HTTP_404_NOT_FOUND)
        amount = max(1, min(20, int(request.data.get('amount', 1))))
        for _ in range(amount):
            BookCopy.objects.create(
                book=book,
                accession_number=f"ACC-{book.pk}-{uuid.uuid4().hex[:6].upper()}",
            )
        return Response({'book': BookSerializer(book).data, 'added': amount})


class CategoryListView(APIView):
    permission_classes = [AllowAny]

    def get(self, request):
        return Response({'categories': CategorySerializer(Category.objects.all(), many=True).data})


class CourseListView(APIView):
    permission_classes = [AllowAny]

    def get(self, request):
        return Response({'courses': CourseSerializer(Course.objects.all(), many=True).data})
