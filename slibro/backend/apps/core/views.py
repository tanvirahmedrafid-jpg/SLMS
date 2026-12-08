from django.shortcuts import render
from django.views.decorators.csrf import ensure_csrf_cookie


@ensure_csrf_cookie
def portal_home(request):
    """Render the S-liBro SLMS portal with CSRF cookie ensured."""
    return render(request, 'portal.html')


@ensure_csrf_cookie
def signup_page(request):
    """Render the dedicated Student Sign Up page with CSRF cookie ensured."""
    return render(request, 'signup.html')
