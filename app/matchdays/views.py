"""Matchday views — admin + captain scoping, delete guard (B2)."""

from typing import ClassVar

from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.db import transaction
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse, reverse_lazy
from django.utils import timezone
from django.utils.translation import gettext_lazy as _
from django.views import View
from django.views.generic import CreateView, DetailView, UpdateView
from inertia import render as inertia_render

from app.core.inertia_utils import InertiaFormMixin
from app.core.models import AuditAction
from app.core.pagination import PAGE_SIZE
from app.core.permissions import (
    assert_admin_or_captain,
    user_can_manage_team,
    user_is_penalty_admin,
)
from app.core.services import log_action
from app.core.utils import numeric_pk
from app.matchdays.forms import MatchdayForm
from app.matchdays.models import Matchday, MatchdayPlayer
from app.matchdays.services import season_for_request
from app.penalties.models import Penalty
from app.players.avatars import avatar_url
from app.players.models import Player
from app.teams.services import teams_for_season


def _eligible_participants(matchday, season):
    """Active roster a matchday's participants may be picked from.

    Eligibility follows the MATCHDAY's season (or the active season when the
    matchday has none): only ACTIVE players assigned to the matchday's team in
    that season — the roster the "Add players" editor offers.
    """
    roster_season = matchday.season or season
    return (
        Player.objects.in_team(matchday.team_id, roster_season).filter(active=True).order_by("name")
    )


class MatchdayListView(LoginRequiredMixin, View):
    """Admin + Captain: matchdays of the active season with a team selector.

    READ is open for every team (view-only decision for foreign teams): the
    dropdown lists all season teams and defaults to the OWN team of the
    account ("All teams" for accounts without a team). ``?team=<pk>`` picks
    one team, an explicit empty ``?team=`` selects "All teams". WRITE actions
    stay own-team — see the detail/update/participant views.

    Columns are sortable via ``?sort=date|venue|opponent|team&dir=asc|desc``
    (default: date ascending — oldest entries first).
    """

    paginate_by = PAGE_SIZE
    sort_fields: ClassVar[dict[str, str]] = {
        "date": "date",
        "venue": "venue",
        "opponent": "opponent",
        "team": "team__name",
    }

    def get(self, request):
        assert_admin_or_captain(request.user)
        season = season_for_request(request)
        queryset = Matchday.objects.select_related("team")
        if season is not None:
            queryset = queryset.filter(season=season)

        # Team selector for Admin AND Captain (mirrors the financial
        # overview): READ of every team is open, WRITE stays own-team. The
        # DEFAULT selection is the own team of the account — an explicit
        # ``?team=`` (empty value = "All teams") opts out of that default.
        teams = list(teams_for_season(season).order_by("name"))
        selected_team = None
        team_param = request.GET.get("team")
        if team_param:
            selected_team = get_object_or_404(teams_for_season(season), pk=numeric_pk(team_param))
            queryset = queryset.filter(team=selected_team)
        elif team_param is None:
            own_team = next((entry for entry in teams if entry.pk == request.user.team_id), None)
            if own_team is not None:
                selected_team = own_team
                queryset = queryset.filter(team=own_team)

        sort = request.GET.get("sort", "date")
        if sort not in self.sort_fields:
            sort = "date"
        # Default ASC — oldest matchdays first; only an explicit ?dir=desc flips it.
        direction = "desc" if request.GET.get("dir") == "desc" else "asc"
        prefix = "" if direction == "asc" else "-"
        queryset = queryset.order_by(f"{prefix}{self.sort_fields[sort]}", f"{prefix}created_at")

        page = Paginator(queryset, self.paginate_by).get_page(request.GET.get("page"))

        # Next direction per column: the active column toggles, a new column
        # starts with ascending order.
        sort_next = {
            key: ("desc" if key == sort and direction == "asc" else "asc")
            for key in self.sort_fields
        }
        query = request.GET.copy()
        query.pop("page", None)
        context = {
            "page_obj": page,
            "teams": teams,
            "selected_team": selected_team,
            "sort": sort,
            "dir": direction,
            "sort_next": sort_next,
            "querystring": query.urlencode(),
        }
        today = timezone.localdate()
        props = {
            "rows": [
                {
                    "id": m.pk,
                    "label": m.display_label,
                    "date": m.date.isoformat(),
                    "team": m.team.label,
                    "opponent": m.opponent,
                    "venue": m.get_venue_display(),
                    "time": m.start_time.strftime("%H:%M") if m.start_time else "",
                    "location": m.location,
                    "nuliga": bool(m.nuliga_uid),
                    "nuligaRemoved": m.nuliga_removed,
                    "nuligaManual": bool(m.nuliga_uid) and m.nuliga_manual,
                    "isToday": m.date == today,
                    "isPast": m.date < today,
                    "canManage": user_can_manage_team(request.user, m.team),
                }
                for m in page.object_list
            ],
            "teams": [{"id": t.pk, "name": t.label} for t in teams],
            "teamId": selected_team.pk if selected_team else None,
            "allTeams": request.GET.get("team") == "",
            "sort": sort,
            "dir": direction,
            "page": page.number,
            "pages": page.paginator.num_pages,
            "total": page.paginator.count,
            "season": season.name if season else "",
            "canCreate": user_is_penalty_admin(request.user) or request.user.team_id is not None,
            "nuliga": _nuliga_info(request.user, season),
            "calendars": _calendars(request, season),
        }
        return inertia_render(request, "Penalty/Matchdays", props=props, template_data=context)


