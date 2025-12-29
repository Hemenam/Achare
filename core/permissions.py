from rest_framework import permissions

class IsOwnerOrReadOnly(permissions.BasePermission):
    """
    Object has owner attribute 'owner' or 'creator' — owner or staff may edit/delete.
    """
    def has_object_permission(self, request, view, obj):
        if request.method in permissions.SAFE_METHODS:
            return True
        
        # Superusers can do anything
        if request.user.is_superuser or request.user.is_staff:
            return True

        if hasattr(obj, 'owner'):
            return obj.owner == request.user
        if hasattr(obj, 'creator'):
            return obj.creator == request.user
            
        return False

class IsTicketOwnerOrSupport(permissions.BasePermission):
    """
    Ticket creator may view/edit; support/admin can edit/delete any ticket.
    """
    def has_object_permission(self, request, view, obj):
        if not request.user or not request.user.is_authenticated:
            return False

        is_staff_role = request.user.is_support() or request.user.is_admin()
        
        if request.method in permissions.SAFE_METHODS:
            return obj.creator == request.user or is_staff_role
        
        return obj.creator == request.user or is_staff_role

class IsContractor(permissions.BasePermission):
    def has_permission(self, request, view):
        return bool(request.user and request.user.is_authenticated and request.user.is_contractor())

class IsCustomer(permissions.BasePermission):
    def has_permission(self, request, view):
        return bool(request.user and request.user.is_authenticated and request.user.is_customer())

class IsSupport(permissions.BasePermission):
    def has_permission(self, request, view):
        return bool(request.user and request.user.is_authenticated and request.user.is_support())