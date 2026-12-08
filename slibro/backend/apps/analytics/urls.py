from django.urls import path
from . import views

urlpatterns = [
    path('dashboard/', views.AnalyticsDashboardView.as_view(), name='analytics-dashboard'),
    path('survey/<int:book_id>/', views.SurveyVoteView.as_view(), name='analytics-survey-vote'),
    path('weights/', views.UpdateWeightsView.as_view(), name='analytics-weights'),
]
