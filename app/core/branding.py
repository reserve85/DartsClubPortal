"""Club logo (light + dark variant) shown in the app header.

Files live in ``MEDIA_ROOT/branding`` (data volume). Admins upload them under
Administration -> Club logo; the Elo import takes them over from an Elo
backup ZIP (``uploads/club_logo_*.png``).
"""

import io
import json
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


# ------------------------------------------------------------------ app icon
# The club logo as the icon of the site: browser tab, iPhone home screen
# ("Add to Home Screen"), Android / desktop web app. Without an uploaded logo
# the page carries no icon tags at all - the browser default stays.
ICON_SIZES = (32, 180, 192, 512)  # favicon, apple-touch-icon, manifest
ICON_DARK_BACKGROUND = (20, 22, 31, 255)  # the app's dark background


def _icon_source() -> tuple[str, bool] | None:
    """(path, light) of the logo the icon is made from, light one first."""
    for kind in KINDS:
        if os.path.isfile(_path(kind)):
            return _path(kind), kind == "light"
    return None


def _icon_path(size: int, light: bool) -> str:
    return os.path.join(_dir(), f"icon-{size}-{'light' if light else 'dark'}.png")


def _render_icon(src: str, dst: str, size: int, light: bool) -> None:
    """A square, opaque icon: iOS fills transparency black and rounds the
    corners itself. The light logo (dark lines) sits on white, a logo made
    for dark backgrounds on the app's dark colour. The artwork keeps a margin
    so round crests survive the rounded corners."""
    from PIL import Image

    scale = 4 if size < 256 else 2
    big = size * scale
    background = (255, 255, 255, 255) if light else ICON_DARK_BACKGROUND
    canvas = Image.new("RGBA", (big, big), background)
    logo = Image.open(src).convert("RGBA")
    bbox = logo.getbbox()
    if bbox:
        logo = logo.crop(bbox)
    box = int(big * 0.8)
    ratio = min(box / logo.width, box / logo.height)
    logo = logo.resize(
        (max(1, round(logo.width * ratio)), max(1, round(logo.height * ratio))), Image.LANCZOS
    )
    canvas.alpha_composite(logo, ((big - logo.width) // 2, (big - logo.height) // 2))
    canvas.resize((size, size), Image.LANCZOS).convert("RGB").save(dst, "PNG", optimize=True)


def icon_path(size: int) -> str | None:
    """The icon in ``size`` px, made (again) from the uploaded logo when needed."""
    source = _icon_source()
    if size not in ICON_SIZES or source is None:
        return None
    src, light = source
    dst = _icon_path(size, light)
    if not os.path.isfile(dst) or os.path.getmtime(dst) < os.path.getmtime(src):
        _render_icon(src, dst, size, light)
    return dst


def _remove_icons() -> None:
    for name in os.listdir(_dir()):
        if name.startswith("icon-") and name.endswith(".png"):
            os.remove(os.path.join(_dir(), name))


def icon_urls() -> dict:
    """{size: url} of the app icon; empty without an uploaded logo."""
    source = _icon_source()
    if source is None:
        return {}
    stamp = int(os.path.getmtime(source[0]))
    return {size: f"{reverse('app_icon', args=[size])}?v={stamp}" for size in ICON_SIZES}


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
    _remove_icons()  # likewise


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


class AppIconView(View):
    """Public: the browser and the phone fetch it without a session."""

    def get(self, request, size):
        path = icon_path(size)
        if not path:
            raise Http404
        with open(path, "rb") as fh:
            response = HttpResponse(fh.read(), content_type="image/png")
        response["Cache-Control"] = "public, max-age=31536000, immutable"
        return response


class WebManifestView(View):
    """Web app manifest (name, start page, icons) for "install" / home screen."""

    def get(self, request):
        icons = icon_urls()
        source = _icon_source()
        manifest = {
            "name": settings.SITE_NAME,
            "short_name": settings.SITE_NAME,
            "start_url": "/",
            "scope": "/",
            "display": "standalone",
            # Splash screen behind the icon: the icon's own background.
            "background_color": "#14161f" if source and not source[1] else "#ffffff",
            "icons": [
                {"src": icons[size], "sizes": f"{size}x{size}", "type": "image/png"}
                for size in (192, 512)
                if size in icons
            ],
        }
        response = HttpResponse(
            json.dumps(manifest, ensure_ascii=False), content_type="application/manifest+json"
        )
        response["Cache-Control"] = "no-cache"
        return response


class LogoAdminView(LoginRequiredMixin, View):
    def dispatch(self, request, *args, **kwargs):
        if request.user.is_authenticated and not user_is_portal_admin(request.user):
            raise PermissionDenied
        return super().dispatch(request, *args, **kwargs)

    def get(self, request):
        return inertia_render(request, "Admin/Branding", props={"logo": logo_urls()})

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
