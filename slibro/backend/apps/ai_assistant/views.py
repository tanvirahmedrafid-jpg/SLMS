from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.catalog.models import Book
from apps.catalog.serializers import BookSerializer
from .models import AIConversation, AIMessage
from .services import ask_libro_ai


class LibroAIChatView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        prompt = (request.data.get('message') or '').strip()
        if not prompt:
            return Response({'error': 'Message is required.'}, status=status.HTTP_400_BAD_REQUEST)
        if len(prompt) > 1500:
            return Response({'error': 'Message is too long (max 1500 characters).'}, status=status.HTTP_400_BAD_REQUEST)

        conv, _ = AIConversation.objects.get_or_create(user=request.user, title='LibroAI Chat')
        AIMessage.objects.create(conversation=conv, sender=AIMessage.Sender.USER, content=prompt)

        result = ask_libro_ai(request.user, prompt)
        AIMessage.objects.create(conversation=conv, sender=AIMessage.Sender.ASSISTANT, content=result['reply'])

        return Response({
            'reply': result['reply'],
            'model': result['model'],
        })


class AIRecommendationsView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        interests = []
        if hasattr(request.user, 'student_profile'):
            interests = [i.lower() for i in (request.user.student_profile.interests or [])]

        books = Book.objects.filter(is_archived=False).select_related('category').prefetch_related('authors', 'courses')
        recs = []
        for b in books:
            score = b.demand_score
            reasons = [f"Demand score {b.demand_score:.1f}"]
            cat_lower = b.category.name.lower()
            if any(tag in cat_lower or tag in b.title.lower() for tag in interests):
                score += 20.0
                reasons.append("Matches your study interests")
            if b.available_copies > 0:
                reasons.append(f"{b.available_copies} copies available")
            recs.append({
                'book': BookSerializer(b).data,
                'recommendation_score': round(score, 2),
                'reason': ' • '.join(reasons),
            })

        recs.sort(key=lambda x: x['recommendation_score'], reverse=True)
        return Response({'recommendations': recs[:8]})
