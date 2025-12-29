from django.db import transaction
from .models import Ad, BidRequest

# services.py
from django.db import transaction
from .models import Ad, BidRequest

def accept_bid(ad: Ad, bid: BidRequest, by_user):
    """
    Owner selects a contractor from bids -> assign and set status to ASSIGNED.
    Also removes all other bids for that ad (so they can't be accepted later).
    """
    # permission check (owner/support/admin)
    if ad.owner != by_user and not by_user.is_support() and not by_user.is_admin():
        raise PermissionError("Only ad owner/support/admin can accept a bid.")

    # ensure the bid belongs to the ad (caller should pass correct bid, view already checks)
    if bid.ad_id != ad.id:
        raise ValueError("Bid does not belong to the given ad.")

    # ensure ad is open for accepting a bid
    if ad.status != Ad.STATUS_OPEN:
        raise PermissionError("Ad is not open for accepting bids.")

    with transaction.atomic():
        # assign and update ad
        ad.assigned_to = bid.contractor
        ad.status = Ad.STATUS_ASSIGNED
        ad.save()

        # delete all other bids for this ad
        BidRequest.objects.filter(ad=ad).exclude(pk=bid.pk).delete()

    return ad


def contractor_mark_done(ad: Ad, contractor_user):
    """
    Contractor marks job as done (status -> DONE_PENDING).
    """
    if ad.assigned_to != contractor_user and not contractor_user.is_support() and not contractor_user.is_admin():
        raise PermissionError("Only assigned contractor can mark done.")
    
    ad.status = Ad.STATUS_DONE_PENDING
    ad.save()
    return ad

def customer_confirm(ad: Ad, customer_user):
    """
    Customer confirms the work (status -> DONE).
    """
    if ad.owner != customer_user and not customer_user.is_support() and not customer_user.is_admin():
        raise PermissionError("Only owner/support/admin can confirm completion.")
    
    if ad.status not in [Ad.STATUS_DONE_PENDING, Ad.STATUS_ASSIGNED]:
         # Sometimes customers confirm before contractor marks explicitly, 
         # but usually strict flow requires pending. 
         # Based on your reqs, let's keep it strict or allow ASSIGNED too.
         pass 

    ad.status = Ad.STATUS_DONE
    ad.save()
    return ad
