"""Live screens: approve a screen for the live view, list and sign them out.

See ``app.core.live_screens`` for how it works.
"""

from django.conf import settings
from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse
from django.utils import timezone
from django.utils.translation import gettext as _
from django.views import View
from inertia import render as inertia_render

from app.core import live_broadcasts, live_screens
from app.core.models import LiveBroadcast, LiveScreen


def pairing_page(request):
    """A screen without a pass: the code (and QR code) to approve it."""
    from app.accounts.qr import _qr_png_data_uri

    try:
        pairing, secret = live_screens.start_pairing(request.COOKIES.get(live_screens.PAIR_COOKIE))
    except live_screens.TooManyWaiting:
        pairing, secret = None, None
    props = {
        "code": live_screens.format_code(pairing.code) if pairing else "",
        "qr": "",
        "approveUrl": "",
        "expiresAt": timezone.localtime(pairing.expires_at).isoformat() if pairing else "",
        "statusUrl": reverse("live_pair_status"),
        "loginUrl": f"{reverse(settings.LOGIN_URL)}?next={reverse('live_ticker')}",
        "busy": pairing is None,
    }
    if pairing is not None:
        url = request.build_absolute_uri(reverse("live_pair_approve", args=[pairing.code]))
        props["qr"] = _qr_png_data_uri(url)
        props["approveUrl"] = url
    response = inertia_render(request, "LivePair", props=props)
    if secret:
        live_screens.set_pair_cookie(response, secret)
    return response


class LivePairStatusView(View):
    """Asked every few seconds by a waiting screen: approved yet?"""

    def get(self, request):
        state, token = live_screens.collect_pass(request.COOKIES.get(live_screens.PAIR_COOKIE))
        response = JsonResponse({"state": state})
        response["Cache-Control"] = "no-store"
        if token:
            live_screens.set_pass_cookie(response, token)
            response.delete_cookie(live_screens.PAIR_COOKIE)
        return response


class LivePairApproveView(LoginRequiredMixin, View):
    """The page the QR code leads to: compare the code, name the screen, approve.

    Every signed-in member may approve a screen.
    """

    def get(self, request, code):
        pairing = live_screens.waiting_pairing(code)
        return inertia_render(
            request,
            "LivePairApprove",
            props={
                "code": live_screens.format_code(live_screens.normalize_code(code)),
                "valid": pairing is not None,
                "postUrl": reverse("live_pair_approve", args=[code]),
                "screensUrl": reverse("live_screens"),
                "days": live_screens.VALID_DAYS,
            },
        )

    def post(self, request, code):
        pairing = live_screens.waiting_pairing(code)
        if pairing is None:
            messages.error(
                request,
                _("The code has expired or was used already. Scan the new code on the screen."),
            )
            return redirect("live_pair_approve", code=code)
        name = (request.POST.get("name") or "").strip() or _("Live screen")
        live_screens.approve(pairing, request.user, name)
        messages.success(request, _("Approved: the screen shows the live view in a few seconds."))
        return redirect("live_screens")


class LiveScreensView(LoginRequiredMixin, View):
    """Every approved live screen; every member may sign one out."""

    def get(self, request):
        from app.teams.services import person_label

        now = timezone.now()
        screens = [
            s
            for s in LiveScreen.objects.filter(revoked_at__isnull=True).select_related(
                "approved_by__player_link"
            )
            if live_screens.is_active(s, now)
        ]
        return inertia_render(
            request,
            "LiveScreens",
            props={
                "screens": [
                    {
                        "id": s.pk,
                        "name": s.name,
                        "approvedBy": person_label(s.approved_by),
                        "createdAt": timezone.localtime(s.created_at).isoformat(),
                        "lastSeenAt": (
                            timezone.localtime(s.last_seen_at).isoformat() if s.last_seen_at else ""
                        ),
                        "connected": bool(s.token_hash),
                        "revokeUrl": reverse("live_screen_revoke", args=[s.pk]),
                    }
                    for s in screens
                ],
                "liveUrl": request.build_absolute_uri(reverse("live_ticker")),
                "days": live_screens.VALID_DAYS,
            },
        )


class LiveScreenRevokeView(LoginRequiredMixin, View):
    """POST: sign a live screen out - its pass stops working at once."""

    def post(self, request, pk):
        screen = get_object_or_404(LiveScreen, pk=pk, revoked_at__isnull=True)
        live_screens.revoke(screen, request.user)
        messages.success(request, _("Signed out: %(name)s.") % {"name": screen.name})
        return redirect("live_screens")


