from rest_framework import serializers
from django.contrib.auth import get_user_model
from .models import Ad, BidRequest, Review, Ticket
from .models import User

User = get_user_model()

# 1. User Serializer
class UserSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = ['id', 'username', 'email', 'phone', 'role', 'is_staff']

# 2. Register Serializer

class RegisterSerializer(serializers.ModelSerializer):
    password = serializers.CharField(write_only=True, min_length=6)
    role = serializers.ChoiceField(choices=User.ROLE_CHOICES, required=False)

    class Meta:
        model = User
        fields = ['id', 'username', 'email', 'phone', 'password', 'role']
        extra_kwargs = {'role': {'required': False}}

    def get_fields(self):
        fields = super().get_fields()
        request = self.context.get('request')
        if not (request and request.user and request.user.is_authenticated and
                (request.user.is_support() or request.user.is_admin())):
            fields.pop('role', None)
        return fields

    def validate(self, attrs):
        request = self.context.get('request')
        if 'role' in attrs:
            if not (request and request.user and request.user.is_authenticated and
                    (request.user.is_support() or request.user.is_admin())):
                raise serializers.ValidationError({'role': 'Only admin/support can assign roles.'})
        return attrs

    def create(self, validated_data):
        request = self.context.get('request')
        # اگر نقش فرستاده شده باشد و فرستنده admin/support باشد از آن استفاده می‌کنیم
        role = validated_data.pop('role', None)
        password = validated_data.pop('password')
        if role:
            if not (request and request.user and request.user.is_authenticated and
                    (request.user.is_support() or request.user.is_admin())):
                # محافظت دو مرحله‌ای — نباید به این حالت برسیم چون validate قبلاً رد کرده،
                # ولی برای ایمنی دوباره چک می‌کنیم
                role = User.ROLE_CUSTOMER
        if not role:
            role = User.ROLE_CUSTOMER

        user = User(**validated_data)
        user.role = role
        user.set_password(password)
        user.save()
        return user
# 3. Bid Serializer
class BidSerializer(serializers.ModelSerializer):
    contractor = UserSerializer(read_only=True)
    class Meta:
        model = BidRequest
        fields = ['id', 'ad', 'contractor', 'message', 'price', 'created_at']
        read_only_fields = ['ad', 'contractor', 'created_at'] 

# 4. Review Serializer
# serializers.py

# serializers.py

class ReviewSerializer(serializers.ModelSerializer):
    reviewer = UserSerializer(read_only=True)
    contractor = UserSerializer(read_only=True)

    class Meta:
        model = Review
        fields = ['id', 'ad', 'reviewer', 'contractor', 'rating', 'comment', 'created_at']
        read_only_fields = ['ad', 'reviewer', 'contractor', 'created_at']

    def validate_rating(self, value):
        if not (1 <= value <= 5):
            raise serializers.ValidationError("Rating must be between 1 and 5.")
        return value


# 5. Ad Serializers
class AdCreateSerializer(serializers.ModelSerializer):
    class Meta:
        model = Ad
        # Requirement: Added category, execution_time, location to input
        fields = ['id', 'title', 'description', 'category', 'execution_time', 'location']

class AdDetailSerializer(serializers.ModelSerializer):
    owner = UserSerializer(read_only=True)
    assigned_to = UserSerializer(read_only=True)
    bids = serializers.SerializerMethodField()
    reviews = serializers.SerializerMethodField()

    class Meta:
        model = Ad
        # Requirement: Output new fields
        fields = ['id', 'title', 'description', 'category', 'execution_time', 'location', 
                  'owner', 'assigned_to', 'status', 'visible', 'bids', 'reviews', 'created_at']

    def get_bids(self, obj):
        request = self.context.get('request')
        if request and (request.user == obj.owner or request.user.is_support() or request.user.is_admin()):
            return BidSerializer(obj.bids.all(), many=True).data
        return None

    def get_reviews(self, obj):
        return ReviewSerializer(obj.reviews.all().order_by('-created_at'), many=True).data

# 6. Ticket Serializers
class TicketSerializer(serializers.ModelSerializer):
    class Meta:
        model = Ticket
        fields = ['id', 'title', 'message', 'response', 'related_ad', 'status', 'created_at']
        read_only_fields = ['response', 'status', 'created_at', 'responder']

class ContractorListSerializer(serializers.ModelSerializer):
    avg_rating = serializers.FloatField(read_only=True)
    review_count = serializers.IntegerField(read_only=True)

    class Meta:
        model = User
        fields = [
            'id', 'username', 'email', 'phone', 'role',
            'avg_rating', 'review_count'
        ]
class ContractorReviewSerializer(serializers.ModelSerializer):
    reviewer = serializers.StringRelatedField(read_only=True)  # فقط نام کاربری نمایش داده می‌شود

    class Meta:
        model = Review
        fields = ['id', 'ad', 'reviewer', 'rating', 'comment', 'created_at']
