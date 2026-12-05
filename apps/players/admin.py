from django.contrib import admin, messages
from unfold.admin import ModelAdmin, TabularInline

from django.contrib.admin import helpers
from django.http import HttpResponseRedirect
from django.template.response import TemplateResponse
from django.urls import reverse

from .models import Player, PlayerMergeAudit, PlayerRegistration, Roster
from .services import find_duplicate_players, merge_players, undo_player_merge

from django import forms
from django.db import transaction
from unfold.forms import ActionForm
from unfold.widgets import UnfoldAdminSelectWidget
from teams.models import Team


class RosterInline(TabularInline):
    model = Roster
    extra = 1

class PlayerRegistrationActionForm(ActionForm):
    team = forms.ModelChoiceField(
        queryset=Team.objects.all(),
        required=False,
        label="",
        empty_label="Select a team",
        widget=UnfoldAdminSelectWidget,
    )

@admin.action(description='Find likely duplicate names among the selected players')
def find_duplicate_selected_players(modeladmin, request, queryset):
    players = list(queryset.order_by('last_name', 'first_name')) if queryset.exists() else list(Player.objects.order_by('last_name', 'first_name'))
    matches = find_duplicate_players(players=players, threshold=0.8)

    if not matches:
        modeladmin.message_user(request, 'No likely duplicate names were found.', level=messages.INFO)
        return

    preview = '; '.join(
        f'{match["left"]} / {match["right"]} ({match["score"]:.2f})'
        for match in matches[:10]
    )
    if len(matches) > 10:
        preview = f'{preview} ... and {len(matches) - 10} more.'

    modeladmin.message_user(request, f'Likely duplicates: {preview}', level=messages.WARNING)


@admin.action(description='Merge selected players into the chosen record')
def merge_selected_players(modeladmin, request, queryset):
    selected = list(queryset.order_by('last_name', 'first_name'))
    if len(selected) < 2:
        modeladmin.message_user(request, 'Select at least two players to merge.', level=messages.ERROR)
        return

    target = selected[0]
    if 'confirm_merge' in request.POST:
        try:
            target = next(player for player in selected if player.pk == int(request.POST.get('target_player_id', '')))
        except (TypeError, ValueError, StopIteration):
            modeladmin.message_user(request, 'Choose a valid player record to keep.', level=messages.ERROR)
            return HttpResponseRedirect(request.get_full_path())

    if 'confirm_merge' not in request.POST:
        return TemplateResponse(
            request,
            'admin/players/confirm_merge.html',
            {
                **modeladmin.admin_site.each_context(request),
                'opts': modeladmin.model._meta,
                'players': selected,
                'target': target,
                'action_checkbox_name': helpers.ACTION_CHECKBOX_NAME,
                'cancel_url': reverse('admin:players_player_changelist'),
            },
        )

    audit_ids = []
    for source in (player for player in selected if player.pk != target.pk):
        source_id = source.pk
        merge_players(target, source, merged_by=request.user)
        audit_ids.append(str(PlayerMergeAudit.objects.get(
            target_player_id=target.pk,
            source_player_id=source_id,
        ).pk))

    modeladmin.message_user(
        request,
        f'Merged {len(selected) - 1} duplicate player(s) into {target}. Audit ID(s): {", ".join(audit_ids)}.',
        level=messages.SUCCESS,
    )
    return HttpResponseRedirect(request.get_full_path())


@admin.register(Player)
class PlayerAdmin(ModelAdmin):
    list_display = ('last_name', 'first_name', 'jersey_number')
    search_fields = ('first_name', 'last_name')
    inlines = [RosterInline]
    actions = [find_duplicate_selected_players, merge_selected_players]


@admin.register(Roster)
class RosterAdmin(ModelAdmin):
    list_display = ('player', 'team', 'season', 'show_in_team_list')
    list_filter = ('season', 'team')


@admin.action(description='Undo selected player merge')
def undo_selected_player_merges(modeladmin, request, queryset):
    for audit in queryset:
        try:
            undo_player_merge(audit)
        except ValueError as error:
            modeladmin.message_user(request, f'{audit}: {error}', level=messages.ERROR)
            continue
        modeladmin.message_user(request, f'Undid merge: {audit}.', level=messages.SUCCESS)

@admin.register(PlayerRegistration)
class PlayerRegistrationAdmin(ModelAdmin):
    list_display = ('player', 'season', 'registered_at',)
    list_filter = ('season',)
    search_fields = ('player__first_name', 'player__last_name',)
    autocomplete_fields = ('player', 'season')
    readonly_fields = ('registered_at',)

    action_form = PlayerRegistrationActionForm
    actions = [
        'create_rosters_from_registrations',
    ]

    @admin.action(description="Add selected players to a team's roster")
    def create_rosters_from_registrations(self, request, queryset):
        team_id = request.POST.get('team')

        try:
            team = Team.objects.get(pk=team_id)
        except (Team.DoesNotExist, ValueError, TypeError):
            self.message_user(
                request,
                'Please select a team.',
                level=messages.ERROR,
            )
            return

        # Make sure all selected registrations belong to one season.
        season_ids = list(
            queryset.values_list('season_id', flat=True).distinct()
        )

        if len(season_ids) != 1:
            self.message_user(
                request,
                'Select registrations from exactly one season.',
                level=messages.ERROR,
            )
            return

        season_id = season_ids[0]

        player_ids = list(
            queryset.values_list('player_id', flat=True).distinct()
        )

        with transaction.atomic():
            # Avoid simultaneous assignments to the same team.
            Team.objects.select_for_update().get(pk=team.pk)

            # Find players who already have a general roster entry.
            existing_player_ids = set(
                Roster.objects.filter(
                    team=team,
                    season_id=season_id,
                    competition__isnull=True,
                    player_id__in=player_ids,
                ).values_list('player_id', flat=True)
            )

            rosters_to_create = [
                Roster(
                    player_id=player_id,
                    team=team,
                    season_id=season_id,
                    competition=None,
                    show_in_team_list=True,
                )
                for player_id in player_ids
                if player_id not in existing_player_ids
            ]

            Roster.objects.bulk_create(
                rosters_to_create,
                ignore_conflicts=True,
            )

        created_count = len(rosters_to_create)
        skipped_count = len(player_ids) - created_count

        self.message_user(
            request,
            f'Added {created_count} player(s) to {team}. '
            f'Skipped {skipped_count} player(s) already on that roster.',
            level=messages.SUCCESS,
        )

@admin.register(PlayerMergeAudit)
class PlayerMergeAuditAdmin(ModelAdmin):
    list_display = ('source_name', 'target_name', 'merged_at', 'merged_by', 'undone_at')
    list_filter = ('undone_at', 'merged_at')
    search_fields = ('source_name', 'target_name')
    readonly_fields = (
        'target_player', 'source_player_id', 'target_name', 'source_name',
        'before_state', 'after_state', 'merged_at', 'undone_at', 'merged_by',
    )
    actions = [undo_selected_player_merges]