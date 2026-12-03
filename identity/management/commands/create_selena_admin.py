"""Explicit interactive administrator provisioning; never seed production passwords."""
from getpass import getpass
from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError
from django.core.validators import validate_email
from django.db import IntegrityError, transaction
from identity.models import Role


class Command(BaseCommand):
    help = 'Create a new Selena administrator interactively; does not promote existing users.'

    def add_arguments(self, parser):
        parser.add_argument('email')

    def handle(self, *args, **options):
        email=options['email'].strip().lower()
        User=get_user_model()
        try:
            validate_email(email)
        except ValidationError:
            raise CommandError('Invalid email.') from None
        if len(email)>100 or User.objects.filter(login__iexact=email).exists():
            raise CommandError('Email too long or account already exists.')
        password=getpass('New administrator password: ')
        if password!=getpass('Repeat password: '):
            raise CommandError('Passwords do not match.')
        try:
            validate_password(password,User(login=email))
        except ValidationError as exc:
            raise CommandError('; '.join(exc.messages)) from None
        try:
            with transaction.atomic():
                User.objects.create_user(login=email,password=password,role=Role.objects.get(role=Role.RoleChoices.ADMIN))
        except IntegrityError:
            raise CommandError('Account already exists or could not be created.') from None
        self.stdout.write(self.style.SUCCESS('Administrator created.'))
