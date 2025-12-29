from django.shortcuts import get_object_or_404
from django.db.models import Avg, Count, Q
from rest_framework import generics, status, permissions, filters,serializers
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework_simplejwt.views import TokenObtainPairView
from rest_framework_simplejwt.serializers import TokenObtainPairSerializer
from drf_spectacular.utils import extend_schema, OpenApiExample
from rest_framework.exceptions import ValidationError
from drf_spectacular.utils import extend_schema, OpenApiParameter, OpenApiTypes

from django.contrib.auth import get_user_model
from .models import Ad, BidRequest, Review, Ticket
from .serializers import (
    UserSerializer,ContractorReviewSerializer, RegisterSerializer, AdCreateSerializer, AdDetailSerializer,
    BidSerializer, ReviewSerializer, TicketSerializer,ContractorListSerializer
)
from rest_framework.exceptions import PermissionDenied

from .permissions import (
    IsOwnerOrReadOnly, IsTicketOwnerOrSupport, IsSupport, IsContractor
)
from .services import accept_bid, contractor_mark_done, customer_confirm

User = get_user_model()

# ---------------- Authentication ----------------

class CustomTokenObtainPairSerializer(TokenObtainPairSerializer):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields[self.username_field].required = False

    def validate(self, attrs):
        login_value = (
            self.initial_data.get('login') or
            self.initial_data.get('username') or
            self.initial_data.get('email') or
            self.initial_data.get('phone')
        )
        password = attrs.get('password')

        if not login_value:
            raise serializers.ValidationError({
                'detail': 'Provide username, email, or phone.'
            })

        user = User.objects.filter(
            Q(username__iexact=login_value) | 
            Q(email__iexact=login_value) | 
            Q(phone__iexact=login_value)
        ).first()

        if user and user.check_password(password):
            if not user.is_active:
                raise serializers.ValidationError({'detail': 'Account is disabled.'})
            # Inject correct username for SimpleJWT to process
            attrs[self.username_field] = user.username
            return super().validate(attrs)
        
        raise serializers.ValidationError({'detail': 'No active account found with the given credentials'})

class CustomTokenObtainPairView(TokenObtainPairView):
    serializer_class = CustomTokenObtainPairSerializer

class RegisterView(generics.CreateAPIView):
    serializer_class = RegisterSerializer
    permission_classes = [permissions.AllowAny]

    def get_serializer_context(self):
        ctx = super().get_serializer_context()
        ctx.update({'request': self.request})
        return ctx

# ---------------- Ad CRUD ----------------
class AdListCreateView(generics.ListCreateAPIView):
    permission_classes = [permissions.IsAuthenticatedOrReadOnly]
    
    def get_serializer_class(self):
        if self.request.method == 'GET':
            return AdDetailSerializer
        return AdCreateSerializer

    def get_queryset(self):
        user = self.request.user
        if user.is_authenticated and (user.is_support() or user.is_admin()):
            return Ad.objects.all().order_by('-created_at')
        return Ad.objects.filter(visible=True).order_by('-created_at')

    def perform_create(self, serializer):
        user = self.request.user
        # Only customers (and support/admin) can create ads
        if not (user.is_authenticated and (user.is_customer() or user.is_support() or user.is_admin())):
            raise PermissionDenied("Only customers (or support/admin) can create ads.")
        serializer.save(owner=user)
