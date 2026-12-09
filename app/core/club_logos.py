"""Other clubs, their teams and (optionally) their logos.

The logos show next to the team names in the live ticker, the broadcasts
and on the live screens. Without a logo the name stands alone, as before.

Which team belongs to which club:

1. our own teams: our club logo (header);
2. a known team: from nuLiga (the teams of our leagues, with nuLiga's club
   number - two clubs of the same name stay apart) or assigned by hand;
3. otherwise by name: "DJK Dipbach III" belongs to the club of a known
   "DJK Dipbach II", or to a club whose name it starts with.

Neither nuLiga nor Darthelfer has logos: they are uploaded by hand (light
mode and optionally a variant for dark mode). Managed by the portal admins
on the club logo page (Administration), below our own logo.
"""

import os
import re

from django.conf import settings
from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.core.exceptions import PermissionDenied
from django.http import Http404, HttpResponse
from django.shortcuts import redirect
from django.urls import reverse
from django.utils.translation import gettext as _
from django.views import View
from inertia import render as inertia_render

from app.core import branding
from app.core.models import AuditAction, Club, ClubTeam
from app.core.permissions import user_is_portal_admin
from app.core.services import log_action

KINDS = ("light", "dark")
HEIGHT = 256  # px; shown at 18-84 px

# "DJK Dipbach II" -> "DJK Dipbach"; "Oscheff Wildboars (Pokal)" -> "Oscheff Wildboars".
_TEAM_NO = re.compile(r"(?:\s+(?:[IVX]{1,4}|\d)\.?|\s*\([^)]*\))\s*$")


def club_name(team: str) -> str:
    name = " ".join(str(team or "").split())
    while True:
        shorter = _TEAM_NO.sub("", name).strip()
        if shorter == name or not shorter:
            return name
        name = shorter


def norm(name: str) -> str:
    return " ".join(re.sub(r"[^\w]+", " ", str(name or "").casefold()).split())


def _dir() -> str:
    path = os.path.join(settings.MEDIA_ROOT, "club_logos")
    os.makedirs(path, exist_ok=True)
    return path


def _path(pk: int, kind: str) -> str:
    return os.path.join(_dir(), f"{pk}-{kind}.png")


def urls(club: Club) -> dict:
    stamp = int(club.updated_at.timestamp()) if club.updated_at else 0
    return {
        kind: f"{reverse('club_logo_file', args=[club.pk, kind])}?v={stamp}"
        if getattr(club, kind)
        else ""
        for kind in KINDS
    }


def own_names() -> set[str]:
    """Our club's names (all teams, also the league names)."""
    from app.teams.models import Team

    names = set()
    for name, league in Team.objects.values_list("name", "league_name"):
        names |= {norm(club_name(name)), norm(club_name(league))}
    names.discard("")
    return names


class Logos:
    """Finds the club and logo of a team name (read once per page)."""

    def __init__(self):
        own = branding.logo_urls()
        self.own = own if own["light"] or own["dark"] else None
        self.own_names = own_names()
        clubs = list(Club.objects.all())
        self.logo = {c.pk: urls(c) for c in clubs if c.light or c.dark}
        self.team, self.stem = {}, {}
        for name, club_id in ClubTeam.objects.values_list("name", "club_id"):
            self.team[norm(name)] = club_id
            self.stem.setdefault(norm(club_name(name)), club_id)
        # The longest name wins: "SV Gast Nord" before "SV Gast".
        self.names = sorted(((norm(c.name), c.pk) for c in clubs), key=lambda c: -len(c[0]))

    def is_own(self, team: str) -> bool:
        return norm(club_name(team)) in self.own_names

    def club_of(self, team: str) -> int | None:
        name = norm(team)
        if not name:
            return None
        if name in self.team:
            return self.team[name]
        stem = norm(club_name(team))
        if stem in self.stem:
            return self.stem[stem]
        for club, pk in self.names:
            if club and (name == club or name.startswith(club + " ")):
                return pk
        return None

    def find(self, team: str, choice=None) -> dict | None:
        """The logo for ``team``; ``choice``: a club id or "none" (chosen by hand)."""
        if choice == "none":
            return None
        if choice not in (None, ""):
            try:
                return self.logo.get(int(choice))
            except (TypeError, ValueError):
                pass
        if self.own and self.is_own(team):
            return self.own
        return self.logo.get(self.club_of(team))


def _audit(user, club, what):
    log_action(
        AuditAction.CLUB_CHANGED,
        user=user,
        target=club,
        metadata={"club": club.name, "change": what},
    )


def assign(club: Club, team: str, user) -> ClubTeam:
    """Team -> club by hand (moves it from another club). Wins over nuLiga."""
    team = " ".join(team.split())[:120]
    row = next((t for t in ClubTeam.objects.all() if norm(t.name) == norm(team)), None)
    if row is None:
        row = ClubTeam.objects.create(club=club, name=team, manual=True)
    else:
        row.club, row.manual = club, True
        row.save(update_fields=["club", "manual"])
    _audit(user, club, f"assigned {team}")
    return row