class LiveBroadcastPreviewView(LoginRequiredMixin, View):
    """GET ?url=...: what a Darthelfer link shows, before it is broadcast."""

    def get(self, request):
        try:
            answer = {"ok": True, **live_broadcasts.preview(request.GET.get("url", ""))}
        except live_broadcasts.BroadcastError as exc:
            answer = {"ok": False, "error": str(exc)}
        return JsonResponse(answer)


class LiveBroadcastMatchesView(LoginRequiredMixin, View):
    """GET: the team matches at Darthelfer running now or still to come today."""

    def get(self, request):
        try:
            answer = {"ok": True, "matches": live_broadcasts.matches()}
        except live_broadcasts.BroadcastError as exc:
            answer = {"ok": False, "error": str(exc), "matches": []}
        return JsonResponse(answer)


class LiveBroadcastStartView(LoginRequiredMixin, View):
    """POST: show a Darthelfer match in the live ticker. Every member may."""

    def post(self, request):
        try:
            from app.core.club_logos import may_edit

            broadcast = live_broadcasts.start(
                request.POST.get("url", ""),
                request.POST.get("side", ""),
                request.user,
                logos={
                    "home": request.POST.get("home_logo"),
                    "guest": request.POST.get("guest_logo"),
                },
                # Only portal admins change which club a team belongs to.
                remember=bool(request.POST.get("remember")) and may_edit(request.user),
            )
        except live_broadcasts.BroadcastError as exc:
            messages.error(request, str(exc))
        else:
            messages.success(
                request, _("Live broadcast started: %(match)s.") % {"match": str(broadcast)}
            )
        return redirect("live_ticker")


class LiveBroadcastStopView(LoginRequiredMixin, View):
    """POST: end a live broadcast - everywhere, the live screens too."""

    def post(self, request, pk):
        broadcast = get_object_or_404(LiveBroadcast, pk=pk, stopped_at__isnull=True)
        live_broadcasts.stop(broadcast, request.user)
        messages.success(
            request, _("Live broadcast stopped: %(match)s.") % {"match": str(broadcast)}
        )
        return redirect("live_ticker")


class LiveBroadcastStatsView(LoginRequiredMixin, View):
    """JSON: the statistics of a broadcast or one of its games, read from
    Darthelfer on request (nothing is stored) - as for a matchday."""

    def get(self, request, pk, entity=None):
        from app.core.views import stats_answer

        return stats_answer(get_object_or_404(LiveBroadcast, pk=pk), entity)


class CheatSheetView(LoginRequiredMixin, View):
    """Cheat sheet (captains, admins, the system account): who is assigned
    to the boards in today's matchdays, also when only one team has
    assigned its players (see ``app.matchdays.cheat_sheet``). Captains see
    their team, admins (any area) and the system account every team."""

    def get(self, request):
        from django.core.exceptions import PermissionDenied

        from app.core.club_logos import Logos
        from app.core.permissions import user_is_admin, user_is_captain
        from app.matchdays import cheat_sheet, darthelfer, derby
        from app.matchdays.models import Matchday, Season

        user = request.user
        admin = user_is_admin(user)
        if not (admin or user_is_captain(user)):
            raise PermissionDenied
        today = timezone.localdate()
        rows = Matchday.objects.filter(date__gte=today, nuliga_removed=False).select_related("team")
        if not admin:
            rows = rows.filter(team_id=user.team_id) if user.team_id else rows.none()
        rows = list(rows.order_by("date", "start_time", "team__name"))
        season = Season.default() or Season.objects.order_by("-name").first()
        names = derby.team_names(season)
        todays = [m for m in rows if m.date == today]
        if admin:
            # A derby once (the home half), as on the live ticker.
            todays, _partner = derby.fold(todays, names)
        logos = Logos()
        linked = darthelfer.enabled()

        def item(m):
            return {
                "id": m.pk,
                "team": m.team.label,
                "opponent": m.opponent,
                "time": m.start_time.strftime("%H:%M") if m.start_time else "",
                "home": m.venue == "home",
                "linked": bool(m.darthelfer_id),
                "url": darthelfer.PUBLIC_URL.format(id=m.darthelfer_id) if m.darthelfer_id else "",
                "teamLogo": logos.find(m.team.label),
                "opponentLogo": logos.find(m.opponent),
                "sheet": cheat_sheet.lineup(m, names) if linked else None,
            }

        later = [m for m in rows if m.date > today]
        upcoming = None
        if not todays and later:
            m = later[0]
            upcoming = {
                "date": m.date.isoformat(),
                "time": m.start_time.strftime("%H:%M") if m.start_time else "",
                "team": m.team.label,
                "opponent": m.opponent,
            }
        return inertia_render(
            request,
            "CheatSheet",
            props={
                "matchdays": [item(m) for m in todays],
                "upcoming": upcoming,
                "now": timezone.localtime().isoformat(),
            },
        )
