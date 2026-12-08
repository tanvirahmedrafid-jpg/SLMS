import io
from datetime import timedelta
from decimal import Decimal
import qrcode
from django.core.files.base import ContentFile
from django.db import transaction
from django.db.models import F
from django.utils import timezone

from apps.catalog.models import Book, BookCopy
from apps.core.models import LibrarySettings, AuditLog
from apps.notifications.models import Notification
from .models import Loan, Reservation, Fine, QRIssueSlip


class CirculationError(Exception):
    pass


def generate_qr_slip(loan: Loan, base_url: str = '') -> QRIssueSlip:
    slip, created = QRIssueSlip.objects.get_or_create(loan=loan)
    if created or not slip.qr_image:
        verify_url = f"{base_url}/api/circulation/qr/{slip.token}/" if base_url else f"/api/circulation/qr/{slip.token}/"
        qr = qrcode.QRCode(version=1, box_size=8, border=2)
        qr.add_data(verify_url)
        qr.make(fit=True)
        img = qr.make_image(fill_color="#0B2259", back_color="white")
        buffer = io.BytesIO()
        img.save(buffer, format='PNG')
        slip.qr_image.save(f"qr_loan_{loan.pk}.png", ContentFile(buffer.getvalue()), save=True)
    return slip


@transaction.atomic
def borrow_book(student, book_id: int, duration_days: int = 14, issued_by=None, base_url: str = '') -> Loan:
    settings_obj = LibrarySettings.get_settings()
    if duration_days < settings_obj.min_loan_days or duration_days > settings_obj.max_loan_days:
        raise CirculationError(
            f"Loan duration must be between {settings_obj.min_loan_days} and {settings_obj.max_loan_days} days."
        )

    active_count = Loan.objects.filter(
        student=student,
        status__in=[Loan.Status.ACTIVE, Loan.Status.OVERDUE],
    ).count()
    if active_count >= settings_obj.max_active_loans:
        raise CirculationError(f"Borrowing limit reached (maximum {settings_obj.max_active_loans} active books).")

    book = Book.objects.select_for_update().get(pk=book_id, is_archived=False)
    copy = BookCopy.objects.select_for_update().filter(book=book, status=BookCopy.Status.AVAILABLE).first()
    if not copy:
        raise CirculationError("No available copies of this book. You may place a reservation.")

    # Prevent duplicate active loan of the same book by the same student
    if Loan.objects.filter(
        student=student,
        book_copy__book=book,
        status__in=[Loan.Status.ACTIVE, Loan.Status.OVERDUE],
    ).exists():
        raise CirculationError("You already have an active loan for this book.")

    copy.status = BookCopy.Status.BORROWED
    copy.save(update_fields=['status'])

    now = timezone.now()
    loan = Loan.objects.create(
        student=student,
        book_copy=copy,
        issued_by=issued_by or student,
        issue_date=now,
        due_date=now + timedelta(days=duration_days),
        duration_days=duration_days,
        status=Loan.Status.ACTIVE,
    )

    Book.objects.filter(pk=book.pk).update(borrow_count=F('borrow_count') + 1)
    generate_qr_slip(loan, base_url=base_url)

    Notification.objects.create(
        user=student,
        notif_type=Notification.Type.BORROW_CONFIRM,
        title='Book Borrowed',
        message=f'You borrowed "{book.title}". Due on {loan.due_date:%Y-%m-%d}.',
    )
    AuditLog.objects.create(
        actor=issued_by or student,
        action='LOAN_ISSUED',
        target_model='Loan',
        target_id=str(loan.pk),
        details={'book_id': book.pk, 'student_id': student.pk, 'duration_days': duration_days},
    )
    return loan