def admin_data() -> dict:
    """The clubs with their teams and logos, and the opponents without a club."""
    from app.matchdays.models import Matchday, Season

    rows = [
        {
            "id": c.pk,
            "name": c.name,
            "nuliga": c.nuliga_id is not None,
            "logo": urls(c),
            "teams": [{"id": t.pk, "name": t.name, "manual": t.manual} for t in c.teams.all()],
        }
        for c in Club.objects.prefetch_related("teams")
    ]
    rows.sort(key=lambda r: r["name"].casefold())
    season = Season.default() or Season.objects.order_by("-name").first()
    opponents = Matchday.objects.filter(nuliga_removed=False)
    if season is not None:
        opponents = opponents.filter(season=season)
    logos = Logos()
    open_teams = [
        # The club's name as suggestion ("DJK Dipbach II" -> "DJK Dipbach").
        {"name": name, "club": club_name(name)}
        for name in sorted(
            {
                " ".join(o.split())
                for o in opponents.values_list("opponent", flat=True).distinct()
                if o and not logos.is_own(o) and logos.club_of(o) is None
            },
            key=str.casefold,
        )
    ]
    return {"clubs": rows, "openTeams": open_teams}


def may_edit(user) -> bool:
    return user_is_portal_admin(user)


def _remove_files(club: Club, kinds=KINDS) -> None:
    for kind in kinds:
        path = _path(club.pk, kind)
        if os.path.isfile(path):
            os.remove(path)


class ClubLogoFileView(View):
    """Public: the live screens (no account) show them too."""

    def get(self, request, pk, kind):
        if kind not in KINDS:
            raise Http404
        path = _path(pk, kind)
        if not os.path.isfile(path):
            raise Http404
        with open(path, "rb") as fh:
            response = HttpResponse(fh.read(), content_type="image/png")
        response["Cache-Control"] = "public, max-age=31536000, immutable"
        return response


class ClubsView(LoginRequiredMixin, View):
    """Administration -> Other clubs: clubs, their teams and logos."""

    def dispatch(self, request, *args, **kwargs):
        if request.user.is_authenticated and not may_edit(request.user):
            raise PermissionDenied
        return super().dispatch(request, *args, **kwargs)

    def get(self, request):
        return inertia_render(request, "Admin/Clubs", props=admin_data())

    def post(self, request):
        user = request.user
        action = request.POST.get("action", "")
        name = " ".join(request.POST.get("name", "").split())[:120]
        club = None
        if request.POST.get("club", "").isdigit():
            club = Club.objects.filter(pk=int(request.POST["club"])).first()
        if action == "sync":
            from app.matchdays import nuliga_clubs

            found = nuliga_clubs.sync_all()
            messages.success(request, _("Read from nuLiga: %(n)s new teams.") % {"n": found})
        elif action == "add_club":
            if not name:
                messages.error(request, _("Enter the name of the club."))
            else:
                club = Club.objects.create(name=name, updated_by=user)
                _audit(user, club, "added")
                if request.POST.get("team"):
                    assign(club, request.POST["team"], user)
                messages.success(request, _("Club added: %(name)s.") % {"name": name})
        elif club is None:
            raise PermissionDenied
        elif action == "assign" and name:
            assign(club, name, user)
            messages.success(
                request, _("%(team)s belongs to %(club)s.") % {"team": name, "club": club.name}
            )
        elif action == "unassign":
            team = ClubTeam.objects.filter(pk=request.POST.get("team"), club=club).first()
            if team is not None:
                _audit(user, club, f"unassigned {team.name}")
                # A team from nuLiga goes back to nuLiga's club with the next import.
                team.delete()
        elif action == "rename" and name and club.nuliga_id is None:
            club.name = name
            club.updated_by = user
            club.save()
            _audit(user, club, "renamed")
        elif action == "upload":
            kind = request.POST.get("kind")
            upload = request.FILES.get("logo")
            if kind not in KINDS or upload is None:
                raise PermissionDenied
            try:
                branding.save_png(upload.read(), _path(club.pk, kind), HEIGHT)
            except ValueError as exc:
                messages.error(request, str(exc))
            else:
                setattr(club, kind, True)
                club.updated_by = user
                club.save()
                _audit(user, club, f"uploaded {kind}")
                messages.success(request, _("Logo saved."))
        elif action == "remove" and request.POST.get("kind") in KINDS:
            kind = request.POST["kind"]
            _remove_files(club, [kind])
            setattr(club, kind, False)
            club.updated_by = user
            club.save()
            _audit(user, club, f"removed {kind}")
            messages.success(request, _("Logo removed."))
        elif action == "delete" and club.nuliga_id is None:
            _remove_files(club)
            _audit(user, club, "deleted")
            club.delete()
            messages.success(request, _("Club removed: %(name)s.") % {"name": club.name})
        return redirect("club_logos")
