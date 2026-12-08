from django.urls import path
from . import views

urlpatterns = [
    path('', views.NotificationListView.as_view(), name='notification-list'),
    path('<int:pk>/read/', views.NotificationMarkReadView.as_view(), name='notification-read'),
    path('announcements/', views.AnnouncementListCreateView.as_view(), name='announcement-list-create'),
]
