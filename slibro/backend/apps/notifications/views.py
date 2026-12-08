from rest_framework import status
from rest_framework.permissions import IsAuthenticated, AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.permissions import IsLibrarianOrAdmin
from .models import Notification, Announcement


class NotificationListView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        qs = Notification.objects.filter(user=request.user)[:30]
        data = [
            {
                'id': n.pk,
                'notif_type': n.notif_type,
                'title': n.title,
                'message': n.message,
                'is_read': n.is_read,
                'created_at': n.created_at,
            }
            for n in qs
        ]
        unread_count = Notification.objects.filter(user=request.user, is_read=False).count()
        return Response({'notifications': data, 'unread_count': unread_count})


class NotificationMarkReadView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, pk):
        try:
            notif = Notification.objects.get(pk=pk, user=request.user)
        except Notification.DoesNotExist:
            return Response({'error': 'Notification not found.'}, status=status.HTTP_404_NOT_FOUND)
        notif.is_read = True
        notif.save(update_fields=['is_read'])
        return Response({'message': 'Marked as read.'})


class NotificationClearAllView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        deleted_count, _ = Notification.objects.filter(user=request.user).delete()
        return Response({'message': 'All notifications cleared.', 'deleted': deleted_count})


class AnnouncementListCreateView(APIView):
    def get_permissions(self):
        if self.request.method == 'GET':
            return [AllowAny()]
        return [IsLibrarianOrAdmin()]

    def get(self, request):
        qs = Announcement.objects.filter(is_active=True)[:10]
        return Response({
            'announcements': [
                {'id': a.pk, 'title': a.title, 'body': a.body, 'created_at': a.created_at}
                for a in qs
            ]
        })

    def post(self, request):
        title = (request.data.get('title') or '').strip()
        body = (request.data.get('body') or '').strip()
        if not title or not body:
            return Response({'error': 'Title and body are required.'}, status=status.HTTP_400_BAD_REQUEST)
        ann = Announcement.objects.create(title=title, body=body, created_by=request.user)
        return Response({'announcement': {'id': ann.pk, 'title': ann.title, 'body': ann.body}}, status=status.HTTP_201_CREATED)
