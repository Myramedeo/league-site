from django.contrib import admin
from unfold.admin import ModelAdmin, TabularInline

from .models import Album, Photo


class PhotoInline(TabularInline):
    model = Photo
    extra = 1
    fields = ('title', 'image', 'caption', 'active', 'order')


@admin.register(Album)
class AlbumAdmin(ModelAdmin):
    list_display = ('name', 'active', 'order', 'created_at')
    list_filter = ('active',)
    search_fields = ('name', 'description')
    inlines = [PhotoInline]


@admin.register(Photo)
class PhotoAdmin(ModelAdmin):
    list_display = ('title', 'album', 'active', 'order', 'created_at')
    list_filter = ('active', 'album')
    search_fields = ('title', 'caption')