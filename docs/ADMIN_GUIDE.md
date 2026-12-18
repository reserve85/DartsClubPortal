# Admin guide

What the club's admins do in the portal, from the first login to the
monthly routine. Every member can also open *Who may do what?* in the user
menu - it explains the rights in plain words.

## Roles and rights

| Role / assignment | What it means |
|---|---|
| **System** | The operator account from `DJANGO_SUPERUSER_EMAIL`; can do everything. |
| **Admin** | Rights in one or more *admin areas*: **Elo** (matches, Elo players, recalculation, CSV), **Penalty** (seasons, nuLiga links, teams, matchdays and penalties of every team, catalog, cash box), **Portal** (accounts, invitations, approvals, rights, audit log, backup, club logo). |
| **User** | Enters Elo matches, sees the schedule, live ticker, tables, the financial overview, own penalties and settings. |
| **Club account** | A shared login (e.g. the tablet at the board). The only kind of account a QR code can log in. Never an admin, never linked to a player. |
| **Captain** *(assignment)* | Manages matchdays and penalties of their own team. |
| **Cashier** *(assignment)* | Records payments and payouts of their team. |

Each account also has module access (Elo / Penalty), so a person can use the
Elo ranking only, for example.

## First steps

1. Log in with the admin from `DJANGO_SUPERUSER_EMAIL`.
2. *Administration → Seasons*: create the current season.
3. *Penalty & league play → Teams & Players*: create the teams, assign
   captain and cashier.
4. *Administration → Seasons → Edit*: paste the nuLiga page of every team
   (see "nuLiga" below) - the schedule fills itself.
5. *Penalty & league play → Penalty catalog*: penalty types and fees per team.
6. *Administration → Club logo*: upload the logo (light and dark version).
7. *Administration → Members*: add the people (next section).

## Members

*Administration → Members* lists every person of the club, with or without
a login, and is the quickest way to manage them:

- **Quick add:** type a name and press Enter; several at once, one per line.
  The team of the season and the Elo start are filled in.
- **Invite:** the row button sends an invitation mail; the account is linked
  to the member when the invitation is accepted.
- **+ Elo:** puts a member into the Elo ranking with the default start Elo.
- **Member page:** name and active flag, teams of the season, Elo (start Elo,
  entry date, disable), account (invite, link an existing account, unlink),
  picture.
- Filters show who still needs an account or the Elo ranking.

Members can also register themselves; they then wait for approval under
*Administration → Users → Approvals*.

**Forgotten password:** members reset it themselves with *Forgot password*
on the login page (needs SMTP). When that is not possible, a portal admin
sets a new one under *Administration → Users → Edit → Set password* - the page asks
before it changes anything, and the account is signed out everywhere.

## Club account and QR poster

1. *Administration → Users → Edit*: tick **Club account** for the shared login.
2. Use **QR** in the account list: the page is an A4 poster with logo,
   headline, a large QR code and the portal address - print it for the board.
3. Only portal admins set the club account's password: *Administration →
   Users → Edit → Set password*. The club account cannot change its own password or
   e-mail, and "forgot password" skips it - nobody at the tablet can lock
   the club out.
4. A new password makes every printed code invalid and signs the tablet
   out: print the poster again.

## nuLiga: matchdays imported automatically

1. Open the team in nuLiga (league → group → click the team) and copy the
   address of that page.
2. *Administration → Seasons → Edit*: paste it next to the team under **nuLiga** and
   save. The matchdays of the season are imported right away - date, time,
   home or away, opponent and the venue address. Matchdays you entered by
   hand are linked instead of doubled (same day, or same opponent when the
   match was moved).
3. From then on the portal checks nuLiga every day from 06:00. The captain
   gets a message (in the app and by e-mail) when a matchday is added, moved,
   changes home/away or the venue, or leaves the schedule. A matchday that
   left the schedule is only marked - delete it yourself if it is cancelled.
   If nuLiga cannot be reached, the import tries again every hour (the
   schedule shows it); after 24 failures in a row the system account
   gets a message, and the import goes back to once a day.
