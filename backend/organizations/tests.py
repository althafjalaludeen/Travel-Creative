from django.contrib.auth import get_user_model
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase
from .models import Organization

User = get_user_model()


class OrganizationTests(APITestCase):
    def setUp(self):
        self.new_admin = User.objects.create_user(
            email='founder@travel.test',
            username='founder',
            first_name='Founder',
            last_name='Owner',
            password='StrongPassword123!',
            role=User.Role.ADMIN,
        )
        self.other_admin = User.objects.create_user(
            email='other@travel.test',
            username='other_admin',
            first_name='Other',
            last_name='Admin',
            password='StrongPassword123!',
            role=User.Role.ADMIN,
        )
        self.other_org = Organization.objects.create(
            name='Other Agency',
            email='hello@other.test',
            owner=self.other_admin,
        )
        self.other_admin.organization = self.other_org
        self.other_admin.save(update_fields=['organization'])

        self.employee = User.objects.create_user(
            email='staff@other.test',
            username='staff',
            first_name='Staff',
            last_name='Member',
            password='StrongPassword123!',
            role=User.Role.EMPLOYEE,
            organization=self.other_org,
        )

    def _auth_as(self, email, password='StrongPassword123!'):
        res = self.client.post(
            reverse('auth-login'),
            {'email': email, 'password': password},
            format='json',
        )
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {res.data['access']}")

    def test_admin_can_setup_organization_once(self):
        self._auth_as('founder@travel.test')

        setup_res = self.client.post(
            reverse('organization-setup'),
            {
                'name': 'TravelCreative HQ',
                'email': 'hq@travel.test',
                'city': 'San Francisco',
                'country': 'United States',
            },
            format='json',
        )
        self.assertEqual(setup_res.status_code, status.HTTP_201_CREATED)
        self.assertEqual(setup_res.data['name'], 'TravelCreative HQ')

        # Second setup attempt must be rejected
        second_res = self.client.post(
            reverse('organization-setup'),
            {'name': 'Duplicate Org', 'email': 'dup@travel.test'},
            format='json',
        )
        self.assertEqual(second_res.status_code, status.HTTP_400_BAD_REQUEST)

    def test_employee_cannot_setup_or_update_organization(self):
        self._auth_as('staff@other.test')

        setup_res = self.client.post(
            reverse('organization-setup'),
            {'name': 'Unauthorized Org', 'email': 'no@other.test'},
            format='json',
        )
        self.assertEqual(setup_res.status_code, status.HTTP_403_FORBIDDEN)

        get_res = self.client.get(reverse('organization-detail'))
        self.assertEqual(get_res.status_code, status.HTTP_200_OK)
        self.assertEqual(get_res.data['name'], 'Other Agency')

        patch_res = self.client.patch(
            reverse('organization-detail'),
            {'name': 'Hacked Name'},
            format='json',
        )
        self.assertEqual(patch_res.status_code, status.HTTP_403_FORBIDDEN)

    def test_admin_can_update_own_organization(self):
        self._auth_as('other@travel.test')

        patch_res = self.client.patch(
            reverse('organization-detail'),
            {'city': 'New York'},
            format='json',
        )
        self.assertEqual(patch_res.status_code, status.HTTP_200_OK)
        self.assertEqual(patch_res.data['city'], 'New York')
