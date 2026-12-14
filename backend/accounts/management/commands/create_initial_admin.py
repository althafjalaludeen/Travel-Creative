from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.db import IntegrityError

User = get_user_model()


class Command(BaseCommand):
    help = 'Safely create the initial TravelCreative administrator account.'

    def add_arguments(self, parser):
        parser.add_argument('--email', type=str, help='Administrator email address')
        parser.add_argument('--username', type=str, help='Administrator username')
        parser.add_argument('--first-name', type=str, default='', help='First name')
        parser.add_argument('--last-name', type=str, default='', help='Last name')
        parser.add_argument('--phone', type=str, default='', help='Phone number')
        parser.add_argument('--password', type=str, help='Administrator password')

    def handle(self, *args, **options):
        email = (options.get('email') or input('Administrator Email: ')).strip().lower()
        if not email:
            raise CommandError('Email is required.')

        if User.objects.filter(email=email).exists():
            raise CommandError(f'A user with email "{email}" already exists.')

        username = (options.get('username') or input('Username: ')).strip()
        if not username:
            username = email.split('@')[0]

        first_name = (options.get('first_name') or input('First name: ')).strip()
        last_name = (options.get('last_name') or input('Last name: ')).strip()
        phone = (options.get('phone') or '').strip()

        password = options.get('password')
        if not password:
            from getpass import getpass
            password = getpass('Password: ')
            confirm = getpass('Confirm password: ')
            if password != confirm:
                raise CommandError('Passwords do not match.')

        if not password:
            raise CommandError('Password cannot be empty.')

        try:
            user = User.objects.create_user(
                email=email,
                username=username,
                password=password,
                first_name=first_name,
                last_name=last_name,
                phone_number=phone,
                role=User.Role.ADMIN,
                is_staff=True,
            )
        except IntegrityError as exc:
            raise CommandError(f'Could not create administrator: {exc}') from exc

        self.stdout.write(
            self.style.SUCCESS(
                f'Initial administrator "{user.email}" created successfully. '
                'Log in via POST /api/auth/login/ and complete organization setup via POST /api/organization/setup/.'
            )
        )
