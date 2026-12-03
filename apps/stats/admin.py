import nested_admin
from django.contrib import admin
from unfold.admin import ModelAdmin

from .models import BattingStatLine

class BattingStatLineAdmin(ModelAdmin):
    list_display = ('player', 'game', 'at_bats', 'hits', 'batting_average')
    list_filter = ('game__season',)
    search_fields = ('player__first_name', 'player__last_name')

class BattingStatLineInline(nested_admin.NestedTabularInline):
    model = BattingStatLine
    extra = 1
    autocomplete_fields = ['player']

    def has_add_permission(self, request, obj=None):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