4. *Schedule → Sync with nuLiga now* imports at once (admins: every team,
   captains: their team) and links new matchdays to Darthelfer right after.
   The link belongs to the season: paste the new team page when the next
   season starts.
5. **Different agreement with the opponent** (another time, a day earlier):
   edit the matchday and tick **Manage by hand**. nuLiga no longer changes
   it; when nuLiga changes something there, the captain is told once.
   Untick it to follow nuLiga again. A deleted matchday is not imported
   again.
6. **Subscribe to calendar** (schedule and overview): the matchdays of
   a team - or of every team - in the phone's calendar, kept up to date by
   the portal (hand-made changes and cancellations included).

**Schedule** (*Penalty & league play → Schedule*; accounts without the
penalty module find it under *League play*): every team's matchdays for
everybody, filtered by team, upcoming or the whole season. Admins and
captains create matchdays there (*New matchday*) and open them to add
participants and penalties.

## My overview

The start page of every account linked to a player (*Settings → start
page* changes it; the club logo always leads there):

- **Next matchdays** by date: every matchday of the next two weeks, and
  always the next one of every team (even when it is further away). Today
  is marked green, the own teams blue, running ones show the live score.
- **Live now** banner while a matchday runs, leading to the live ticker.
- **League table:** place and points of every team.
- Own Elo, rank and recent matches; own penalties and balance.

## League table (nuLiga)

With the nuLiga team page of a team (see above) the portal also reads its
group page: the league, the **table** and the results. *Penalty & league play → League table* shows the
table of every team with the own row highlighted; *My overview* shows place
and points of every team. Results entered in nuLiga appear as the final
score of a matchday that is not on Darthelfer. The table is read with the
daily import, with *Sync with nuLiga now*, and on days a team plays every
hour from two hours after the start until midnight.

## Darthelfer: score and live ticker

The matchdays are linked to their event on Darthelfer (darthelfer.de, the
live scoring of the league) by themselves - home and away, coming and
already played ones. Only clear matches are linked: the same day, the team's
name on the right side and the same opponent. Nothing has to be set up.

- **Name of the team:** the portal compares the team name, the name nuLiga
  shows and - if set - *Teams → Edit → Name in nuLiga / Darthelfer*. Fill
  that in only when the team is called differently there.
- **Link by hand:** when the event on Darthelfer is not up to date (another
  day, home/away swapped), paste its address into *Edit matchday →
  Darthelfer link*. Empty the field to let the portal link it again.
- **Our team at Darthelfer:** the portal finds our side of the event by the
  team names (falling back to home/away from nuLiga). When the names there
  differ, choose it in *Edit matchday → Our team at Darthelfer* (automatic,
  home or guest).
- **Derby:** when two teams of the club play each other, nuLiga lists the
  match for both teams; both matchdays keep their own participants and
  penalties and share the one Darthelfer event. Schedule, overview,
  calendar and live ticker show the match once with a *Derby* badge; every
  game won is ours (green, celebrated with the winning team first).
- **Cup team:** a team that only plays the cup (its own players, apart
  from the league teams) is created with the checkbox *Cup team* in
  *Teams → New team*. It is shown as "Name (Cup)" ("Name (Pokal)" in
  German) and may carry the name of a league team. It has no players,
  captains, cashier, penalties or finances, and it is not matched with
  nuLiga (no nuLiga page in the season). Its matchdays are entered by hand
  (*Matchdays → New matchday*, the cup team must be active in the season)
  and show in the schedule, the overview, the calendars and the live
  ticker. Darthelfer links them like league matchdays; fill in *Name in
  nuLiga / Darthelfer* when the cup team is called differently there, or
  paste the event into *Darthelfer link* by hand. When two cup teams of the
  club meet, it is a derby (enter the matchday for both); a cup team and a
  league team never make a derby, even with the same name.
