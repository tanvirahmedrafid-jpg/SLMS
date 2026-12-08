from django.conf import settings
from django.db.models import Q
from apps.catalog.models import Book
from apps.core.models import LibrarySettings
from .models import AIUsageLog


def _build_catalog_context(query: str) -> str:
    """Retrieve grounded catalog records from the database without exposing PII."""
    words = [w.strip() for w in query.split() if len(w.strip()) >= 3][:6]
    qs = Book.objects.filter(is_archived=False).select_related('category').prefetch_related('authors', 'courses')
    if words:
        q_filter = Q()
        for w in words:
            q_filter |= Q(title__icontains=w) | Q(description__icontains=w) | Q(category__name__icontains=w) | Q(courses__code__icontains=w)
        matched = qs.filter(q_filter).distinct()[:8]
    else:
        matched = qs.order_by('-demand_score')[:8]

    if not matched:
        matched = qs.order_by('-demand_score')[:5]

    lines = []
    for b in matched:
        authors = ', '.join(a.name for a in b.authors.all()) or 'Unknown'
        courses = ', '.join(c.code for c in b.courses.all()) or 'General'
        lines.append(
            f"- Title: {b.title} | ISBN: {b.isbn} | Authors: {authors} | Category: {b.category.name} | "
            f"Courses: {courses} | Available Copies: {b.available_copies}/{b.total_copies} | "
            f"Demand Score: {b.demand_score} | Shelf: {b.shelf_location or 'Main Stack'}"
        )
    return '\n'.join(lines) if lines else 'No matching books found in the catalog.'


def ask_libro_ai(user, prompt: str) -> dict:
    """Call Google Gemini via official google-genai SDK with database-grounded context."""
    lib_settings = LibrarySettings.get_settings()
    catalog_context = _build_catalog_context(prompt)

    system_instruction = (
        "You are LibroAI, the smart academic library assistant for S-liBro (Daffodil International University). "
        "Answer concisely and helpfully. When answering about library books, availability, or ISBNs, "
        "ONLY use the provided Catalog Context below. Never invent book availability, ISBNs, or policies. "
        f"Library policy: max {lib_settings.max_active_loans} active books, "
        f"loan duration {lib_settings.min_loan_days}-{lib_settings.max_loan_days} days (default {lib_settings.default_loan_days}), "
        f"overdue fine {lib_settings.fine_per_day_bdt} BDT/day.\n\n"
        f"Catalog Context:\n{catalog_context}"
    )

    if not settings.GEMINI_ENABLED or not settings.GEMINI_API_KEY:
        fallback = (
            "LibroAI is currently running in offline catalog mode (GEMINI_API_KEY not configured).\n\n"
            f"Here are relevant books from the S-liBro catalog:\n{catalog_context}"
        )
        AIUsageLog.objects.create(
            user=user,
            model_name='offline-fallback',
            prompt_chars=len(prompt),
            response_chars=len(fallback),
            success=True,
        )
        return {'reply': fallback, 'model': 'offline-fallback'}

    try:
        from google import genai
        from google.genai import types

        client = genai.Client(api_key=settings.GEMINI_API_KEY)
        response = client.models.generate_content(
            model=settings.GEMINI_MODEL,
            contents=prompt,
            config=types.GenerateContentConfig(
                system_instruction=system_instruction,
                temperature=0.4,
                max_output_tokens=600,
            ),
        )
        reply_text = (response.text or '').strip() or 'I could not generate a response. Please try again.'
        AIUsageLog.objects.create(
            user=user,
            model_name=settings.GEMINI_MODEL,
            prompt_chars=len(prompt),
            response_chars=len(reply_text),
            success=True,
        )
        return {'reply': reply_text, 'model': settings.GEMINI_MODEL}
    except Exception as exc:
        AIUsageLog.objects.create(
            user=user,
            model_name=settings.GEMINI_MODEL,
            prompt_chars=len(prompt),
            response_chars=0,
            success=False,
            error_message=str(exc)[:500],
        )
        fallback = (
            "LibroAI encountered a temporary issue connecting to Gemini. "
            f"Based on our catalog:\n{catalog_context}"
        )
        return {'reply': fallback, 'model': 'fallback', 'error': 'AI service temporarily unavailable'}
