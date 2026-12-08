from django.urls import path
from . import views

urlpatterns = [
    path('loans/', views.LoanCreateOrListView.as_view(), name='loan-list-create'),
    path('loans/my/', views.MyLoansView.as_view(), name='loan-my'),
    path('loans/<int:pk>/renew/', views.RenewLoanView.as_view(), name='loan-renew'),
    path('loans/<int:pk>/return/', views.ReturnLoanView.as_view(), name='loan-return'),
    path('reservations/', views.ReservationListCreateView.as_view(), name='reservation-list-create'),
    path('reservations/my/', views.MyReservationsView.as_view(), name='reservation-my'),
    path('qr/<uuid:token>/', views.QRVerifyView.as_view(), name='qr-verify'),
]