class AdRetrieveUpdateDestroyView(generics.RetrieveUpdateDestroyAPIView):
    queryset = Ad.objects.all()
    permission_classes = [IsOwnerOrReadOnly]
    serializer_class = AdDetailSerializer

    def get(self, request, *args, **kwargs):
        ad = self.get_object()
        # Custom visibility check
        is_privileged = request.user.is_authenticated and (
            request.user == ad.owner or request.user.is_support() or request.user.is_admin()
        )
        if not ad.visible and not is_privileged:
             return Response({'detail':'Not found.'}, status=status.HTTP_404_NOT_FOUND)
        return super().get(request, *args, **kwargs)

    def perform_update(self, serializer):
        ad = self.get_object()
        # Security: Prevent contractors from editing descriptions
        if self.request.user != ad.owner and not (self.request.user.is_support() or self.request.user.is_admin()):
             raise PermissionDenied("Only owner can update the ad.")
        serializer.save()

    def perform_destroy(self, instance):
        if self.request.user == instance.owner or self.request.user.is_support() or self.request.user.is_admin():
            instance.cancel(self.request.user)
        else:
            raise PermissionDenied("Not permitted to delete ad.")

# ---------------- Ad Actions (Bids, Status) ----------------
class AdCancelView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request, ad_pk):
        ad = get_object_or_404(Ad, pk=ad_pk)
        try:
            ad.cancel(request.user)
        except PermissionError as e:
            return Response({'detail': str(e)}, status=403)
        return Response({'detail': 'Ad cancelled'})

class BidListCreateView(generics.ListCreateAPIView):
    serializer_class = BidSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
        ad_pk = self.kwargs.get('ad_pk')
        ad = get_object_or_404(Ad, pk=ad_pk)
        user = self.request.user
        
        # Owner/Support/Admin see all bids for the ad
        if user == ad.owner or user.is_support() or user.is_admin():
            return BidRequest.objects.filter(ad=ad).order_by('-created_at')

        # Contractors see only their own bids for this ad
        if user.is_contractor():
            return BidRequest.objects.filter(ad=ad, contractor=user).order_by('-created_at')

        # other authenticated users: no bids
        return BidRequest.objects.none()

    def perform_create(self, serializer):
        ad_pk = self.kwargs.get('ad_pk')
        ad = get_object_or_404(Ad, pk=ad_pk)
        
        if not (self.request.user.is_contractor() or self.request.user.is_support() or self.request.user.is_admin()):
            raise PermissionDenied("Only contractors can bid.")
        if ad.status != Ad.STATUS_OPEN:
            raise PermissionDenied("Ad is not open for bidding.")
        
        # Prevent double bidding (one bid per contractor per ad)
        if BidRequest.objects.filter(ad=ad, contractor=self.request.user).exists():
             raise ValidationError("You have already placed a bid on this ad.")

        serializer.save(ad=ad, contractor=self.request.user)

class BidRetrieveDestroyView(generics.RetrieveDestroyAPIView):
    """
    GET: View details of a specific bid.
    DELETE: Allows a contractor to cancel their own bid, or Admin/Support/ad-owner to remove it.
    """
    serializer_class = BidSerializer
    permission_classes = [permissions.IsAuthenticated]
    queryset = BidRequest.objects.all()

    def get_object(self):
        obj = super().get_object()
        user = self.request.user

        # allowed viewers: bid contractor, ad owner, support/admin
        if user == obj.contractor or user == obj.ad.owner or user.is_support() or user.is_admin():
            return obj

        raise PermissionDenied("You do not have permission to view this bid.")

    def perform_destroy(self, instance):
        user = self.request.user
        is_owner = user == instance.contractor
        is_staff = user.is_support() or user.is_admin()
        is_ad_owner = user == instance.ad.owner

        # Allow deletion by bid contractor (only while ad is still OPEN),
        # ad owner, or support/admin.
        if not (is_owner or is_staff or is_ad_owner):
            raise PermissionDenied("You can only cancel your own bid or be support/admin/ad owner.")

        if instance.ad.status != Ad.STATUS_OPEN and is_owner:
            # contractors can't cancel their bid after ad progressed
            raise PermissionDenied("Cannot cancel your bid after the ad is no longer open.")

        instance.delete()


