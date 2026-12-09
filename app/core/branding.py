"""Club logo (light + dark variant) shown in the app header.

Files live in ``MEDIA_ROOT/branding`` (data volume). Admins upload them under
Administration -> Club logo; the Elo import takes them over from an Elo
backup ZIP (``uploads/club_logo_*.png``).
"""

import io
import os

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

from app.core.permissions import user_is_portal_admin

KINDS = ("light", "dark")
MAX_BYTES = 5 * 1024 * 1024


def _dir() -> str:
    path = os.path.join(settings.MEDIA_ROOT, "branding")
    os.makedirs(path, exist_ok=True)
    return path


def _path(kind: str) -> str:
    return os.path.join(_dir(), f"logo-{kind}.png")


def logo_urls() -> dict:
    out = {}
    for kind in KINDS:
        path = _path(kind)
        out[kind] = (
            f"{reverse('club_logo', args=[kind])}?v={int(os.path.getmtime(path))}"
            if os.path.isfile(path)
            else ""
        )
    return out


# ------------------------------------------------------------------ mails
MAIL_SIZE = 192  # px; shown at 56 px, sharp on high-density screens


def _mail_path() -> str:
    return os.path.join(_dir(), "logo-mail.png")


def _render_mail_logo(src: str, dst: str, light: bool) -> None:
    """The logo for the navy mail header, as ONE finished picture.

    Mail apps recolour backgrounds and text in dark mode (Gmail on the
    iPhone turns a white circle grey) but never touch pictures. The
    light-theme logo gets its white circle baked in; a logo made for dark
    backgrounds (light lines) sits directly on the navy band - no circle.
    """
    from PIL import Image, ImageDraw

    scale = 4  # draw large, then scale down: smooth edges
    size = MAIL_SIZE * scale
    canvas = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    if light:
        ImageDraw.Draw(canvas).ellipse((0, 0, size - 1, size - 1), fill=(255, 255, 255, 255))
    logo = Image.open(src).convert("RGBA")
    bbox = logo.getbbox()  # drop the empty margin around the artwork
    if bbox:
        logo = logo.crop(bbox)
    box = int(size * (0.78 if light else 0.98))
    logo.thumbnail((box, box), Image.LANCZOS)
    canvas.alpha_composite(logo, ((size - logo.width) // 2, (size - logo.height) // 2))
    canvas.resize((MAIL_SIZE, MAIL_SIZE), Image.LANCZOS).save(dst, "PNG", optimize=True)


def mail_logo_path() -> str | None:
    """The mail logo, made (again) from the uploaded logo when needed."""
    light = os.path.isfile(_path("light"))
    src = _path("light") if light else _path("dark")
    if not os.path.isfile(src):
        return None
    dst = _mail_path()
    if not os.path.isfile(dst) or os.path.getmtime(dst) < os.path.getmtime(src):
        _render_mail_logo(src, dst, light)
    return dst


def mail_logo_url() -> str:
    path = mail_logo_path()
    if not path:
        return ""
    return f"{reverse('club_logo', args=['mail'])}?v={int(os.path.getmtime(path))}"


def save_png(data: bytes, path: str, height: int = 512) -> None:
    """Store an uploaded picture as PNG (max ``height`` px high, aspect kept).

    Raises ``ValueError`` (with a message for the user) for anything else.
    """
    from PIL import Image

    if len(data) > MAX_BYTES:
        raise ValueError(_("The picture is too large (max. 5 MB)."))
    try:
        img = Image.open(io.BytesIO(data))
        img.load()
    except Exception as exc:
        raise ValueError(_("This file is not a picture.")) from exc
    img = img.convert("RGBA")
    if img.height > height:
        img = img.resize((round(img.width * height / img.height), height), Image.LANCZOS)
    img.save(path, "PNG")


def save_logo(kind: str, data: bytes) -> None:
    """Store a logo as PNG (max 512 px high, aspect ratio kept)."""
    if kind not in KINDS:
        raise ValueError(kind)
    save_png(data, _path(kind))


def remove_logo(kind: str) -> None:
    if kind in KINDS and os.path.isfile(_path(kind)):
        os.remove(_path(kind))
    if os.path.isfile(_mail_path()):
        os.remove(_mail_path())  # made again from the remaining logo


class LogoFileView(View):
    """Public (the login page shows the logo too)."""

    def get(self, request, kind):
        path = mail_logo_path() if kind == "mail" else _path(kind) if kind in KINDS else None
        if not path or not os.path.isfile(path):
            raise Http404
        with open(path, "rb") as fh:
            response = HttpResponse(fh.read(), content_type="image/png")
        response["Cache-Control"] = "public, max-age=31536000, immutable"
        return response


class LogoAdminView(LoginRequiredMixin, View):
    def dispatch(self, request, *args, **kwargs):
        if request.user.is_authenticated and not user_is_portal_admin(request.user):
            raise PermissionDenied
        return super().dispatch(request, *args, **kwargs)

    def get(self, request):
        from app.core import club_logos

        return inertia_render(
            request,
            "Admin/Branding",
            # Below our logo: the logos of other clubs (optional, live ticker).
            props={"logo": logo_urls(), "clubs": club_logos.clubs()},
        )

    def post(self, request):
        kind = request.POST.get("kind")
        if kind not in KINDS:
            raise PermissionDenied
        if request.POST.get("remove"):
            remove_logo(kind)
            messages.success(request, _("Logo removed."))
        elif request.FILES.get("logo"):
            try:
                save_logo(kind, request.FILES["logo"].read())
            except ValueError as exc:
                messages.error(request, str(exc))
            else:
                messages.success(request, _("Logo saved."))
        return redirect("club_logo_admin")
