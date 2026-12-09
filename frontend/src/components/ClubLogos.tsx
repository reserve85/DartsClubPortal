import { router } from "@inertiajs/react";
import {
  ActionIcon,
  Alert,
  Autocomplete,
  Badge,
  Box,
  Button,
  FileButton,
  Group,
  Image,
  Paper,
  Select,
  Stack,
  Text,
  TextInput,
  Tooltip,
} from "@mantine/core";
import {
  IconCloudDownload,
  IconPencil,
  IconPhotoUp,
  IconPlus,
  IconSearch,
  IconTrash,
  IconX,
} from "@tabler/icons-react";
import { useState } from "react";
import { useT } from "../i18n";
import { confirmPost } from "./elo";
import type { Logo } from "./TeamLogo";

export interface ClubTeam {
  id: number;
  name: string;
  /** Assigned by hand (else from nuLiga). */
  manual: boolean;
}

/** An opponent without a club, with the club's name as suggestion. */
export interface OpenTeam {
  name: string;
  club: string;
}

export interface Club {
  id: number;
  name: string;
  /** From nuLiga (name and teams kept up to date there). */
  nuliga: boolean;
  logo: Logo;
  teams: ClubTeam[];
}

const LIGHT_BG = "#f5f7fb";
const DARK_BG = "#14161f";
const ACCEPT = "image/png,image/jpeg,image/webp,image/gif";
const URL = "/clubs/";
const KEEP = { preserveScroll: true };

/**
 * Other clubs: from nuLiga (the teams of our leagues) or added by hand, with
 * their teams and (optional) logos for the live ticker.
 */