class BidListView(generics.ListAPIView):
    """
    GET /api/bids/
    - Contractors: list all bids created by the authenticated contractor (so they can see IDs).
    - Support/Admin: list all bids.
    - Other users: empty queryset.
    """
    serializer_class = BidSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
        user = self.request.user
        # Support/Admin see everything
        if user.is_support() or user.is_admin():
            return BidRequest.objects.all().order_by('-created_at')

        # Contractors see only their own bids
        if user.is_contractor():
            return BidRequest.objects.filter(contractor=user).order_by('-created_at')

        # Other authenticated users see none
        return BidRequest.objects.none()
class AcceptBidView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    @extend_schema(request=OpenApiExample('Accept', value={'bid_id': 1}), responses=AdDetailSerializer)
    def post(self, request, ad_pk):
        ad = get_object_or_404(Ad, pk=ad_pk)
        bid_id = request.data.get('bid_id')
        if not bid_id:
            return Response({'detail': 'bid_id required.'}, status=400)
        
        bid = get_object_or_404(BidRequest, pk=bid_id, ad=ad)
        try:
            accept_bid(ad, bid, by_user=request.user)
        except PermissionError as e:
            return Response({'detail': str(e)}, status=403)
            
        return Response(AdDetailSerializer(ad, context={'request': request}).data)

class ContractorMarkDoneView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request, ad_pk):
        ad = get_object_or_404(Ad, pk=ad_pk)
        try:
            contractor_mark_done(ad, request.user)
        except PermissionError as e:
            return Response({'detail': str(e)}, status=403)
        return Response(AdDetailSerializer(ad, context={'request': request}).data)
from drf_spectacular.utils import extend_schema, OpenApiParameter, OpenApiTypes
from rest_framework.exceptions import ValidationError

@extend_schema(
    parameters=[
        OpenApiParameter(name='rating', type=OpenApiTypes.INT, location=OpenApiParameter.QUERY,
                         description='Exact rating to filter by (1..5)'),
        OpenApiParameter(name='min_rating', type=OpenApiTypes.INT, location=OpenApiParameter.QUERY,
                         description='Minimum rating (inclusive)'),
        OpenApiParameter(name='max_rating', type=OpenApiTypes.INT, location=OpenApiParameter.QUERY,
                         description='Maximum rating (inclusive)'),
        OpenApiParameter(name='ordering', type=OpenApiTypes.STR, location=OpenApiParameter.QUERY,
                         description='Ordering, e.g. created_at or -created_at (default -created_at)'),
    ]
)
class ContractorReviewListView(generics.ListAPIView):
    """
    List reviews for a contractor with optional rating filters:
    ?rating=5
    ?min_rating=3&max_rating=4
    """
    serializer_class = ContractorReviewSerializer
    permission_classes = [permissions.AllowAny]
    filter_backends = [filters.OrderingFilter]
    ordering_fields = ['created_at', 'rating']
    ordering = ['-created_at']

    def get_queryset(self):
        contractor_pk = self.kwargs.get('contractor_pk')
        contractor = get_object_or_404(User, pk=contractor_pk, role=User.ROLE_CONTRACTOR)

        qs = Review.objects.filter(contractor=contractor)

        # parse query params
        rating = self.request.query_params.get('rating')
        min_rating = self.request.query_params.get('min_rating')
        max_rating = self.request.query_params.get('max_rating')

        def _to_int(val, name):
            try:
                return int(val)
            except (TypeError, ValueError):
                raise ValidationError({name: f"Must be an integer between 1 and 5."})

        if rating is not None:
            r = _to_int(rating, 'rating')
            if r < 1 or r > 5:
                raise ValidationError({'rating': 'Rating must be between 1 and 5.'})
            qs = qs.filter(rating=r)
        else:
            if min_rating is not None:
                mr = _to_int(min_rating, 'min_rating')
                if mr < 1 or mr > 5:
                    raise ValidationError({'min_rating': 'Must be between 1 and 5.'})
                qs = qs.filter(rating__gte=mr)
            if max_rating is not None:
                xr = _to_int(max_rating, 'max_rating')
                if xr < 1 or xr > 5:
                    raise ValidationError({'max_rating': 'Must be between 1 and 5.'})
                qs = qs.filter(rating__lte=xr)

        return qs.order_by('-created_at')