def _calendars(request, season):
    from app.matchdays.calendar import calendar_links

    user = request.user
    own = {user.team_id} if user.team_id else set()
    return calendar_links(request, teams_for_season(season).order_by("name"), own)


def _nuliga_links(user, season):
    """nuLiga team pages of the season this account may import."""
    from app.matchdays.models import NuligaLink

    if season is None:
        return []
    links = NuligaLink.objects.filter(season=season).select_related("team", "season")
    return [link for link in links if user_can_manage_team(user, link.team)]


def _nuliga_info(user, season):
    from app.matchdays.nuliga import max_retries

    links = _nuliga_links(user, season)
    if not links:
        return None
    return {
        "syncUrl": reverse("matchdays:nuliga_sync"),
        "teams": [
            {
                "name": link.team.name,
                "lastSync": timezone.localtime(link.last_sync_at).isoformat()
                if link.last_sync_at
                else None,
                "error": link.last_error,
                # Retried until NULIGA_MAX_RETRIES, then the system admin knows.
                "retrying": 0 < link.failures < max_retries(),
                "gaveUp": link.failures >= max_retries(),
            }
            for link in links
        ],
    }


class NuligaSyncView(LoginRequiredMixin, View):
    """POST: import the nuLiga schedule now (admins: every team, captains: their team)."""

    def post(self, request):
        from app.matchdays.nuliga import NuligaError, remember_report, report, sync_link

        assert_admin_or_captain(request.user)
        links = _nuliga_links(request.user, season_for_request(request))
        if not links:
            raise PermissionDenied
        reports = []
        for link in links:
            try:
                result = sync_link(link, actor=request.user)
            except NuligaError as exc:
                reports.append(report(link, error=str(exc)))
                continue
            reports.append(report(link, result))
        remember_report(request, reports)
        from app.matchdays.darthelfer import link_now

        link_now()
        return redirect("schedule")


def _matchday_groups():
    """The matchday form in sections: who, when and where, notes."""
    return [
        {"title": str(_("Fixture")), "rows": [["team", "season"], ["opponent", "venue"]]},
        {"title": str(_("Date and venue")), "rows": [["date", "start_time"], ["location"]]},
        {"title": "Darthelfer", "rows": [["darthelfer_url"], ["darthelfer_side"]]},
        {"title": str(_("More")), "rows": [["description"], ["nuliga_manual"]]},
    ]


class MatchdayCreateView(LoginRequiredMixin, InertiaFormMixin, CreateView):
    model = Matchday
    form_class = MatchdayForm
    success_url = reverse_lazy("schedule")

    def dispatch(self, request, *args, **kwargs):
        assert_admin_or_captain(request.user)
        return super().dispatch(request, *args, **kwargs)

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs["user"] = self.request.user
        kwargs["season"] = season_for_request(self.request)
        return kwargs

    def form_page_props(self, form):
        return {
            "title": str(_("New matchday")),
            "subtitle": str(_("Add the players afterwards on the matchday page.")),
            "submitLabel": str(_("Create matchday")),
            "cancelUrl": reverse("schedule"),
            "groups": _matchday_groups(),
        }

    def get_initial(self):
        return {**super().get_initial(), "date": timezone.localdate()}

    def get_success_url(self):
        return reverse("matchdays:matchday_detail", args=[self.object.pk])

    def form_valid(self, form):
        form.instance.created_by = self.request.user
        response = super().form_valid(form)
        log_action(
            AuditAction.MATCHDAY_CREATED,
            user=self.request.user,
            target=self.object,
            metadata={"matchday": self.object.display_label},
        )
        messages.success(self.request, _("Matchday created."))
        return response


