"""Club logos of other clubs: shown next to their teams in the live ticker.

Optional: without a logo the name stands alone, as before. Neither nuLiga
nor Darthelfer has logos, so they are uploaded by hand (light mode, and
optionally a variant for dark mode). One logo stands for every team of the
club: "DJK Dipbach" for "DJK Dipbach II" too. Our own teams use the club
logo of the header.

Who may change them: admins and captains (they look after the teams and
the schedule) - the logos show on the TVs in the club house.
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
from app.core.models import AuditAction, ClubLogo
from app.core.permissions import user_is_admin, user_is_captain
from app.core.services import log_action

KINDS = ("light", "dark")
HEIGHT = 256  # px; shown at 24-64 px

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


def urls(logo: ClubLogo) -> dict:
    stamp = int(logo.updated_at.timestamp()) if logo.updated_at else 0
    return {
        kind: f"{reverse('club_logo_file', args=[logo.pk, kind])}?v={stamp}"
        if getattr(logo, kind)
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
    """Finds the logo for a team name (read once per page)."""

    def __init__(self):
        own = branding.logo_urls()
        self.own = own if own["light"] or own["dark"] else None
        self.own_names = own_names() if self.own else set()
        self.clubs = [
            (norm(logo.name), urls(logo))
            for logo in ClubLogo.objects.all()
            if logo.light or logo.dark
        ]
        # The longest name wins: "SV Gast Nord" before "SV Gast".
        self.clubs.sort(key=lambda c: -len(c[0]))

    def find(self, team: str) -> dict | None:
        name = norm(team)
        if not name:
            return None
        if self.own and norm(club_name(team)) in self.own_names:
            return self.own
        for club, logo in self.clubs:
            if name == club or name.startswith(club + " "):
                return logo
        return None


def suggested() -> list[str]:
    """The clubs we play against this season (from the schedule)."""
    from app.matchdays.models import Matchday, Season

    season = Season.default() or Season.objects.order_by("-name").first()
    rows = Matchday.objects.filter(nuliga_removed=False)
    if season is not None:
        rows = rows.filter(season=season)
    own = own_names()
    clubs = {}
    for opponent in rows.values_list("opponent", flat=True).distinct():
        name = club_name(opponent)
        if name and norm(name) not in own:
            clubs.setdefault(norm(name), name)
    return sorted(clubs.values(), key=str.casefold)


def may_edit(user) -> bool:
    return user_is_admin(user) or user_is_captain(user)


def _remove_files(logo: ClubLogo, kinds=KINDS) -> None:
    for kind in kinds:
        path = _path(logo.pk, kind)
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


class ClubLogosView(LoginRequiredMixin, View):
    """The list: our opponents of this season plus any club added by hand."""

    def dispatch(self, request, *args, **kwargs):
        if request.user.is_authenticated and not may_edit(request.user):
            raise PermissionDenied
        return super().dispatch(request, *args, **kwargs)

    def get(self, request):
        stored = {norm(logo.name): logo for logo in ClubLogo.objects.all()}
        rows = []
        for name in suggested():
            logo = stored.pop(norm(name), None)
            rows.append(self._row(name, logo, opponent=True))
        rows += [self._row(logo.name, logo, opponent=False) for logo in stored.values()]
        rows.sort(key=lambda r: r["name"].casefold())
        own = branding.logo_urls()
        return inertia_render(
            request,
            "ClubLogos",
            props={"clubs": rows, "own": own, "ownAdmin": reverse("club_logo_admin")},
        )

    @staticmethod
    def _row(name, logo, opponent):
        return {
            "name": logo.name if logo else name,
            "id": logo.pk if logo else None,
            "logo": urls(logo) if logo else {"light": "", "dark": ""},
            "opponent": opponent,
        }

    def post(self, request):
        action = request.POST.get("action", "")
        name = " ".join(request.POST.get("name", "").split())[:120]
        if not name:
            messages.error(request, _("Enter the name of the club."))
            return redirect("club_logos")
        logo = next(
            (x for x in ClubLogo.objects.all() if norm(x.name) == norm(name)),
            None,
        )
        if action == "add":
            if logo is None and norm(name) not in {norm(n) for n in suggested()}:
                logo = ClubLogo.objects.create(name=name, updated_by=request.user)
                self._audit(request, logo, "added")
            messages.success(request, _("Club added: %(name)s.") % {"name": name})
        elif action == "upload":
            kind = request.POST.get("kind")
            upload = request.FILES.get("logo")
            if kind not in KINDS or upload is None:
                raise PermissionDenied
            if logo is None:
                logo = ClubLogo.objects.create(name=name, updated_by=request.user)
            try:
                branding.save_png(upload.read(), _path(logo.pk, kind), HEIGHT)
            except ValueError as exc:
                messages.error(request, str(exc))
            else:
                setattr(logo, kind, True)
                logo.updated_by = request.user
                logo.save()
                self._audit(request, logo, f"uploaded {kind}")
                messages.success(request, _("Logo saved."))
        elif action == "remove" and logo is not None and request.POST.get("kind") in KINDS:
            kind = request.POST["kind"]
            _remove_files(logo, [kind])
            setattr(logo, kind, False)
            logo.updated_by = request.user
            logo.save()
            self._audit(request, logo, f"removed {kind}")
            messages.success(request, _("Logo removed."))
        elif action == "delete" and logo is not None:
            _remove_files(logo)
            self._audit(request, logo, "deleted")
            logo.delete()
            messages.success(request, _("Club removed: %(name)s.") % {"name": name})
        return redirect("club_logos")

    @staticmethod
    def _audit(request, logo, what):
        log_action(
            AuditAction.CLUB_LOGO_CHANGED,
            user=request.user,
            target=logo,
            metadata={"club": logo.name, "change": what},
        )
