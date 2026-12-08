from rest_framework import serializers
from .models import Loan, Reservation, Fine, QRIssueSlip


class LoanSerializer(serializers.ModelSerializer):
    book_id = serializers.IntegerField(source='book_copy.book.id', read_only=True)
    book_title = serializers.CharField(source='book_copy.book.title', read_only=True)
    book_isbn = serializers.CharField(source='book_copy.book.isbn', read_only=True)
    accession_number = serializers.CharField(source='book_copy.accession_number', read_only=True)
    student_email = serializers.EmailField(source='student.email', read_only=True)
    student_name = serializers.SerializerMethodField()
    qr_token = serializers.SerializerMethodField()
    qr_image_url = serializers.SerializerMethodField()
    is_overdue = serializers.BooleanField(read_only=True)

    class Meta:
        model = Loan
        fields = [
            'id', 'book_id', 'book_title', 'book_isbn', 'accession_number',
            'student_email', 'student_name', 'issue_date', 'due_date', 'returned_at',
            'duration_days', 'renewal_count', 'status', 'is_overdue',
            'qr_token', 'qr_image_url',
        ]

    def get_student_name(self, obj):
        return obj.student.get_full_name() or obj.student.email

    def get_qr_token(self, obj):
        return str(obj.qr_slip.token) if hasattr(obj, 'qr_slip') else None

    def get_qr_image_url(self, obj):
        if hasattr(obj, 'qr_slip') and obj.qr_slip.qr_image:
            return obj.qr_slip.qr_image.url
        return None


class ReservationSerializer(serializers.ModelSerializer):
    book_id = serializers.IntegerField(source='book.id', read_only=True)
    book_title = serializers.CharField(source='book.title', read_only=True)
    student_email = serializers.EmailField(source='student.email', read_only=True)
    student_name = serializers.SerializerMethodField()

    class Meta:
        model = Reservation
        fields = [
            'id', 'book_id', 'book_title', 'student_email', 'student_name',
            'requested_days', 'queue_position', 'status', 'created_at',
        ]

    def get_student_name(self, obj):
        return obj.student.get_full_name() or obj.student.email


class FineSerializer(serializers.ModelSerializer):
    book_title = serializers.CharField(source='loan.book_copy.book.title', read_only=True)

    class Meta:
        model = Fine
        fields = ['id', 'loan', 'book_title', 'amount_bdt', 'days_overdue', 'status', 'created_at']
