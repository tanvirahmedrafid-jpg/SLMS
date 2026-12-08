from django.shortcuts import render
from django.views.decorators.csrf import ensure_csrf_cookie


@ensure_csrf_cookie
def portal_home(request):
    """Render the S-liBro SLMS portal with CSRF cookie ensured."""
    return render(request, 'portal.html')
