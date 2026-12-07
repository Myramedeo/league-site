from .queries import (
    get_active_season,
    get_active_competition,
    get_player_statistics,
    get_team_statistics,
    get_game_statistics,
    get_recent_registrations,
)


def dashboard_callback(request, context):
    season = get_active_season()

    context["active_season"] = season

    if season is None:
        context["has_season"] = False
        return context

    context.update({
        "has_season": True,
        "active_competition": get_active_competition(season),
        "player_stats": get_player_statistics(season),
        "team_stats": get_team_statistics(season),
        "game_stats": get_game_statistics(season),
        "recent_registrations": get_recent_registrations(season),
    })

    return context