- **Schedule and overview:** every linked matchday has a *Darthelfer* link;
  played ones show the final score (green won, red lost).
- **Live ticker** (menu *Penalty & league play → Live ticker*): every
  matchday of the club today - with several teams at once a quick overview
  on top - the score, the games on the boards and every game of the
  matchday. A board shows who is throwing, who threw first in the leg, the
  last visits, legs, rest (green when a checkout is possible) and the
  average; our player carries the club logo.
  - **Real time:** the browser follows the boards on Darthelfer's own
    websocket, so every visit appears at once ("Real time" on top). Without
    it the page asks the portal every 10 seconds. `DARTHELFER_SOCKET=False`
    switches the websocket off; the viewers' browsers then only talk to the
    portal.
  - **Game overview:** the list of games can be closed per matchday or for
    all of them; with two or more live matchdays it starts closed, so all
    boards fit on the screen. Games Darthelfer has not created yet show as
    "– : –" when the number of games is clear from the team's last
    matchdays.
  - **Blocks:** where Darthelfer tells singles and doubles apart, the games
    are grouped as played (e.g. four singles, two doubles, four singles, two
    doubles), each block with its own score.
  - **Game shot:** when a game is decided the ticker shows "Game shot and
    the match!" with both sides and the new score - for our win with the
    club logo bursting, for the opponent's win calmly. Only games seen
    being decided live are shown: not the games already decided when the
    ticker is opened, nor those decided while the phone was locked or the
    tab in the background.
  - **Statistics:** a tap on a played or running game shows both players'
    average, first-9 average, legs, darts, 100+/140+/171+/180, best leg,
    high scores, checkout rate and every leg with its visits. A running
    game (also a tap on its board) opens live: legs, rest, who is throwing,
    the numbers so far and every visit of the current leg, updated with
    every visit; the visits of earlier legs follow once the game is over.
    *Statistics*
    on the matchday compares both teams and lists every player. The numbers
    are read from Darthelfer when opened and only shown: nothing is stored
    and nothing is linked to the club's players. A matchday played keeps
    *Statistics* in the schedule (also on the days after); every
    statistics window links to the match at Darthelfer.
  - **TV view:** *TV view* on the ticker (or the address `/live/?tv=1`)
    shows it for a screen in the club house: no menu, scaled to the screen
    (more matchdays are scaled down so all fit without scrolling), a clock.
    One running matchday: score and boards left, every game right. Several
    running matchdays side by side: each with its boards, the running games
    and the last two games decided. *Full screen* hides the
    browser bar where the browser allows it, the screen is kept on (wake
    lock) and the buttons and pointer hide after a few seconds. On days
    without a match it shows the next matchdays.
  - **Live screens** (TV without an account): open `/live/` on the TV (the
    full address is shown at the bottom of the live ticker, with *Copy*)
    without signing in. It shows a QR code and a short code (valid 10
    minutes, then a new one appears). Any signed-in member scans it with the
    phone, compares the code, names the screen (e.g. "Club house") and taps
    *Approve*; a few seconds later the TV shows the TV view. The screen gets
    a pass (a cookie) that opens the live view only - no Elo, no penalties,
    no account, no statistics dialog. It lasts 90 days from the last use, so
    a TV that shows the ticker regularly stays approved. *Live screens* on
    the ticker lists every approved screen with who approved it and when it
    was last active; every member can sign one out there, the TV then shows
    the code again. Approving and signing out are in the audit log. Only
    hashes of the code secret and of the pass are stored. A TV that signs
    in with an account instead keeps working as before.
  - **Live broadcast** (any Darthelfer match, e.g. a cup match or a match
    of another club): *Start live broadcast* on the ticker, paste the
    Darthelfer link - or pick it from the list of today's team matches at
    Darthelfer (running now or still to come; clubs from our leagues
    first) - check the preview (teams, running or not), choose
    which side is ours (or *Neither* - then no green/red) and start. Every
    member may start and stop. It shows as a card marked *Broadcast* in the
    ticker and on every live screen, with score, boards and games - no
    matchday: nothing in the schedule, calendar, statistics or penalties,
    no e-mails. *Stop broadcast* on the card ends it everywhere; it also
    ends an hour after Darthelfer finished the match, and at midnight at
    the latest. Starting and stopping are in the audit log.
  - **Other clubs and their logos** (optional; portal admins):
    Administration -> *Other clubs*. The clubs of our
    leagues come from nuLiga: with the league tables the portal reads each
    opponent team's page once and stores its club (nuLiga's club number -
    two clubs of the same name stay apart). *Read from nuLiga* does it at
    once. Opponents outside our nuLiga leagues (e.g. cup) are listed as
    *Opponents without a club*: assign them to a club or make a club of
    their own (the club's name is suggested: "DJK Dipbach" for "DJK
    Dipbach II"); clubs and teams can also be added by hand (a team assigned
    by hand wins over nuLiga). Upload a logo for light mode and, if there
    is one, a variant for dark mode - without it the light logo sits on a
    plate in dark mode. The logo shows next to every team of the club in
    the ticker, on the live screens and in the broadcasts; teams not known
    are matched by name ("DJK Dipbach III" like "DJK Dipbach II"). When
    starting a broadcast the logo of each side can be chosen (or switched
    off); portal admins can keep the chosen club for the team. Neither
    nuLiga nor Darthelfer provides logos. They are part of the backup.
  - **On the TV:** the TV view and the code page start dark; *Light* /
    *Dark* switches (the TV remembers it). TVs without a wake lock (e.g. the
    LG webOS browser) get a silent black video looping behind the page: webOS
    does not start its screensaver while a video plays full screen, and a
    video that starts ends it. The video starts over as a new one every
    minute, so newer webOS versions drop their screensaver within a minute.
    With `tvdebug=1` in the address (e.g. `/live/?tvdebug=1`) the TV shows
    whether the video plays.
  - Changed values light up briefly. *My overview* shows a "Live now"
    banner that leads to the ticker.