export function OtherClubLogos({
  clubs,
  openTeams = [],
}: {
  clubs: Club[];
  openTeams?: OpenTeam[];
}) {
  const t = useT();
  const [query, setQuery] = useState("");
  const [name, setName] = useState("");
  const [open, setOpen] = useState<OpenTeam | null>(null);
  const [target, setTarget] = useState<string | null>(null);
  const [newClub, setNewClub] = useState("");
  const q = query.trim().toLocaleLowerCase();
  const shown = q
    ? clubs.filter((c) =>
        [c.name, ...c.teams.map((x) => x.name)].some((n) =>
          n.toLocaleLowerCase().includes(q),
        ),
      )
    : clubs;
  const withLogo = clubs.filter((c) => c.logo.light || c.logo.dark).length;
  const clubOptions = clubs.map((c) => ({
    value: String(c.id),
    label: c.name,
  }));

  const post = (data: Record<string, string>, extra: object = {}) =>
    router.post(URL, data, { ...KEEP, ...extra });
  const addClub = (club: string, team = "") =>
    post(
      { action: "add_club", name: club, team },
      {
        onSuccess: () => {
          setName("");
          setOpen(null);
        },
      },
    );

  // One logo: the picture on the background it is made for, upload, remove.
  const slot = (c: Club, kind: "light" | "dark") => {
    const src = c.logo[kind];
    return (
      <Stack gap={6} align="center" w={132}>
        <Box
          w={132}
          h={84}
          style={{
            background: kind === "light" ? LIGHT_BG : DARK_BG,
            borderRadius: 12,
            display: "grid",
            placeItems: "center",
            border: "1px solid var(--mantine-color-default-border)",
          }}
        >
          {src ? (
            <Image src={src} h={64} w="auto" maw={116} fit="contain" alt="" />
          ) : (
            <Text size="xs" c={kind === "light" ? "gray.6" : "gray.5"}>
              {kind === "light" ? t("Light mode") : t("Dark mode (optional)")}
            </Text>
          )}
        </Box>
        <Group gap={4} wrap="nowrap">
          <FileButton
            accept={ACCEPT}
            onChange={(f) =>
              f &&
              router.post(
                URL,
                { action: "upload", club: String(c.id), kind, logo: f },
                { forceFormData: true, ...KEEP },
              )
            }
          >
            {(props) => (
              <Button
                {...props}
                size="compact-xs"
                variant="light"
                leftSection={<IconPhotoUp size={13} />}
              >
                {src ? t("Replace") : t("Upload")}
              </Button>
            )}
          </FileButton>
          {src && (
            <Tooltip label={t("Remove")}>
              <ActionIcon
                size="sm"
                variant="subtle"
                color="red"
                aria-label={t("Remove")}
                onClick={() =>
                  confirmPost({
                    title: t("Remove the logo?"),
                    body: c.name,
                    confirm: t("Remove"),
                    cancel: t("Cancel"),
                    url: URL,
                    data: { action: "remove", club: String(c.id), kind },
                  })
                }
              >
                <IconX size={14} />
              </ActionIcon>
            </Tooltip>
          )}
        </Group>
      </Stack>
    );
  };

  return (
    <>
      <Text size="xs" c="dimmed" mb="md">
        {t(
          "Logos are optional. Light mode: a logo with dark lines. Dark mode: one with light lines. Without a dark one the light logo sits on a bright plate.",
        )}
      </Text>

      {openTeams.length > 0 && (
        <Alert
          color="yellow"
          variant="light"
          mb="md"
          title={t("Opponents without a club (%(n)s)", { n: openTeams.length })}
        >
          <Text size="sm" mb="xs">
            {t(
              "Not in our nuLiga leagues (e.g. cup). Pick one and assign it to a club - or make it a club of its own.",
            )}
          </Text>
          <Group gap={6}>
            {openTeams.map((team) => (
              <Badge
                key={team.name}
                variant={open?.name === team.name ? "filled" : "light"}
                color="yellow"
                style={{ cursor: "pointer", textTransform: "none" }}
                onClick={() => {
                  setOpen(open?.name === team.name ? null : team);
                  setTarget(null);
                  setNewClub(team.club);
                }}
              >
                {team.name}
              </Badge>
            ))}
          </Group>
          {open && (
            <Stack gap="xs" mt="sm">
              <Text size="sm" fw={700}>
                {t("Club of %(team)s", { team: open.name })}
              </Text>
              <Group gap="xs" wrap="wrap" align="flex-end">
                <Select
                  label={t("An existing club")}
                  placeholder={t("Choose club")}
                  data={clubOptions}
                  value={target}
                  onChange={setTarget}
                  searchable
                  style={{ flex: "1 1 260px" }}
                />
                <Button
                  disabled={!target}
                  onClick={() =>
                    target &&
                    post(
                      { action: "assign", club: target, name: open.name },
                      { onSuccess: () => setOpen(null) },
                    )
                  }
                >
                  {t("Assign")}
                </Button>
              </Group>
              <Group gap="xs" wrap="wrap" align="flex-end">
                <TextInput
                  label={t("or a new club")}
                  value={newClub}
                  onChange={(e) => setNewClub(e.currentTarget.value)}
                  style={{ flex: "1 1 260px" }}
                />
                <Button
                  variant="default"
                  leftSection={<IconPlus size={16} />}
                  disabled={!newClub.trim()}
                  onClick={() => addClub(newClub.trim(), open.name)}
                >
                  {t("Create club")}
                </Button>
              </Group>
            </Stack>
          )}
        </Alert>
      )}

      <Group gap="sm" mb="md" wrap="wrap">
        <TextInput
          placeholder={t("Search club or team")}
          leftSection={<IconSearch size={16} />}
          value={query}
          onChange={(e) => setQuery(e.currentTarget.value)}
          style={{ flex: "1 1 220px" }}
        />
        <TextInput
          placeholder={t("Add a club by hand")}
          value={name}
          onChange={(e) => setName(e.currentTarget.value)}
          style={{ flex: "1 1 220px" }}
          onKeyDown={(e) =>
            e.key === "Enter" && name.trim() && addClub(name.trim())
          }
        />
        <Button
          leftSection={<IconPlus size={16} />}
          disabled={!name.trim()}
          onClick={() => addClub(name.trim())}
        >
          {t("Add")}
        </Button>
        <Button
          variant="default"
          leftSection={<IconCloudDownload size={16} />}
          onClick={() => post({ action: "sync" })}
        >
          {t("Read from nuLiga")}
        </Button>
      </Group>
      <Text size="xs" c="dimmed" mb="sm">
        {t("%(n)s of %(total)s clubs with a logo", {
          n: withLogo,
          total: clubs.length,
        })}
      </Text>

      <Stack gap="sm">
        {shown.map((c) => (
          <ClubCard
            key={c.id}
            club={c}
            openTeams={openTeams.map((o) => o.name)}
            slot={slot}
          />
        ))}
        {shown.length === 0 && (
          <Text c="dimmed" ta="center" py="xl">
            {clubs.length
              ? t("No club found")
              : t("No clubs yet - read them from nuLiga or add one by hand.")}
          </Text>
        )}
      </Stack>
    </>
  );
}

