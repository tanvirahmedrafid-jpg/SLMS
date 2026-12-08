from django.db.models import F, Sum
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.models import CustomUser
from apps.accounts.permissions import IsAdminRole
from apps.catalog.models import Book, BookCopy
from apps.circulation.models import Loan, Reservation, Fine
from apps.core.models import LibrarySettings, AuditLog
from .models import BorrowingInterest
from .services import recalculate_all_demand_scores


class AnalyticsDashboardView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        recalculate_all_demand_scores()
        settings_obj = LibrarySettings.get_settings()
        total_books = Book.objects.filter(is_archived=False).count()
        total_copies = BookCopy.objects.exclude(status=BookCopy.Status.LOST).count()
        active_loans = Loan.objects.filter(status__in=[Loan.Status.ACTIVE, Loan.Status.OVERDUE]).count()
        overdue_loans = Loan.objects.filter(status=Loan.Status.OVERDUE).count()
        waiting_reservations = Reservation.objects.filter(status=Reservation.Status.WAITING).count()
        unpaid_fines = Fine.objects.filter(status=Fine.Status.UNPAID).aggregate(total=Sum('amount_bdt'))['total'] or 0

        top_demand = list(
            Book.objects.filter(is_archived=False)
            .order_by('-demand_score')[:6]
            .values('id', 'title', 'demand_score', 'borrow_count', 'reserve_count', 'survey_votes', 'search_hits')
        )

        data = {
            'total_books': total_books,
            'total_copies': total_copies,
            'active_loans': active_loans,
            'overdue_loans': overdue_loans,
            'waiting_reservations': waiting_reservations,
            'unpaid_fines_bdt': float(unpaid_fines),
            'weights': {
                'borrow': settings_obj.weight_borrow,
                'reserve': settings_obj.weight_reserve,
                'survey': settings_obj.weight_survey,
                'search': settings_obj.weight_search,
                'fine_per_day_bdt': float(settings_obj.fine_per_day_bdt),
            },
            'top_demand_books': top_demand,
        }
        if request.user.role == 'ADMIN' or request.user.is_superuser:
            data['total_users'] = CustomUser.objects.count()
            data['audit_logs'] = list(
                AuditLog.objects.values('action', 'target_model', 'created_at')[:15]
            )
        return Response(data)


class SurveyVoteView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, book_id):
        try:
            book = Book.objects.get(pk=book_id, is_archived=False)
        except Book.DoesNotExist:
            return Response({'error': 'Book not found.'}, status=status.HTTP_404_NOT_FOUND)

        _, created = BorrowingInterest.objects.get_or_create(student=request.user, book=book)
        if not created:
            return Response({'message': 'You have already voted for this book.'})

        Book.objects.filter(pk=book.pk).update(survey_votes=F('survey_votes') + 1)
        recalculate_all_demand_scores()
        book.refresh_from_db()
        return Response({'message': 'Survey vote recorded.', 'demand_score': book.demand_score})


class UpdateWeightsView(APIView):
    permission_classes = [IsAdminRole]

    def post(self, request):
        settings_obj = LibrarySettings.get_settings()
        wb = float(request.data.get('weight_borrow', settings_obj.weight_borrow))
        wr = float(request.data.get('weight_reserve', settings_obj.weight_reserve))
        ws = float(request.data.get('weight_survey', settings_obj.weight_survey))
        wq = float(request.data.get('weight_search', settings_obj.weight_search))

        if abs((wb + wr + ws + wq) - 1.0) > 0.01:
            return Response({'error': 'Weights must sum to 1.00.'}, status=status.HTTP_400_BAD_REQUEST)

        settings_obj.weight_borrow = wb
        settings_obj.weight_reserve = wr
        settings_obj.weight_survey = ws
        settings_obj.weight_search = wq
        if 'fine_per_day_bdt' in request.data:
            settings_obj.fine_per_day_bdt = float(request.data['fine_per_day_bdt'])
        settings_obj.save()
        recalculate_all_demand_scores()
        return Response({'message': 'Library weights updated and demand scores recalculated.'})
