from django.urls import path
from . import views

urlpatterns = [
    path('chat/', views.LibroAIChatView.as_view(), name='ai-chat'),
    path('recommendations/', views.AIRecommendationsView.as_view(), name='ai-recommendations'),
]
