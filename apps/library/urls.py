from rest_framework.routers import DefaultRouter

from apps.library.views import BookViewSet, LoanViewSet

router = DefaultRouter()
router.register("library/books", BookViewSet, basename="book")
router.register("library/loans", LoanViewSet, basename="loan")

urlpatterns = router.urls
