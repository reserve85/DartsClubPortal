# Darts Club Portal

**One web app for the whole darts club:** an Elo ranking for every match you
play, the league schedule with live scores and tables, and a transparent
penalty cash box for the matchdays. One login, one design, German and
English, light and dark, made for the phone at the board.

[![Tests](https://github.com/reserve85/DartsClubPortal/actions/workflows/test.yml/badge.svg)](https://github.com/reserve85/DartsClubPortal/actions/workflows/test.yml)
[![Docker](https://github.com/reserve85/DartsClubPortal/actions/workflows/docker-publish.yml/badge.svg)](https://github.com/reserve85/DartsClubPortal/pkgs/container/darts_club_portal)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
[![Donate with PayPal](https://img.shields.io/badge/donate-PayPal-00457C?logo=paypal&logoColor=white)](https://paypal.me/TobiasWKraft/5)

![Darts Club Portal: My overview with a matchday running live](docs/screenshots/my-overview.png)

## Goal

Club life produces three kinds of numbers: *who plays how well*, *when and
how the teams play* and *who owes the cash box how much*. Spreadsheets and
chat groups lose all of them. The portal keeps them in one place, fair and
visible for every member, and takes the work off the captain and the
cashier.

## Features

**Elo ranking** (module `elo`)
- Enter a match in seconds on the phone: pick two players, tap the result -
  one button per valid score for every format (best of 1 to 21), optional
  180s, high finishes, low darts, average.
- Live ranking with podium, monthly / yearly / all-time view, rank movements.
- Player pages with Elo curve, records and statistics; head-to-head with win chance.
- Corrections recalculate the history automatically.
- Mails: each match or a daily summary, plus a **monthly report** with the
  full table, rank changes and highlights.

**League play** (with the module `penalty`)
- **Schedule** of every team for every member: imported from **nuLiga** once
  a day (date, time, home/away, opponent, venue), changes reported to the
  captain; a matchday agreed differently can be managed by hand.
- **Cup team**: a team that only plays the cup - matchdays entered by hand,
  shown in schedule, calendar and live ticker, without players and penalties.
- **Calendar subscription** per team or for the whole club, with or without
  reminders - moved and cancelled matchdays update by themselves.
- **League tables** of every team from nuLiga, own row highlighted;
  results as final scores.
- **Darthelfer** (live scoring): every matchday linked to its event -
  automatically, or by hand when the event there is not up to date - with
  the final score in the schedule.
- **Live ticker** for the whole club: a quick overview when several teams
  play at once, the score, the games on the boards (who is throwing, last
  visits, legs, rest) and every game; in real time via Darthelfer's
  websocket, changed values light up and every decided game gets its
  "Game shot and the match!". A tap on a game or on *Statistics* shows the
  averages, legs and visits from Darthelfer. Derbies (two teams of the club
  against each other) show once, every win counts as ours. A "Live now"
  banner leads there. A TV view for the club house; a TV needs no account:
  it shows a QR code, a member approves it with the phone (live view only,
  90 days from the last use, every member can sign it out). Any Darthelfer
  match (cup, another club) can be broadcast there by hand - started and
  stopped by every member, picked from today's matches or by link.
  Optional club logos (light/dark) show next to the team names; the
  clubs of our leagues and their teams come from nuLiga.

**My overview** - the start page
- The next matchdays by date (every one of the next two weeks, always the
  next one of every team), today and the own team marked, live scores.
- Place and points of every team, own Elo and recent matches, own penalty
  balance.

**Penalty cash box** (module `penalty`)
- Teams, players, seasons; matchdays with participants.
- Penalty catalog with a fee per team, group penalties ("180 → everybody
  else pays"), doubles and manual penalties.
- Payments and payouts by the team's cashier, balances and credits per
  player, one transparent financial overview for everybody.
- Mails: each penalty, a daily digest, payment receipts.

**Members - one place for every person**
- Every player with or without a login: teams of the season, Elo and account
  at a glance, filters with counts (without account, invited, without Elo ...).
- **Quick add:** type a name, press Enter - several at once, one per line.
- **Invite** or **add to Elo** straight from the list; a member page with
  teams, Elo, account (invite, link, unlink) and the picture.
- Player pictures are cropped round like in a messenger app: move and zoom
  inside the circle.

**For the whole club**
- Roles *System / Admin / User* plus the assignments *captain* and *cashier*;
  admin rights split into the areas *Elo*, *Penalty* and *Portal*. A page
  "Who may do what?" explains everything to every member.
- Invitations, self-registration with approval, members change their own
  e-mail (with a confirmation link) and password.
- **Club account** for the shared tablet at the board: the only account with
  a QR login, printed as an A4 poster with club logo and address.
- **Import & Export:** full backup (database, pictures, club logo) as one ZIP,
  restore with a safety copy taken first, CSV exports.
- **E-mails** switch off one by one (in the settings and with the link in
  each mail) - only invitations, approvals, password and confirmation mails
  always go out. Notices in the app as well.
- Audit log, cookie-free and tracking-free design.

## Screenshots

| Live ticker | My overview |
|---|---|
| ![Live ticker](docs/screenshots/live-ticker.png) | ![My overview](docs/screenshots/my-overview.png) |

| Schedule | League table |
|---|---|
| ![Schedule](docs/screenshots/schedule.png) | ![League table](docs/screenshots/league-table.png) |

| Elo ranking | Head-to-head |
|---|---|
| ![Elo ranking](docs/screenshots/elo-ranking.png) | ![Head-to-head](docs/screenshots/head-to-head.png) |

| Financial overview | Members |
|---|---|
| ![Financial overview](docs/screenshots/financial-overview.png) | ![Members](docs/screenshots/members.png) |

| Live ticker | Overview | League table | Match entry |
|---|---|---|---|
| ![Live ticker](docs/screenshots/phone-live-ticker.png) | ![Overview](docs/screenshots/phone-overview.png) | ![League table](docs/screenshots/phone-league-table.png) | ![Match entry](docs/screenshots/phone-match-entry.png) |

| Matchday | Financial overview | Members | Member |
|---|---|---|---|
| ![Matchday](docs/screenshots/phone-matchday.png) | ![Financial overview](docs/screenshots/phone-penalty.png) | ![Members](docs/screenshots/phone-members.png) | ![Member](docs/screenshots/phone-member.png) |

| Settings | Import & Export | Login |
|---|---|---|
| ![Settings](docs/screenshots/phone-settings.png) | ![Import & Export](docs/screenshots/phone-import-export.png) | ![Login](docs/screenshots/phone-login.png) |

<sub>Demo data with invented names (`python manage.py seed_demo`).</sub>

## Installation

You need a machine with Docker (a NAS like Synology / QNAP works fine).

**Portainer** (recommended for a NAS)
1. *Stacks → Add stack*, paste [`portainer_compose.yaml`](portainer_compose.yaml).
2. Replace every `CHANGE_ME`: at least `DJANGO_SECRET_KEY`,
   `DJANGO_ALLOWED_HOSTS` (your host name, no `https://`),
   `DJANGO_SUPERUSER_EMAIL` / `DJANGO_SUPERUSER_PASSWORD`.
3. Deploy, open `http://<host>:8000` and log in with the admin e-mail.

**docker compose**
```bash
git clone https://github.com/reserve85/DartsClubPortal.git && cd DartsClubPortal
cp .env.example .env        # set DJANGO_SECRET_KEY + DJANGO_SUPERUSER_* at least
docker compose up -d --build
```

Every option is documented in [`portainer_compose.yaml`](portainer_compose.yaml)
and [`.env.example`](.env.example): modules (`MODULES=elo,penalty`), SMTP for
the mails, imprint / privacy contact, HTTPS behind a reverse proxy, Elo
parameters, nuLiga and Darthelfer. Data (SQLite, logo, pictures) lives in the volume `dart_data`.
Step by step, HTTPS and updates: [docs/INSTALLATION.md](docs/INSTALLATION.md).

**Backups:** *Administration → Import & Export* downloads a full backup
(database, pictures, club logo) as one ZIP and restores it again - a safety
copy of the current state is saved to `data/backups` first.

## Security

- Passwords are hashed (Django PBKDF2), forms are CSRF-protected, logins and
  sign-ups are rate limited, sign-up has a honeypot and needs an admin's approval.
- Every change of money, penalties, users and roles lands in the audit log.
- Only essential cookies, no tracking, no third-party requests from the
  browser; mails carry one-click unsubscribe links. The server itself reads
  the public nuLiga and Darthelfer pages (can be switched off).
- Runs as an unprivileged user in the container; set
  `DJANGO_SECURE_SSL_REDIRECT=true` (+ HSTS) when you serve it over HTTPS.
- Found a vulnerability? Please report it privately via a
  [GitHub security advisory](https://github.com/reserve85/DartsClubPortal/security/advisories/new)
  instead of a public issue.

## Documentation

- [Installation & configuration](docs/INSTALLATION.md) - Docker / Portainer, HTTPS, updates, every option
- [Admin guide](docs/ADMIN_GUIDE.md) - roles, members, club account and QR poster, nuLiga,
  Darthelfer and live ticker, e-mails, backup
- [Contributing](CONTRIBUTING.md) - local setup, checks, conventions
- [Security policy](SECURITY.md)

## Development

Django 5.2 · django-allauth · React 19 + Mantine 9 via Inertia · Vite ·
TypeScript · SQLite · pytest (980+ tests) · ruff. See [CONTRIBUTING.md](CONTRIBUTING.md).

## Support the project

The portal is free and stays free. If it saves your club some evenings,
a coffee for the developer is very welcome:

[![Donate with PayPal](https://www.paypalobjects.com/en_US/i/btn/btn_donate_LG.gif)](https://paypal.me/TobiasWKraft/5)

## License

[MIT](LICENSE) © Tobias Kraft
