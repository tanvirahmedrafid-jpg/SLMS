from django.urls import path
from . import views

urlpatterns = [
    path('books/', views.BookListCreateView.as_view(), name='book-list-create'),
    path('books/<int:pk>/', views.BookDetailView.as_view(), name='book-detail'),
    path('books/<int:pk>/restock/', views.RestockBookView.as_view(), name='book-restock'),
    path('categories/', views.CategoryListView.as_view(), name='category-list'),
    path('courses/', views.CourseListView.as_view(), name='course-list'),
]
