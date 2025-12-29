from django.urls import path
from .views import (
    CustomTokenObtainPairView, RegisterView,
    AdListCreateView, AdRetrieveUpdateDestroyView, AdCancelView,
    BidListCreateView, BidRetrieveDestroyView, AcceptBidView,
    ContractorMarkDoneView, CustomerConfirmView, ReviewCreateView,CustomerProfileView,
    ContractorListView,ContractorReviewListView, ContractorProfileView,TicketRespondView,BidListView,
    TicketListCreateView, TicketRetrieveUpdateDestroyView,UserListView,UserDetailView
)

urlpatterns = [
    # Auth
    path('auth/register/', RegisterView.as_view(), name='auth-register'),
    path('auth/token/', CustomTokenObtainPairView.as_view(), name='token_obtain_pair'),
    # customers
    path('customers/<int:customer_pk>/', CustomerProfileView.as_view(), name='customer-profile'),
    # Ads
    path('ads/', AdListCreateView.as_view(), name='ads-list-create'),
    path('ads/<int:pk>/', AdRetrieveUpdateDestroyView.as_view(), name='ads-detail'),
    path('ads/<int:ad_pk>/cancel/', AdCancelView.as_view(), name='ads-cancel'),

    # Bids
    path('ads/<int:ad_pk>/bids/', BidListCreateView.as_view(), name='ad-bids'),
    path('bids/<int:pk>/', BidRetrieveDestroyView.as_view(), name='bid-detail'),
    path('ads/<int:ad_pk>/accept/', AcceptBidView.as_view(), name='ad-accept'),
    path('bids/', BidListView.as_view(), name='bid-list'),
    path('bids/<int:pk>/', BidRetrieveDestroyView.as_view(), name='bid-detail'),

    # Workflow Status
    path('ads/<int:ad_pk>/mark-done/', ContractorMarkDoneView.as_view(), name='ad-mark-done'),
    path('ads/<int:ad_pk>/confirm/', CustomerConfirmView.as_view(), name='ad-confirm'),

    # Reviews
    path('ads/<int:ad_pk>/reviews/', ReviewCreateView.as_view(), name='ad-review'),

    # Contractors
    path('contractors/', ContractorListView.as_view(), name='contractor-list'),
    path('contractors/<int:contractor_pk>/', ContractorProfileView.as_view(), name='contractor-profile'),
    path('contractors/<int:contractor_pk>/reviews/', ContractorReviewListView.as_view(), name='contractor-reviews'),
    

# Users
    path('users/', UserListView.as_view(), name='user-list'),
    path('users/<int:pk>/', UserDetailView.as_view(), name='user-detail'),
    path('users/me/', UserDetailView.as_view(), {'pk': 'me'}, name='user-me'),
    # Tickets
    path('tickets/', TicketListCreateView.as_view(), name='tickets-list-create'),
path('tickets/<int:pk>/', TicketRetrieveUpdateDestroyView.as_view(), name='ticket-detail'),
path('tickets/<int:pk>/respond/', TicketRespondView.as_view(), name='ticket-respond'),

]