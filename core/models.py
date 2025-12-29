from django.db import models
from django.contrib.auth.models import AbstractUser

class User(AbstractUser):
    ROLE_CUSTOMER = 'customer'
    ROLE_CONTRACTOR = 'contractor'
    ROLE_SUPPORT = 'support'
    ROLE_ADMIN = 'admin'

    ROLE_CHOICES = [
        (ROLE_CUSTOMER, 'Customer'),
        (ROLE_CONTRACTOR, 'Contractor'),
        (ROLE_SUPPORT, 'Support'),
        (ROLE_ADMIN, 'Admin'),
    ]

    phone = models.CharField(max_length=20, unique=True, null=True, blank=True)
    role = models.CharField(max_length=20, choices=ROLE_CHOICES, default=ROLE_CUSTOMER)

    def is_customer(self):
        return self.role == self.ROLE_CUSTOMER

    def is_contractor(self):
        return self.role == self.ROLE_CONTRACTOR

    def is_support(self):
        # Superadmins should be able to do anything a support person can do
        return self.role == self.ROLE_SUPPORT or self.is_superuser or self.role == self.ROLE_ADMIN
    def is_admin(self):
        return self.role == self.ROLE_ADMIN or self.is_superuser

    def __str__(self):
        return self.username

class Ad(models.Model):
    STATUS_OPEN = 'OPEN'                  # contractors can bid
    STATUS_ASSIGNED = 'ASSIGNED'          # a contractor selected
    STATUS_DONE_PENDING = 'DONE_PENDING'  # contractor marked done, waiting for customer confirm
    STATUS_DONE = 'DONE'                  # customer confirmed final done
    STATUS_CANCELLED = 'CANCELLED'        # cancelled any time

    STATUS_CHOICES = [
        (STATUS_OPEN, 'Open'),
        (STATUS_ASSIGNED, 'Assigned'),
        (STATUS_DONE_PENDING, 'Done (pending confirmation)'),
        (STATUS_DONE, 'Done'),
        (STATUS_CANCELLED, 'Cancelled'),
    ]

    title = models.CharField(max_length=255)
    description = models.TextField()
    # Requirement: Ad needs a Category
    category = models.CharField(max_length=100, default='General', blank=True)
    
    owner = models.ForeignKey(User, related_name='ads', on_delete=models.CASCADE)
    assigned_to = models.ForeignKey(User, null=True, blank=True, related_name='assigned_ads', on_delete=models.SET_NULL)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default=STATUS_OPEN)
    
    # Requirement: Ad needs Time and Location (usually set after assignment or during creation)
    execution_time = models.DateTimeField(null=True, blank=True)
    location = models.CharField(max_length=255, null=True, blank=True)
    

    visible = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def cancel(self, by_user):
        # Allow cancellation if user is owner, support, or admin
        if self.owner != by_user and not by_user.is_support() and not by_user.is_admin():
            raise PermissionError("Only owner/support/admin can cancel ad.")
        self.status = self.STATUS_CANCELLED
        self.visible = False
        self.save()

    def __str__(self):
        return f"{self.title} ({self.status})"

class BidRequest(models.Model):
    ad = models.ForeignKey(Ad, related_name='bids', on_delete=models.CASCADE)
    contractor = models.ForeignKey(User, related_name='bids', on_delete=models.CASCADE)
    message = models.TextField(blank=True)
    price = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ('ad', 'contractor')

# models.py

# models.py

class Review(models.Model):
    ad = models.ForeignKey(Ad, related_name='reviews', on_delete=models.CASCADE)
    reviewer = models.ForeignKey(User, related_name='given_reviews', on_delete=models.CASCADE)
    contractor = models.ForeignKey(User, related_name='received_reviews', on_delete=models.CASCADE)
    rating = models.PositiveSmallIntegerField()  # 1..5
    comment = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.CheckConstraint(
                check=models.Q(rating__gte=1) & models.Q(rating__lte=5),
                name='rating_range'
            ),
            models.UniqueConstraint(
                fields=['ad','reviewer'],
                name='unique_review_per_ad_per_reviewer'
            ),
        ]

class Ticket(models.Model):
    STATUS_OPEN = 'OPEN'
    STATUS_RESPONDED = 'RESPONDED'

    STATUS_CHOICES = [
        (STATUS_OPEN, 'Open'),
        (STATUS_RESPONDED, 'Responded'),
    ]

    creator = models.ForeignKey(User, related_name='tickets', on_delete=models.CASCADE)
    related_ad = models.ForeignKey(
        Ad, null=True, blank=True, related_name='tickets', on_delete=models.SET_NULL
    )

    title = models.CharField(max_length=255)
    message = models.TextField()

    response = models.TextField(null=True, blank=True)
    responder = models.ForeignKey(
        User, null=True, blank=True, on_delete=models.SET_NULL, related_name='answered_tickets'
    )

    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default=STATUS_OPEN)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['created_at']