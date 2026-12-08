from django.core.management.base import BaseCommand, CommandError
from apps.accounts.models import CustomUser, LibrarianProfile


class Command(BaseCommand):
    help = 'Create a Librarian account securely via CLI.'

    def add_arguments(self, parser):
        parser.add_argument('--email', required=True)
        parser.add_argument('--password', required=True)
        parser.add_argument('--first-name', default='Library')
        parser.add_argument('--last-name', default='Staff')
        parser.add_argument('--employee-id', required=True)
        parser.add_argument('--desk', default='Main Circulation Desk')

    def handle(self, *args, **options):
        email = options['email'].lower().strip()
        if CustomUser.objects.filter(email=email).exists():
            raise CommandError(f'User with email {email} already exists.')
        if LibrarianProfile.objects.filter(employee_id=options['employee_id']).exists():
            raise CommandError(f'Employee ID {options["employee_id"]} already exists.')

        user = CustomUser.objects.create_user(
            email=email,
            password=options['password'],
            first_name=options['first_name'],
            last_name=options['last_name'],
            role=CustomUser.Role.LIBRARIAN,
            is_email_verified=True,
        )
        LibrarianProfile.objects.create(
            user=user,
            employee_id=options['employee_id'],
            desk_location=options['desk'],
        )
        self.stdout.write(self.style.SUCCESS(f'Librarian created: {email} ({options["employee_id"]})'))