class MatchdayUpdateView(LoginRequiredMixin, InertiaFormMixin, UpdateView):
    model = Matchday
    form_class = MatchdayForm
    success_url = reverse_lazy("schedule")

    def dispatch(self, request, *args, **kwargs):
        assert_admin_or_captain(request.user)
        return super().dispatch(request, *args, **kwargs)

    def get_object(self, queryset=None):
        matchday = super().get_object(queryset)
        if not user_can_manage_team(self.request.user, matchday.team):
            raise PermissionDenied
        return matchday

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs["user"] = self.request.user
        kwargs["season"] = season_for_request(self.request)
        return kwargs

    def form_page_props(self, form):
        return {
            "title": str(_("Edit matchday")),
            "subtitle": self.object.display_label,
            "badge": self.object.team.label,
            "submitLabel": str(_("Save changes")),
            "cancelUrl": reverse("matchdays:matchday_detail", args=[self.object.pk]),
            "deleteUrl": reverse("matchdays:matchday_delete", args=[self.object.pk]),
            "deleteLabel": str(_("Delete matchday")),
            "deleteConfirm": str(
                _("Delete this matchday? Matchdays with penalties cannot be deleted.")
            ),
            "groups": _matchday_groups(),
            **self._nuliga_props(),
        }

    def _nuliga_props(self):
        md = self.object
        if not md.nuliga_uid:
            return {}
        if md.nuliga_removed:
            note = _("No longer in the nuLiga schedule - delete it if it is cancelled.")
        elif md.nuliga_manual:
            note = _(
                "Managed by hand: nuLiga no longer changes this matchday; the captain "
                "is told when nuLiga changes something. Untick to follow nuLiga again."
            )
        else:
            note = _(
                "Comes from nuLiga and follows it every day. For a different agreement "
                'with the opponent (time, day), tick "manage by hand".'
            )
        return {
            "notice": str(note),
            "deleteConfirm": str(
                _(
                    "Delete this matchday? It is not imported from nuLiga again. "
                    "Matchdays with penalties cannot be deleted."
                )
            ),
        }

    def get_success_url(self):
        return reverse("matchdays:matchday_detail", args=[self.object.pk])

    def form_valid(self, form):
        from app.core.services import form_changes

        changes = form_changes(form)
        response = super().form_valid(form)
        log_action(
            AuditAction.MATCHDAY_UPDATED,
            user=self.request.user,
            target=self.object,
            metadata={"matchday": self.object.display_label, "changes": changes},
        )
        messages.success(self.request, _("Matchday updated."))
        return response


class MatchdayDetailView(LoginRequiredMixin, DetailView):
    model = Matchday
    context_object_name = "matchday"

    def dispatch(self, request, *args, **kwargs):
        assert_admin_or_captain(request.user)
        return super().dispatch(request, *args, **kwargs)

    def get_object(self, queryset=None):
        # READ: Admins and Captains may VIEW every matchday (view-only for
        # foreign teams). WRITE stays own-team — the template hides those
        # controls behind ``can_manage`` and the POST views raise 403.
        return super().get_object(queryset)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        participants = list(
            self.object.participants.select_related("player").order_by("player__name")
        )
        context["participants"] = participants
        # WRITE gate for "Add penalty" / "Edit" / "Add players" / penalty edit.
        context["can_manage"] = user_can_manage_team(self.request.user, self.object.team)
        # Roster for the inline "Add players" editor on this page.
        context["eligible_players"] = _eligible_participants(
            self.object, season_for_request(self.request)
        )
        context["participant_ids"] = [p.player_id for p in participants]
        context["penalties"] = self.object.penalties.select_related(
            "player", "catalog_item"
        ).order_by("-created_at")
        return context

    def render_to_response(self, context, **response_kwargs):
        md = self.object
        can_manage = context["can_manage"]
        today = timezone.localdate()
        props = {
            "matchday": {
                "id": md.pk,
                "label": md.display_label,
                "date": md.date.isoformat(),
                "team": md.team.label,
                "season": md.season.name if md.season else "",
                "opponent": md.opponent,
                "venue": md.get_venue_display(),
                "time": md.start_time.strftime("%H:%M") if md.start_time else "",
                "location": md.location,
                "nuligaRemoved": md.nuliga_removed,
                "nuligaManual": bool(md.nuliga_uid) and md.nuliga_manual,
                "description": md.description,
                "isToday": md.date == today,
                "cup": md.team.is_cup,
            },
            "canManage": can_manage,
            "participants": [
                {"id": p.player_id, "name": p.player.name, "avatar": avatar_url(p.player)}
                for p in context["participants"]
            ],
            "eligible": (
                [
                    {"id": p.pk, "name": p.name, "avatar": avatar_url(p)}
                    for p in context["eligible_players"]
                ]
                if can_manage
                else []
            ),
            "penalties": [
                {
                    "id": pen.pk,
                    "when": timezone.localtime(pen.created_at).isoformat(),
                    "player": pen.player.name,
                    "playerAvatar": avatar_url(pen.player),
                    "description": pen.display_description,
                    "amount": float(pen.amount_eur),
                    "group": bool(pen.group_id),
                    "manual": not pen.catalog_item or pen.catalog_item.type == "MANUAL",
                }
                for pen in context["penalties"]
            ],
            "total": float(sum(pen.amount_eur for pen in context["penalties"])),
        }
        return inertia_render(
            self.request, "Penalty/MatchdayDetail", props=props, template_data=context
        )


