from django.urls import reverse
from rest_framework.test import APITestCase
from django.contrib.auth import get_user_model
from .models import Ad, BidRequest, Review, Ticket

User = get_user_model()

class WorkflowTests(APITestCase):
    def setUp(self):
        # Create users using the constants defined in models.py (ROLE_CUSTOMER, etc.)
        self.owner = User.objects.create_user(
            username='owner',
            email='owner@test.com',
            phone='09120000000',
            password='password123',
            role=User.ROLE_CUSTOMER  # Fixed: User.Role -> User.ROLE_CUSTOMER
        )
        
        self.contractor = User.objects.create_user(
            username='contractor',
            email='contractor@test.com',
            phone='09120000001',
            password='password123',
            role=User.ROLE_CONTRACTOR # Fixed
        )
        
        self.support = User.objects.create_user(
            username='support',
            email='support@test.com',
            phone='09120000002',
            password='password123',
            role=User.ROLE_SUPPORT    # Fixed
        )
        
    # core/tests.py

    def login(self, login_identifier, password='password123'):
        url = reverse('token_obtain_pair')
        # Ensure we send 'login' to match our serializer
        resp = self.client.post(url, {'login': login_identifier, 'password': password}, format='json')
        
        self.assertEqual(resp.status_code, 200, f"Login failed for {login_identifier}. Resp: {resp.data}")
        
        token = resp.data['access']
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {token}')

    def test_ad_create_bid_assign_complete_and_review(self):
        # 1. Owner creates ad
        self.login('owner')
        resp = self.client.post(reverse('ads-list-create'), {'title':'Fix','description':'Leaks'}, format='json')
        self.assertEqual(resp.status_code, 201)
        ad_id = resp.data['id']

        # 2. Contractor bids
        # Fixed: Use full username 'contractor', not 'cont'
        self.login('contractor') 
        resp = self.client.post(reverse('ad-bids', kwargs={'ad_pk': ad_id}), {'message':'I can do','price':'50'}, format='json')
        self.assertEqual(resp.status_code, 201, f"Error details: {resp.data}")
        bid_id = resp.data['id']

        # 3. Owner accepts bid
        self.login('owner')
        resp = self.client.post(reverse('ad-accept', kwargs={'ad_pk': ad_id}), {'bid_id': bid_id}, format='json')
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.data['status'], Ad.STATUS_ASSIGNED)

        # 4. Contractor marks done (pending)
        self.login('contractor')
        resp = self.client.post(reverse('ad-mark-done', kwargs={'ad_pk': ad_id}), format='json')
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.data['status'], Ad.STATUS_DONE_PENDING)

        # 5. Owner confirms final done
        self.login('owner')
        resp = self.client.post(reverse('ad-confirm', kwargs={'ad_pk': ad_id}), format='json')
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.data['status'], Ad.STATUS_DONE)

        # 6. Owner creates review
        resp = self.client.post(reverse('ad-review', kwargs={'ad_pk': ad_id}), {'rating':5,'comment':'Good'}, format='json')
        self.assertEqual(resp.status_code, 201)
        self.assertEqual(Review.objects.filter(ad_id=ad_id).count(), 1)

    def test_ticket_flow_and_support_reply(self):
        # 1. Customer creates ticket
        self.login('owner')
        resp = self.client.post(reverse('tickets-list-create'), {'title':'Help','message':'Issue'}, format='json')
        self.assertEqual(resp.status_code, 201)
        ticket_id = resp.data['id']

        # 2. Customer cannot reply to ticket as support (Forbidden)
        resp = self.client.post(reverse('ticket-reply'), {'ticket':ticket_id, 'message':'I reply as customer'}, format='json')
        self.assertEqual(resp.status_code, 403)

        # 3. Support replies
        # Fixed: Use full username 'support', not 'sup'
        self.login('support')
        resp = self.client.post(reverse('ticket-reply'), {'ticket':ticket_id, 'message':'Support reply'}, format='json')
        self.assertEqual(resp.status_code, 201)
        
        # 4. Check status update
        resp = self.client.get(reverse('ticket-detail', kwargs={'pk':ticket_id}))
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.data['status'], 'RESPONDED')