class CustomerConfirmView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request, ad_pk):
        ad = get_object_or_404(Ad, pk=ad_pk)
        try:
            customer_confirm(ad, request.user)
        except Exception as e:
            return Response({'detail': str(e)}, status=400)
        return Response(AdDetailSerializer(ad, context={'request': request}).data)

# views.py
# views.py

class ReviewCreateView(generics.CreateAPIView):
    serializer_class = ReviewSerializer
    permission_classes = [permissions.IsAuthenticated]

    def perform_create(self, serializer):
        ad_pk = self.kwargs.get('ad_pk')
        ad = get_object_or_404(Ad, pk=ad_pk)

        # Only ad owner (customer) may review — support/admin can create? keep policy consistent
        if ad.owner != self.request.user and not (self.request.user.is_admin() or self.request.user.is_support()):
            raise PermissionDenied("Only the ad owner can create a review.")

        # Only after job is fully done
        if ad.status != Ad.STATUS_DONE:
            raise PermissionDenied("Ad must be DONE to allow review.")

        # Must have an assigned contractor
        if not ad.assigned_to:
            raise PermissionDenied("No contractor assigned to this ad.")

        # Prevent duplicate review by the same reviewer for this ad
        if Review.objects.filter(ad=ad, reviewer=self.request.user).exists():
            raise ValidationError("You have already reviewed this ad.")

        # Save: the view sets ad/reviewer/contractor
        serializer.save(ad=ad, reviewer=self.request.user, contractor=ad.assigned_to)

# ---------------- Contractor Profiles ----------------
@extend_schema(
    parameters=[
        OpenApiParameter(
            name='min_rating',
            type=OpenApiTypes.FLOAT,
            location=OpenApiParameter.QUERY,
            description='Minimum average rating (e.g. 4.0). Filters contractors whose avg_rating >= min_rating.',
            required=False,
        ),
        OpenApiParameter(
            name='min_reviews',
            type=OpenApiTypes.INT,
            location=OpenApiParameter.QUERY,
            description='Minimum number of reviews (e.g. 3). Filters contractors with review_count >= min_reviews.',
            required=False,
        ),
        OpenApiParameter(
            name='ordering',
            type=OpenApiTypes.STR,
            location=OpenApiParameter.QUERY,
            description='Ordering fields (e.g. -avg_rating or -review_count).',
            required=False,
        ),
    ]
)

class ContractorListView(generics.ListAPIView):
    serializer_class = ContractorListSerializer
    permission_classes = [permissions.AllowAny]
    filter_backends = [filters.OrderingFilter]
    ordering_fields = ['avg_rating', 'review_count']
    ordering = ['-avg_rating', '-review_count']  # default descending

    def get_queryset(self):
        qs = User.objects.filter(role=User.ROLE_CONTRACTOR).annotate(
            avg_rating=Avg('received_reviews__rating'),
            review_count=Count('received_reviews')
        )

        # Filtering by min_rating and min_reviews if provided
        min_rating = self.request.query_params.get('min_rating')
        min_reviews = self.request.query_params.get('min_reviews')
        if min_rating:
            qs = qs.filter(avg_rating__gte=float(min_rating))
        if min_reviews:
            qs = qs.filter(review_count__gte=int(min_reviews))

        return qs

