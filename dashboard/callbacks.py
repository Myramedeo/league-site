from teams.models import Season
from games.models import Game

from .queries import (
    get_active_season,
    get_active_competition,
    get_player_statistics,
    get_team_statistics,
    get_competition_statistics,
    get_game_statistics,
    get_recent_registrations,
)


def dashboard_callback(request, context):
    season = get_active_season(
        request.GET.get("season")
    )

    context["seasons"] = Season.objects.all()
    context["active_season"] = season

    if season is None:
        context["has_season"] = False
        return context

    games = Game.objects.filter(season=season)
    calendar_events = []

    for game in games:
        calendar_events.append({
            "title": f"{game.home_team} @ {game.away_team}",
            "start": game.date.isoformat(),
            # "url": game.get_absolute_url(),
        })

    context["calendar_events"] = calendar_events

    context.update({
        "has_season": True,
        "active_competition": get_active_competition(season),
        "player_stats": get_player_statistics(season),
        "team_stats": get_team_statistics(season),
        "game_stats": get_game_statistics(season),
        "competitions": get_competition_statistics(season),
        "recent_registrations": get_recent_registrations(season),
    })

    return context