from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.models import CustomUser
from apps.accounts.permissions import IsStudent, IsLibrarianOrAdmin
from apps.catalog.models import Book
from .models import Loan, Reservation, Fine, QRIssueSlip
from .serializers import LoanSerializer, ReservationSerializer, FineSerializer
from .services import (
    CirculationError,
    borrow_book,
    renew_loan,
    return_loan,
    reserve_book,
)


class LoanCreateOrListView(APIView):
    def get_permissions(self):
        return [IsAuthenticated()]

    def get(self, request):
        if request.user.role in ('LIBRARIAN', 'ADMIN') or request.user.is_superuser:
            qs = Loan.objects.select_related('book_copy__book', 'student', 'qr_slip').all()
        else:
            qs = Loan.objects.select_related('book_copy__book', 'student', 'qr_slip').filter(student=request.user)
        return Response({'loans': LoanSerializer(qs, many=True).data})

    def post(self, request):
        book_id = request.data.get('book_id')
        duration_days = int(request.data.get('duration_days', 14))
        student_id = request.data.get('student_id')

        if request.user.role in ('LIBRARIAN', 'ADMIN') and student_id:
            try:
                target_student = CustomUser.objects.get(pk=student_id, role=CustomUser.Role.STUDENT)
            except CustomUser.DoesNotExist:
                return Response({'error': 'Student not found.'}, status=status.HTTP_404_NOT_FOUND)
        else:
            target_student = request.user

        try:
            base_url = f"{request.scheme}://{request.get_host()}"
            loan = borrow_book(
                student=target_student,
                book_id=int(book_id),
                duration_days=duration_days,
                issued_by=request.user,
                base_url=base_url,
            )
        except Book.DoesNotExist:
            return Response({'error': 'Book not found.'}, status=status.HTTP_404_NOT_FOUND)
        except (CirculationError, ValueError, TypeError) as exc:
            return Response({'error': str(exc)}, status=status.HTTP_400_BAD_REQUEST)

        return Response({'loan': LoanSerializer(loan).data}, status=status.HTTP_201_CREATED)


class MyLoansView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        loans = Loan.objects.select_related('book_copy__book', 'qr_slip').filter(student=request.user)
        fines = Fine.objects.select_related('loan__book_copy__book').filter(student=request.user)
        return Response({
            'loans': LoanSerializer(loans, many=True).data,
            'fines': FineSerializer(fines, many=True).data,
        })


class RenewLoanView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, pk):
        try:
            loan = renew_loan(pk, request.user)
        except Loan.DoesNotExist:
            return Response({'error': 'Loan not found.'}, status=status.HTTP_404_NOT_FOUND)
        except CirculationError as exc:
            return Response({'error': str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        return Response({'loan': LoanSerializer(loan).data})


class ReturnLoanView(APIView):
    permission_classes = [IsLibrarianOrAdmin]

    def post(self, request, pk):
        try:
            result = return_loan(pk, actor=request.user)
        except Loan.DoesNotExist:
            return Response({'error': 'Loan not found.'}, status=status.HTTP_404_NOT_FOUND)
        except CirculationError as exc:
            return Response({'error': str(exc)}, status=status.HTTP_400_BAD_REQUEST)

        return Response({
            'loan': LoanSerializer(result['loan']).data,
            'fine': FineSerializer(result['fine']).data if result['fine'] else None,
        })


class ReservationListCreateView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        if request.user.role in ('LIBRARIAN', 'ADMIN') or request.user.is_superuser:
            qs = Reservation.objects.select_related('book', 'student').all()
        else:
            qs = Reservation.objects.select_related('book', 'student').filter(student=request.user)
        return Response({'reservations': ReservationSerializer(qs, many=True).data})

    def post(self, request):
        book_id = request.data.get('book_id')
        requested_days = int(request.data.get('requested_days', 14))
        try:
            res = reserve_book(request.user, int(book_id), requested_days=requested_days)
        except Book.DoesNotExist:
            return Response({'error': 'Book not found.'}, status=status.HTTP_404_NOT_FOUND)
        except (CirculationError, ValueError, TypeError) as exc:
            return Response({'error': str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        return Response({'reservation': ReservationSerializer(res).data}, status=status.HTTP_201_CREATED)


class MyReservationsView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        qs = Reservation.objects.select_related('book', 'student').filter(student=request.user)
        return Response({'reservations': ReservationSerializer(qs, many=True).data})


class QRVerifyView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, token):
        try:
            slip = QRIssueSlip.objects.select_related('loan__book_copy__book', 'loan__student').get(token=token)
        except QRIssueSlip.DoesNotExist:
            return Response({'error': 'Invalid QR slip.'}, status=status.HTTP_404_NOT_FOUND)

        loan = slip.loan
        # Only the owning student or librarian/admin can view
        if loan.student_id != request.user.id and request.user.role not in ('LIBRARIAN', 'ADMIN') and not request.user.is_superuser:
            return Response({'error': 'Permission denied.'}, status=status.HTTP_403_FORBIDDEN)

        student_label = f"Student #{loan.student_id}"
        if hasattr(loan.student, 'student_profile'):
            student_label = loan.student.student_profile.student_id

        return Response({
            'loan_id': loan.pk,
            'book_title': loan.book_copy.book.title,
            'student_identifier': student_label,
            'issue_date': loan.issue_date,
            'due_date': loan.due_date,
            'status': loan.status,
            'qr_image_url': slip.qr_image.url if slip.qr_image else None,
        })
