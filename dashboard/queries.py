
from django.db.models import Count, Q, F
from django.utils import timezone

from teams.models import Season, Team, Competition
from players.models import PlayerRegistration, Roster
from games.models import Game


COMPLETED_STATUSES = ["F", "W", "L", "T", "FFT"]


def get_active_season(season_id=None):
    seasons = Season.objects.all()

    if season_id:
        selected = seasons.filter(pk=season_id).first()

        if selected:
            return selected

    return seasons.order_by("-year").first()


def get_active_competition(season):
    if not season:
        return None

    return (
        season.competitions
        .order_by(
            F("source_order").desc(nulls_last=True),
            "-pk",
        )
        .first()
    )


def get_player_statistics(season):
    registrations = PlayerRegistration.objects.filter(
        season=season
    )

    rosters = Roster.objects.filter(season=season)

    registered = registrations.values(
        "player_id"
    ).distinct()

    rostered = rosters.values(
        "player_id"
    ).distinct()

    return {
        "registered_players": registered.count(),

        "rostered_players": rostered.count(),

        "unassigned_players": (
            registrations
            .exclude(player_id__in=rostered)
            .values("player_id")
            .distinct()
            .count()
        ),

        "primary_assignments": rosters.filter(
            show_in_team_list=True
        ).count(),

        "substitute_assignments": rosters.filter(
            show_in_team_list=False
        ).count(),
    }


def get_team_statistics(season):
    rosters = Roster.objects.filter(season=season)

    return {
        "total_teams": rosters.values(
            "team_id"
        ).distinct().count(),

        "teams": (
            rosters
            .values("team_id", "team__name")
            .annotate(
                primary_players=Count(
                    "player",
                    filter=Q(show_in_team_list=True),
                    distinct=True,
                ),
                substitutes=Count(
                    "player",
                    filter=Q(show_in_team_list=False),
                    distinct=True,
                ),
            )
            .order_by("team__name")
        ),
    }

def get_competition_statistics(season):
    excluded_statuses = ["CAN", "PPD"]

    return (
        Competition.objects
        .filter(season=season)
        .annotate(
            total_games=Count(
                "games",
                filter=~Q(games__status__in=excluded_statuses),
            ),
            completed_games=Count(
                "games",
                filter=Q(games__status__in=COMPLETED_STATUSES),
            ),
        )
        .order_by("source_order", "name")
    )

def get_game_statistics(season):
    games = Game.objects.filter(season=season)

    completed = games.filter(status__in=COMPLETED_STATUSES)
    upcoming = games.filter(
        status="TBP",
        date__gte=timezone.localdate(),
    )

    return {
        "total_games": games.count(),
        "completed_games": completed.count(),
        "upcoming_games_count": upcoming.count(),
        "remaining_games": games.exclude(
            status__in=COMPLETED_STATUSES
        ).exclude(
            status__in=["CAN", "PPD", "SPD"]
        ).count(),
        "upcoming_games": (
            upcoming
            .select_related("home_team", "away_team", "competition")
            .order_by("date", "scheduled_time")[:10]
        ),
        "missing_results": (
            completed.filter(result__isnull=True)
            .select_related("home_team", "away_team")
        ),
    }


def get_recent_registrations(season, limit=5):
    return (
        PlayerRegistration.objects
        .filter(season=season)
        .select_related("player")
        .order_by("-registered_at")[:limit]
    )
