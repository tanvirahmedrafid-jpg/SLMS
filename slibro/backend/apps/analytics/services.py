from django.db.models import Max
from apps.catalog.models import Book
from apps.core.models import LibrarySettings


def recalculate_all_demand_scores():
    """
    Deterministic demand score formula:
    D = wB * B_norm + wR * R_norm + wS * S_norm + wQ * Q_norm
    All signals are normalized to [0, 100] relative to the catalog maximum.
    """
    settings_obj = LibrarySettings.get_settings()
    agg = Book.objects.filter(is_archived=False).aggregate(
        max_b=Max('borrow_count'),
        max_r=Max('reserve_count'),
        max_s=Max('survey_votes'),
        max_q=Max('search_hits'),
    )
    max_b = max(1, agg['max_b'] or 1)
    max_r = max(1, agg['max_r'] or 1)
    max_s = max(1, agg['max_s'] or 1)
    max_q = max(1, agg['max_q'] or 1)

    books = Book.objects.filter(is_archived=False)
    for book in books:
        b_norm = (book.borrow_count / max_b) * 100.0
        r_norm = (book.reserve_count / max_r) * 100.0
        s_norm = (book.survey_votes / max_s) * 100.0
        q_norm = (book.search_hits / max_q) * 100.0
        score = (
            settings_obj.weight_borrow * b_norm
            + settings_obj.weight_reserve * r_norm
            + settings_obj.weight_survey * s_norm
            + settings_obj.weight_search * q_norm
        )
        book.demand_score = round(score, 2)
        book.save(update_fields=['demand_score'])