- Darthelfer has no official interface; the portal reads its public pages
  sparingly (once a day for the links, every few minutes - or every 10
  seconds while somebody watches the ticker - for running matchdays).
  `DARTHELFER_SYNC=False` switches it off.

## E-mails

Invitations, approval decisions, password and e-mail confirmation mails
always go out. Every other mail can be switched off under *Settings →
E-mail notifications* and with the link at the end of the mail: Elo
results and monthly summary, penalties, payment confirmations, club news,
nuLiga schedule changes (captains, admins), new registrations (admins; the
`SUPPORT_EMAIL` mailbox always gets them) and nuLiga import problems (the
system account). Each account only sees the mails it can get. Messages in
the app are not switched off.

## Everyday tasks

- **Matchday:** usually already there from nuLiga; otherwise *Schedule →
  New matchday*. Open it from the schedule, choose the participants, add
  penalties (group penalties such as "180 → everybody else pays" included).
- **Payments:** the cashier records payments and payouts under *Cash box*;
  members get a receipt by mail if they want.
- **Elo corrections:** edit or delete a match; the history is recalculated.
- **Mails:** members choose per mail type (each one, a daily summary or
  off) in *Settings*; daily summaries go out at `NOTIFICATION_DIGEST_TIME`
  (08:00) for everybody, the monthly Elo report on the 1st.

## Backup and restore

*Administration → Import & Export*:

- **Full backup (ZIP):** database, player pictures and club logo.
- **Restore:** upload a full backup or a database, confirm with your
  password. A safety copy of the current state is saved first
  (`data/backups`, last 5). Older backups are migrated automatically.
- **CSV:** Elo ranking, matches and players for Excel (Elo admins).

Download a backup before every update.

## Audit log

*Administration → Audit* records every change to money, penalties, matches,
accounts, rights, exports and restores - who, when and what.