class MatchdayParticipantsView(LoginRequiredMixin, View):
    """POST-only: replace the participants of ONE matchday from the detail page.

    This is the ONLY place where participants are assigned (the create/edit
    form has no participant picker anymore). Same guards as every other
    matchday write action (admin or captain of the matchday's team): only
    ACTIVE players of the matchday's team/season, at least one selected.
    """

    def post(self, request, pk):
        assert_admin_or_captain(request.user)
        # A cup team plays without participants and penalties.
        matchday = get_object_or_404(Matchday, pk=pk, team__is_cup=False)
        if not user_can_manage_team(request.user, matchday.team):
            raise PermissionDenied

        season = season_for_request(request)
        eligible = _eligible_participants(matchday, season)
        valid_pks = set(eligible.values_list("pk", flat=True))
        try:
            requested_pks = {int(value) for value in request.POST.getlist("participants")}
        except (TypeError, ValueError):
            requested_pks = set()

        if not requested_pks or not requested_pks <= valid_pks:
            # Empty selection OR a forged foreign/season-mismatched player.
            messages.error(request, _("Select at least one participant."))
            return redirect("matchdays:matchday_detail", pk=matchday.pk)

        with transaction.atomic():
            matchday.participants.all().delete()
            matchday.participants.bulk_create(
                [MatchdayPlayer(matchday=matchday, player_id=pk) for pk in requested_pks]
            )
        log_action(
            AuditAction.MATCHDAY_UPDATED,
            user=request.user,
            target=matchday,
            metadata={"participants": len(requested_pks)},
        )
        messages.success(request, _("Participants saved."))
        return redirect("matchdays:matchday_detail", pk=matchday.pk)


class MatchdayDeleteView(LoginRequiredMixin, View):
    """Hard delete blocked when ANY penalty rows exist — incl. soft-deleted (B2)."""

    def get_object(self):
        return get_object_or_404(Matchday, pk=self.kwargs["pk"])

    def dispatch(self, request, *args, **kwargs):
        assert_admin_or_captain(request.user)
        return super().dispatch(request, *args, **kwargs)

    def _check_permission(self, matchday):
        if not user_can_manage_team(self.request.user, matchday.team):
            raise PermissionDenied

    def get(self, request, pk):
        matchday = self.get_object()
        self._check_permission(matchday)
        return redirect("matchdays:matchday_update", pk=matchday.pk)

    def post(self, request, pk):
        matchday = self.get_object()
        self._check_permission(matchday)
        label = matchday.display_label
        has_penalties = Penalty.all_objects().filter(matchday=matchday).exists()
        if has_penalties:
            messages.error(
                request,
                _(
                    "This matchday cannot be deleted because it already has penalties "
                    "(including deleted ones). Delete the penalties first."
                ),
            )
            return redirect("matchdays:matchday_detail", pk=matchday.pk)
        log_action(
            AuditAction.MATCHDAY_DELETED,
            user=request.user,
            target=matchday,
            metadata={"matchday": label},
        )
        if matchday.nuliga_uid and not matchday.nuliga_removed:
            # Deleted on purpose: the import must not bring it back.
            from app.matchdays.models import NuligaLink

            link = NuligaLink.objects.filter(team=matchday.team, season=matchday.season).first()
            if link is not None and matchday.nuliga_uid not in link.ignored_uids:
                link.ignored_uids = [*link.ignored_uids, matchday.nuliga_uid]
                link.save(update_fields=["ignored_uids"])
        matchday.delete()
        messages.success(request, _("Matchday deleted."))
        return redirect("schedule")