function ClubCard({
  club: c,
  openTeams,
  slot,
}: {
  club: Club;
  openTeams: string[];
  slot: (c: Club, kind: "light" | "dark") => React.ReactNode;
}) {
  const t = useT();
  const [team, setTeam] = useState("");
  const assign = () =>
    team.trim() &&
    router.post(
      URL,
      { action: "assign", club: String(c.id), name: team.trim() },
      { ...KEEP, onSuccess: () => setTeam("") },
    );
  return (
    <Paper withBorder p="sm" radius="md">
      <Group justify="space-between" wrap="wrap" gap="md" align="flex-start">
        <Box style={{ minWidth: 0, flex: "1 1 260px" }}>
          <Group gap={6} wrap="nowrap">
            <Text fw={800} style={{ overflowWrap: "anywhere" }}>
              {c.name}
            </Text>
            {!c.nuliga && (
              <>
                <Tooltip label={t("Rename")}>
                  <ActionIcon
                    size="sm"
                    variant="subtle"
                    color="gray"
                    aria-label={t("Rename")}
                    onClick={() => {
                      const name = window.prompt(
                        t("New name of the club"),
                        c.name,
                      );
                      if (name && name.trim() && name.trim() !== c.name)
                        router.post(
                          URL,
                          {
                            action: "rename",
                            club: String(c.id),
                            name: name.trim(),
                          },
                          KEEP,
                        );
                    }}
                  >
                    <IconPencil size={14} />
                  </ActionIcon>
                </Tooltip>
                <Tooltip label={t("Remove club")}>
                  <ActionIcon
                    size="sm"
                    variant="subtle"
                    color="red"
                    aria-label={t("Remove club")}
                    onClick={() =>
                      confirmPost({
                        title: t("Remove the club?"),
                        body: c.name,
                        confirm: t("Remove"),
                        cancel: t("Cancel"),
                        url: URL,
                        data: { action: "delete", club: String(c.id) },
                      })
                    }
                  >
                    <IconTrash size={14} />
                  </ActionIcon>
                </Tooltip>
              </>
            )}
          </Group>
          <Badge
            mt={4}
            variant="light"
            color={c.nuliga ? "brand" : "gray"}
            size="sm"
          >
            {c.nuliga ? t("from nuLiga") : t("added by hand")}
          </Badge>
          <Group gap={6} mt="xs">
            {c.teams.map((x) => (
              <Badge
                key={x.id}
                variant="outline"
                color={x.manual ? "teal" : "gray"}
                style={{ textTransform: "none" }}
                title={x.manual ? t("assigned by hand") : t("from nuLiga")}
                rightSection={
                  x.manual ? (
                    <ActionIcon
                      size="xs"
                      variant="transparent"
                      color="gray"
                      aria-label={t("Remove")}
                      onClick={() =>
                        router.post(
                          URL,
                          {
                            action: "unassign",
                            club: String(c.id),
                            team: String(x.id),
                          },
                          KEEP,
                        )
                      }
                    >
                      <IconX size={11} />
                    </ActionIcon>
                  ) : undefined
                }
              >
                {x.name}
              </Badge>
            ))}
            {c.teams.length === 0 && (
              <Text size="xs" c="dimmed">
                {t("No team yet")}
              </Text>
            )}
          </Group>
          <Group gap={6} mt="xs" wrap="nowrap">
            <Autocomplete
              size="xs"
              placeholder={t("Assign a team")}
              data={openTeams}
              value={team}
              onChange={setTeam}
              onKeyDown={(e) => e.key === "Enter" && assign()}
              style={{ flex: 1, maxWidth: 320 }}
            />
            <Button
              size="xs"
              variant="light"
              disabled={!team.trim()}
              onClick={assign}
            >
              {t("Assign")}
            </Button>
          </Group>
        </Box>
        <Group gap="md" wrap="nowrap" align="flex-start">
          {slot(c, "light")}
          {slot(c, "dark")}
        </Group>
      </Group>
    </Paper>
  );
}
