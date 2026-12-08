from rest_framework import serializers
from .models import Category, Author, Publisher, Course, Book, BookCopy


class CategorySerializer(serializers.ModelSerializer):
    class Meta:
        model = Category
        fields = ['id', 'name', 'slug', 'description']


class AuthorSerializer(serializers.ModelSerializer):
    class Meta:
        model = Author
        fields = ['id', 'name']


class CourseSerializer(serializers.ModelSerializer):
    class Meta:
        model = Course
        fields = ['id', 'code', 'title', 'department']


class BookSerializer(serializers.ModelSerializer):
    authors = AuthorSerializer(many=True, read_only=True)
    category = CategorySerializer(read_only=True)
    courses = CourseSerializer(many=True, read_only=True)
    publisher_name = serializers.CharField(source='publisher.name', read_only=True, default='')
    total_copies = serializers.IntegerField(read_only=True)
    available_copies = serializers.IntegerField(read_only=True)
    borrowed_copies = serializers.IntegerField(read_only=True)
    reserved_copies = serializers.IntegerField(read_only=True)
    damaged_copies = serializers.IntegerField(read_only=True)

    class Meta:
        model = Book
        fields = [
            'id', 'isbn', 'title', 'authors', 'publisher_name', 'category', 'courses',
            'description', 'cover_image', 'cover_color', 'published_year', 'edition',
            'language', 'department', 'tags', 'shelf_location',
            'is_archived', 'borrow_count', 'reserve_count', 'survey_votes', 'search_hits',
            'demand_score', 'total_copies', 'available_copies', 'borrowed_copies',
            'reserved_copies', 'damaged_copies',
        ]
