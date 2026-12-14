from django.contrib.auth import get_user_model
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase
from organizations.models import Organization

User = get_user_model()


class AuthenticationAndEmployeeTests(APITestCase):
    def setUp(self):
        self.admin_a = User.objects.create_user(
            email='admin.a@agency.test',
            username='admin_a',
            first_name='Alice',
            last_name='Admin',
            password='StrongPassword123!',
            role=User.Role.ADMIN,
        )
        self.org_a = Organization.objects.create(
            name='Agency Alpha',
            email='contact@alpha.test',
            owner=self.admin_a,
        )
        self.admin_a.organization = self.org_a
        self.admin_a.save(update_fields=['organization'])

        self.admin_b = User.objects.create_user(
            email='admin.b@agency.test',
            username='admin_b',
            first_name='Bob',
            last_name='Admin',
            password='StrongPassword123!',
            role=User.Role.ADMIN,
        )
        self.org_b = Organization.objects.create(
            name='Agency Beta',
            email='contact@beta.test',
            owner=self.admin_b,
        )
        self.admin_b.organization = self.org_b
        self.admin_b.save(update_fields=['organization'])

        self.employee_a = User.objects.create_user(
            email='emp.a@agency.test',
            username='emp_a',
            first_name='Eve',
            last_name='Employee',
            password='EmployeePass123!',
            role=User.Role.EMPLOYEE,
            organization=self.org_a,
        )
        self.employee_b = User.objects.create_user(
            email='emp.b@agency.test',
            username='emp_b',
            first_name='Frank',
            last_name='Employee',
            password='EmployeePass123!',
            role=User.Role.EMPLOYEE,
            organization=self.org_b,
        )

    def _login(self, email, password):
        return self.client.post(
            reverse('auth-login'),
            {'email': email, 'password': password},
            format='json',
        )

    def test_login_success_returns_tokens_and_profile(self):
        res = self._login('admin.a@agency.test', 'StrongPassword123!')
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertIn('access', res.data)
        self.assertIn('refresh', res.data)
        self.assertEqual(res.data['user']['email'], 'admin.a@agency.test')
        self.assertEqual(res.data['user']['role'], 'ADMIN')
        self.assertEqual(res.data['user']['organization']['name'], 'Agency Alpha')
        self.assertNotIn('password', res.data['user'])

    def test_login_invalid_credentials_rejected(self):
        res = self._login('admin.a@agency.test', 'WrongPassword!')
        self.assertEqual(res.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_inactive_employee_login_rejected(self):
        self.employee_a.is_active = False
        self.employee_a.save(update_fields=['is_active'])

        res = self._login('emp.a@agency.test', 'EmployeePass123!')
        self.assertEqual(res.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_jwt_authentication_and_me_endpoint(self):
        unauth = self.client.get(reverse('auth-me'))
        self.assertEqual(unauth.status_code, status.HTTP_401_UNAUTHORIZED)

        login_res = self._login('emp.a@agency.test', 'EmployeePass123!')
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {login_res.data['access']}")
        me_res = self.client.get(reverse('auth-me'))
        self.assertEqual(me_res.status_code, status.HTTP_200_OK)
        self.assertEqual(me_res.data['role'], 'EMPLOYEE')
        self.assertEqual(me_res.data['organization']['id'], self.org_a.id)

    def test_token_refresh(self):
        login_res = self._login('admin.a@agency.test', 'StrongPassword123!')
        refresh_res = self.client.post(
            reverse('auth-token-refresh'),
            {'refresh': login_res.data['refresh']},
            format='json',
        )
        self.assertEqual(refresh_res.status_code, status.HTTP_200_OK)
        self.assertIn('access', refresh_res.data)

    def test_admin_can_create_employee_and_password_not_exposed(self):
        login_res = self._login('admin.a@agency.test', 'StrongPassword123!')
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {login_res.data['access']}")

        res = self.client.post(
            reverse('employee-list-create'),
            {
                'username': 'new_emp',
                'first_name': 'Nina',
                'last_name': 'Patel',
                'email': 'nina@agency.test',
                'phone_number': '+1-555-0101',
                'password': 'SecureEmpPassword123!',
            },
            format='json',
        )
        self.assertEqual(res.status_code, status.HTTP_201_CREATED)
        self.assertEqual(res.data['role'], 'EMPLOYEE')
        self.assertEqual(res.data['organization_id'], self.org_a.id)
        self.assertNotIn('password', res.data)

    def test_employee_cannot_manage_employees(self):
        login_res = self._login('emp.a@agency.test', 'EmployeePass123!')
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {login_res.data['access']}")

        list_res = self.client.get(reverse('employee-list-create'))
        self.assertEqual(list_res.status_code, status.HTTP_403_FORBIDDEN)

        create_res = self.client.post(
            reverse('employee-list-create'),
            {
                'username': 'blocked',
                'first_name': 'No',
                'last_name': 'Access',
                'email': 'blocked@agency.test',
                'password': 'SecureEmpPassword123!',
            },
            format='json',
        )
        self.assertEqual(create_res.status_code, status.HTTP_403_FORBIDDEN)

    def test_employee_isolation_between_organizations(self):
        login_res = self._login('admin.a@agency.test', 'StrongPassword123!')
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {login_res.data['access']}")

        list_res = self.client.get(reverse('employee-list-create'))
        self.assertEqual(list_res.status_code, status.HTTP_200_OK)
        returned_ids = [item['id'] for item in list_res.data]
        self.assertIn(self.employee_a.id, returned_ids)
        self.assertNotIn(self.employee_b.id, returned_ids)

        detail_other = self.client.get(
            reverse('employee-detail', kwargs={'pk': self.employee_b.id})
        )
        self.assertEqual(detail_other.status_code, status.HTTP_404_NOT_FOUND)

    def test_admin_can_deactivate_employee(self):
        login_res = self._login('admin.a@agency.test', 'StrongPassword123!')
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {login_res.data['access']}")

        patch_res = self.client.patch(
            reverse('employee-detail', kwargs={'pk': self.employee_a.id}),
            {'is_active': False},
            format='json',
        )
        self.assertEqual(patch_res.status_code, status.HTTP_200_OK)
        self.assertFalse(patch_res.data['is_active'])