class ContractorProfileView(APIView):
    permission_classes = [permissions.AllowAny]

    def get(self, request, contractor_pk):
        contractor = get_object_or_404(
            User, pk=contractor_pk, role=User.ROLE_CONTRACTOR
        )

        completed_ads = Ad.objects.filter(
            assigned_to=contractor,
            status=Ad.STATUS_DONE
        ).order_by('-updated_at')

        avg_rating = Review.objects.filter(
            contractor=contractor
        ).aggregate(avg=Avg('rating'))['avg'] or 0

        return Response({
            'contractor': UserSerializer(contractor).data,
            'completed_count': completed_ads.count(),
            'avg_rating': round(float(avg_rating), 1),
            'completed_ads': AdDetailSerializer(
                completed_ads,
                many=True,
                context={'request': request}
            ).data
        })

# ---------------- Ticket System ----------------
class TicketListCreateView(generics.ListCreateAPIView):
    serializer_class = TicketSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
        user = self.request.user
        if user.is_support() or user.is_admin():
            return Ticket.objects.all().order_by('-created_at')
        return Ticket.objects.filter(creator=user).order_by('-created_at')

    def perform_create(self, serializer):
        user = self.request.user
        if not (user.is_customer() or user.is_contractor()):
            raise PermissionDenied(
                "Only customers or contractors can create tickets."
            )
        serializer.save(creator=user)

class TicketRetrieveUpdateDestroyView(generics.RetrieveUpdateDestroyAPIView):
    queryset = Ticket.objects.all()
    serializer_class = TicketSerializer
    permission_classes = [IsTicketOwnerOrSupport]

class TicketRespondSerializer(serializers.Serializer):
    response = serializers.CharField()

class TicketRespondView(APIView):
    permission_classes = [IsSupport]

    @extend_schema(
        request=TicketRespondSerializer,
        responses={200: OpenApiExample(
            'Success',
            value={'detail': 'Ticket responded successfully.'}
        )}
    )
    def post(self, request, pk):
        ticket = get_object_or_404(Ticket, pk=pk)

        if ticket.status == Ticket.STATUS_RESPONDED:
            return Response({'detail': 'Ticket already responded.'}, status=400)

        response_text = request.data.get('response')
        if not response_text:
            return Response({'detail': 'Response text is required.'}, status=400)

        ticket.response = response_text
        ticket.responder = request.user
        ticket.status = Ticket.STATUS_RESPONDED
        ticket.save()

        return Response({'detail': 'Ticket responded successfully.'})

        #user
class UserListView(generics.ListAPIView):
    """
    List all users. Usually restricted to Admin/Support.
    """
    queryset = User.objects.all()
    serializer_class = UserSerializer
    permission_classes = [IsSupport] # Only Support/Admin can see the full user list

class UserDetailView(generics.RetrieveUpdateDestroyAPIView): # Change this line
    """
    Retrieve, Update, or Delete a specific user. 
    Users can update their own info; Admin/Support can update/delete others.
    """
    queryset = User.objects.all()
    serializer_class = UserSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_object(self):
        pk = self.kwargs.get('pk')
        if pk == 'me':
            return self.request.user
        return super().get_object()

    def perform_update(self, serializer):
        obj = self.get_object()
        # Permission check for updating
        if self.request.user != obj and not (self.request.user.is_support() or self.request.user.is_admin()):
            raise PermissionDenied("You cannot edit this profile.")
        serializer.save()

    def perform_destroy(self, instance):
        # Prevent users from deleting themselves via this endpoint if you want, 
        # or allow it if that's the requirement.
        # Requirement: Admin and Support can delete.
        if self.request.user.is_support() or self.request.user.is_admin():
            instance.delete()
        else:
            raise PermissionDenied("Only Admin or Support can delete users.")
class CustomerProfileView(generics.RetrieveAPIView):
    queryset = User.objects.all()
    serializer_class = UserSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request, customer_pk):
        customer = get_object_or_404(User, pk=customer_pk)
        ads = Ad.objects.filter(owner=customer).order_by('-created_at')
        
        return Response({
            'customer': UserSerializer(customer).data,
            'ads': AdDetailSerializer(ads, many=True, context={'request': request}).data
        })