@transaction.atomic
def renew_loan(loan_id: int, student) -> Loan:
    settings_obj = LibrarySettings.get_settings()
    loan = Loan.objects.select_for_update().select_related('book_copy__book').get(pk=loan_id, student=student)

    if loan.status == Loan.Status.RETURNED:
        raise CirculationError("Returned loans cannot be renewed.")
    if loan.is_overdue or loan.status == Loan.Status.OVERDUE:
        raise CirculationError("Overdue loans cannot be renewed. Please return the book.")
    if loan.renewal_count >= 2:
        raise CirculationError("Maximum renewal limit (2) reached for this loan.")

    book = loan.book_copy.book
    has_waiting = Reservation.objects.filter(
        book=book,
        status__in=[Reservation.Status.WAITING, Reservation.Status.READY],
    ).exists()
    if has_waiting:
        raise CirculationError("Cannot renew: another student has reserved this book.")

    loan.due_date = loan.due_date + timedelta(days=settings_obj.renewal_extension_days)
    loan.duration_days += settings_obj.renewal_extension_days
    loan.renewal_count += 1
    loan.save(update_fields=['due_date', 'duration_days', 'renewal_count'])

    AuditLog.objects.create(
        actor=student,
        action='LOAN_RENEWED',
        target_model='Loan',
        target_id=str(loan.pk),
        details={'new_due_date': loan.due_date.isoformat()},
    )
    return loan


@transaction.atomic
def return_loan(loan_id: int, actor) -> dict:
    settings_obj = LibrarySettings.get_settings()
    loan = Loan.objects.select_for_update().select_related('book_copy__book', 'student').get(pk=loan_id)

    if loan.status == Loan.Status.RETURNED:
        raise CirculationError("This loan has already been returned.")

    now = timezone.now()
    loan.returned_at = now
    loan.status = Loan.Status.RETURNED
    loan.save(update_fields=['returned_at', 'status'])

    fine_obj = None
    if now > loan.due_date:
        days_overdue = max(1, (now.date() - loan.due_date.date()).days)
        amount = Decimal(days_overdue) * settings_obj.fine_per_day_bdt
        fine_obj, created = Fine.objects.get_or_create(
            loan=loan,
            defaults={
                'student': loan.student,
                'amount_bdt': amount,
                'days_overdue': days_overdue,
                'status': Fine.Status.UNPAID,
            },
        )
        if created:
            Notification.objects.create(
                user=loan.student,
                notif_type=Notification.Type.FINE,
                title='Overdue Fine Assessed',
                message=f'"{loan.book_copy.book.title}" was returned {days_overdue} day(s) late. Fine: {amount} BDT.',
            )

    Notification.objects.create(
        user=loan.student,
        notif_type=Notification.Type.RETURN_CONFIRM,
        title='Book Returned',
        message=f'"{loan.book_copy.book.title}" has been returned.',
    )

    # Check waiting reservation queue
    book = loan.book_copy.book
    next_res = Reservation.objects.select_for_update().filter(
        book=book,
        status=Reservation.Status.WAITING,
    ).order_by('created_at').first()

    if next_res:
        loan.book_copy.status = BookCopy.Status.RESERVED
        loan.book_copy.save(update_fields=['status'])
        next_res.status = Reservation.Status.READY
        next_res.save(update_fields=['status'])
        Notification.objects.create(
            user=next_res.student,
            notif_type=Notification.Type.RESERVATION_READY,
            title='Reserved Book Available',
            message=f'"{book.title}" is now ready for pickup at the circulation desk.',
        )
    else:
        loan.book_copy.status = BookCopy.Status.AVAILABLE
        loan.book_copy.save(update_fields=['status'])

    AuditLog.objects.create(
        actor=actor,
        action='LOAN_RETURNED',
        target_model='Loan',
        target_id=str(loan.pk),
        details={'fine_bdt': str(fine_obj.amount_bdt) if fine_obj else '0.00'},
    )
    return {'loan': loan, 'fine': fine_obj}


@transaction.atomic
def reserve_book(student, book_id: int, requested_days: int = 14) -> Reservation:
    book = Book.objects.select_for_update().get(pk=book_id, is_archived=False)
    if book.available_copies > 0:
        raise CirculationError("Copies are currently available; you can borrow this book directly.")

    if Reservation.objects.filter(
        student=student,
        book=book,
        status__in=[Reservation.Status.WAITING, Reservation.Status.READY],
    ).exists():
        raise CirculationError("You already have an active reservation for this book.")

    queue_pos = Reservation.objects.filter(
        book=book,
        status__in=[Reservation.Status.WAITING, Reservation.Status.READY],
    ).count() + 1

    res = Reservation.objects.create(
        student=student,
        book=book,
        requested_days=requested_days,
        queue_position=queue_pos,
        status=Reservation.Status.WAITING,
    )
    Book.objects.filter(pk=book.pk).update(reserve_count=F('reserve_count') + 1)
    return res
