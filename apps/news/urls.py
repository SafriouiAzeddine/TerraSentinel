from django.urls import path

from apps.news.views import environmental_news_view

urlpatterns = [
    path("", environmental_news_view, name="environmental-news"),
]
