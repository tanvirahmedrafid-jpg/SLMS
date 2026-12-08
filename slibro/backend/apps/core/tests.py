from datetime import timedelta
from decimal import Decimal
from unittest.mock import patch, MagicMock

from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APIClient

from apps.accounts.models import CustomUser, StudentProfile, LibrarianProfile
from apps.analytics.services import recalculate_all_demand_scores
from apps.ai_assistant.services import ask_libro_ai
from apps.catalog.models import Category, Author, Book, BookCopy
from apps.circulation.models import Loan, Reservation, Fine, QRIssueSlip
from apps.circulation.services import borrow_book, renew_loan, return_loan, reserve_book, CirculationError


class SliBroFullStackTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.student = CustomUser.objects.create_user(
            email='student1@diu.edu.bd',
            password='StrongPassword123!',
            first_name='Alice',
            last_name='Rahman',
            role=CustomUser.Role.STUDENT,
            is_email_verified=True,
        )
        StudentProfile.objects.create(user=self.student, student_id='221-15-1001', department='CSE')

        self.student2 = CustomUser.objects.create_user(
            email='student2@diu.edu.bd',
            password='StrongPassword123!',
            first_name='Bob',
            last_name='Karim',
            role=CustomUser.Role.STUDENT,
            is_email_verified=True,
        )
        StudentProfile.objects.create(user=self.student2, student_id='221-15-1002', department='SWE')

        self.librarian = CustomUser.objects.create_user(
            email='librarian@diu.edu.bd',
            password='StrongPassword123!',
            first_name='Lib',
            last_name='Staff',
            role=CustomUser.Role.LIBRARIAN,
            is_email_verified=True,
        )
        LibrarianProfile.objects.create(user=self.librarian, employee_id='EMP-101')

        self.cat = Category.objects.create(name='Computer Science', slug='computer-science')
        self.author = Author.objects.create(name='Robert Martin')
        self.book = Book.objects.create(
            isbn='9780132350884',
            title='Clean Code',
            category=self.cat,
            description='A Handbook of Agile Software Craftsmanship',
        )
        self.book.authors.add(self.author)
        self.copy1 = BookCopy.objects.create(book=self.book, accession_number='ACC-CC-01')

    def test_student_registration_and_login_logout(self):
        resp = self.client.post(reverse('auth-register'), {
            'email': 'newstudent@diu.edu.bd',
            'password': 'StrongPassword123!',
            'first_name': 'New',
            'last_name': 'Student',
            'student_id': '221-15-9999',
            'department': 'CSE',
        }, format='json')
        self.assertEqual(resp.status_code, 201)
        created = CustomUser.objects.get(email='newstudent@diu.edu.bd')
        self.assertEqual(created.role, CustomUser.Role.STUDENT)

        # Login
        login_resp = self.client.post(reverse('auth-login'), {
            'email': 'student1@diu.edu.bd',
            'password': 'StrongPassword123!',
            'role': 'STUDENT',
        }, format='json')
        self.assertEqual(login_resp.status_code, 200)

        me_resp = self.client.get(reverse('auth-me'))
        self.assertEqual(me_resp.status_code, 200)
        self.assertEqual(me_resp.data['user']['email'], 'student1@diu.edu.bd')

        logout_resp = self.client.post(reverse('auth-logout'))
        self.assertEqual(logout_resp.status_code, 200)

    def test_login_lockout_after_failed_attempts(self):
        for _ in range(5):
            self.client.post(reverse('auth-login'), {
                'email': 'student1@diu.edu.bd',
                'password': 'WrongPassword!',
            }, format='json')
        locked_resp = self.client.post(reverse('auth-login'), {
            'email': 'student1@diu.edu.bd',
            'password': 'StrongPassword123!',
        }, format='json')
        self.assertEqual(locked_resp.status_code, 429)

    def test_role_permissions_for_book_creation(self):
        self.client.force_authenticate(user=self.student)
        resp = self.client.post(reverse('book-list-create'), {
            'isbn': '9780201633610',
            'title': 'Design Patterns',
            'category': 'Software Engineering',
        }, format='json')
        self.assertEqual(resp.status_code, 403)

        self.client.force_authenticate(user=self.librarian)
        resp_lib = self.client.post(reverse('book-list-create'), {
            'isbn': '9780201633610',
            'title': 'Design Patterns',
            'category': 'Software Engineering',
            'copies': 2,
        }, format='json')
        self.assertEqual(resp_lib.status_code, 201)

    def test_borrowing_limit_and_duration_validation(self):
        with self.assertRaises(CirculationError):
            borrow_book(self.student, self.book.pk, duration_days=2)

        for i in range(5):
            b = Book.objects.create(isbn=f'978000000000{i}', title=f'Book {i}', category=self.cat)
            BookCopy.objects.create(book=b, accession_number=f'ACC-LIM-{i}')
            borrow_book(self.student, b.pk, duration_days=14)

        with self.assertRaises(CirculationError):
            borrow_book(self.student, self.book.pk, duration_days=14)

    def test_renewal_and_reservation_queue_and_fine_calculation(self):
        loan = borrow_book(self.student, self.book.pk, duration_days=14)
        self.assertTrue(QRIssueSlip.objects.filter(loan=loan).exists())

        # Renew succeeds when no reservation
        renewed = renew_loan(loan.pk, self.student)
        self.assertEqual(renewed.renewal_count, 1)

        # Student 2 reserves unavailable book
        res = reserve_book(self.student2, self.book.pk)
        self.assertEqual(res.status, Reservation.Status.WAITING)

        # Renewal blocked when reserved
        with self.assertRaises(CirculationError):
            renew_loan(loan.pk, self.student)

        # Make loan 3 days overdue and return
        loan.due_date = timezone.now() - timedelta(days=3)
        loan.save(update_fields=['due_date'])
        result = return_loan(loan.pk, actor=self.librarian)

        self.assertIsNotNone(result['fine'])
        self.assertEqual(result['fine'].amount_bdt, Decimal('30.00'))
        res.refresh_from_db()
        self.assertEqual(res.status, Reservation.Status.READY)

    def test_demand_score_calculation(self):
        self.book.borrow_count = 10
        self.book.reserve_count = 5
        self.book.survey_votes = 4
        self.book.search_hits = 20
        self.book.save()
        recalculate_all_demand_scores()
        self.book.refresh_from_db()
        self.assertEqual(self.book.demand_score, 100.0)

    @override_settings(GEMINI_ENABLED=True, GEMINI_API_KEY='test-key', GEMINI_MODEL='gemini-2.5-flash')
    @patch('google.genai.Client')
    def test_gemini_ai_service_mocked(self, mock_client_cls):
        mock_instance = MagicMock()
        mock_instance.models.generate_content.return_value = MagicMock(text='Clean Code is available (1/1 copies).')
        mock_client_cls.return_value = mock_instance

        res = ask_libro_ai(self.student, 'Is Clean Code available?')
        self.assertIn('Clean Code', res['reply'])
        self.assertEqual(res['model'], 'gemini-2.5-flash')


class SliBroEnhancementTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.librarian = CustomUser.objects.create_user(
            email='lib2@diu.edu.bd',
            password='StrongPassword123!',
            first_name='Lib',
            last_name='Two',
            role=CustomUser.Role.LIBRARIAN,
            is_email_verified=True,
        )
        self.student = CustomUser.objects.create_user(
            email='stu_enh@diu.edu.bd',
            password='StrongPassword123!',
            first_name='Stu',
            last_name='Enh',
            role=CustomUser.Role.STUDENT,
            is_email_verified=True,
        )

    def test_universal_book_without_course_code_and_cover_validation(self):
        from django.core.files.uploadedfile import SimpleUploadedFile
        self.client.force_authenticate(user=self.librarian)

        # Invalid file type rejected
        bad_file = SimpleUploadedFile('evil.txt', b'not an image', content_type='text/plain')
        bad_resp = self.client.post(reverse('book-list-create'), {
            'isbn': '9780140449136',
            'title': 'The Odyssey',
            'category': 'Fiction & Novels',
            'cover_image': bad_file,
        }, format='multipart')
        self.assertEqual(bad_resp.status_code, 400)

        # Valid PNG cover & no DIU course code
        png_bytes = (
            b'\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01'
            b'\x08\x02\x00\x00\x00\x90wS\xde\x00\x00\x00\x0cIDATx\x9cc`\x00\x00'
            b'\x00\x02\x00\x01H\xaf\xa4q\x00\x00\x00\x00IEND\xaeB`\x82'
        )
        good_file = SimpleUploadedFile('cover.png', png_bytes, content_type='image/png')
        ok_resp = self.client.post(reverse('book-list-create'), {
            'isbn': '9780140449136',
            'title': 'The Odyssey',
            'category': 'Fiction & Novels',
            'authors': 'Homer',
            'edition': 'Penguin Classics',
            'language': 'English',
            'copies': 3,
            'cover_image': good_file,
        }, format='multipart')
        self.assertEqual(ok_resp.status_code, 201)
        self.assertTrue(ok_resp.data['book']['cover_image'])

    def test_recommend_vote_uniqueness_and_demand_update(self):
        cat = Category.objects.create(name='Science & Technology', slug='science-tech')
        book = Book.objects.create(isbn='9780553380163', title='A Brief History of Time', category=cat)
        self.client.force_authenticate(user=self.student)

        r1 = self.client.post(reverse('analytics-survey-vote', args=[book.pk]))
        self.assertEqual(r1.status_code, 200)
        self.assertGreater(r1.data['demand_score'], 0)

        # Duplicate vote prevented
        r2 = self.client.post(reverse('analytics-survey-vote', args=[book.pk]))
        self.assertEqual(r2.status_code, 200)
        self.assertIn('already voted', r2.data['message'])
