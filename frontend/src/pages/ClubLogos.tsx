import { Head, Link, router } from "@inertiajs/react";
import { ActionIcon, Badge, Box, Button, FileButton, Group, Image, Paper, Stack, Text, TextInput, Tooltip } from "@mantine/core";
import { IconPhotoUp, IconPlus, IconSearch, IconTrash, IconX } from "@tabler/icons-react";
import { useState } from "react";
import { confirmPost } from "../components/elo";
import type { Logo } from "../components/TeamLogo";
import { PageHeader } from "../components/ui";
import { useT } from "../i18n";

interface Club {
  name: string;
  id: number | null;
  logo: Logo;
  /** We play against them this season (from the schedule). */
  opponent: boolean;
}

const LIGHT_BG = "#f5f7fb";
const DARK_BG = "#14161f";
const ACCEPT = "image/png,image/jpeg,image/webp,image/gif";

export default function ClubLogos({ clubs, own, ownAdmin }: { clubs: Club[]; own: Logo; ownAdmin: string }) {
  const t = useT();
  const [query, setQuery] = useState("");
  const [name, setName] = useState("");
  const q = query.trim().toLocaleLowerCase();
  const shown = q ? clubs.filter((c) => c.name.toLocaleLowerCase().includes(q)) : clubs;
  const withLogo = clubs.filter((c) => c.logo.light || c.logo.dark).length;

  const upload = (club: string, kind: "light" | "dark", file: File | null) =>
    file && router.post("/club-logos/", { action: "upload", name: club, kind, logo: file }, { forceFormData: true, preserveScroll: true });

  // One logo: the picture on the background it is made for, upload, remove.
  const slot = (c: Club, kind: "light" | "dark") => {
    const src = c.logo[kind];
    return (
      <Stack gap={6} align="center" w={132}>
        <Box w={132} h={84} style={{ background: kind === "light" ? LIGHT_BG : DARK_BG, borderRadius: 12, display: "grid", placeItems: "center", border: "1px solid var(--mantine-color-default-border)" }}>
          {src ? <Image src={src} h={64} w="auto" maw={116} fit="contain" alt="" /> : <Text size="xs" c={kind === "light" ? "gray.6" : "gray.5"}>{kind === "light" ? t("Light mode") : t("Dark mode (optional)")}</Text>}
        </Box>
        <Group gap={4} wrap="nowrap">
          <FileButton accept={ACCEPT} onChange={(f) => upload(c.name, kind, f)}>
            {(props) => (
              <Button {...props} size="compact-xs" variant="light" leftSection={<IconPhotoUp size={13} />}>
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
                    url: "/club-logos/",
                    data: { action: "remove", name: c.name, kind },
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
      <Head title={t("Club logos")} />
      <PageHeader
        title={t("Club logos")}
        subtitle={t("Optional: shown next to the team names in the live ticker and on the live screens. One logo stands for every team of the club.")}
        actions={
          <Button component={Link} href="/live/" variant="default">
            {t("Live ticker")}
          </Button>
        }
      />
      <Paper withBorder p="md" mb="md">
        <Group gap="md" wrap="wrap" justify="space-between">
          <Group gap="md" wrap="nowrap">
            {(own.light || own.dark) && <Image src={own.light || own.dark} h={40} w="auto" fit="contain" alt="" />}
            <div>
              <Text fw={700} size="sm">{t("Our teams show the club logo.")}</Text>
              <Text size="xs" c="dimmed">{t("Light mode: a logo with dark lines. Dark mode: one with light lines. Without a dark one the light logo sits on a bright plate.")}</Text>
            </div>
          </Group>
          <Button component={Link} href={ownAdmin} variant="default" size="xs">{t("Club logo")}</Button>
        </Group>
      </Paper>

      <Group gap="sm" mb="md" wrap="wrap">
        <TextInput
          placeholder={t("Search club")}
          leftSection={<IconSearch size={16} />}
          value={query}
          onChange={(e) => setQuery(e.currentTarget.value)}
          style={{ flex: "1 1 220px" }}
        />
        <TextInput
          placeholder={t("Add another club")}
          value={name}
          onChange={(e) => setName(e.currentTarget.value)}
          style={{ flex: "1 1 220px" }}
          onKeyDown={(e) => {
            if (e.key === "Enter" && name.trim()) {
              router.post("/club-logos/", { action: "add", name: name.trim() }, { preserveScroll: true, onSuccess: () => setName("") });
            }
          }}
        />
        <Button
          leftSection={<IconPlus size={16} />}
          disabled={!name.trim()}
          onClick={() => router.post("/club-logos/", { action: "add", name: name.trim() }, { preserveScroll: true, onSuccess: () => setName("") })}
        >
          {t("Add")}
        </Button>
      </Group>
      <Text size="xs" c="dimmed" mb="sm">
        {t("%(n)s of %(total)s clubs with a logo", { n: withLogo, total: clubs.length })}
      </Text>

      <Stack gap="sm">
        {shown.map((c) => (
          <Paper key={c.name} withBorder p="sm" radius="md">
            <Group justify="space-between" wrap="wrap" gap="md">
              <Box style={{ minWidth: 0, flex: "1 1 200px" }}>
                <Text fw={800} style={{ overflowWrap: "anywhere" }}>{c.name}</Text>
                <Group gap={6} mt={4}>
                  {c.opponent ? <Badge variant="light" color="brand" size="sm">{t("Opponent this season")}</Badge> : <Badge variant="light" color="gray" size="sm">{t("added by hand")}</Badge>}
                </Group>
              </Box>
              <Group gap="md" wrap="nowrap" align="flex-start">
                {slot(c, "light")}
                {slot(c, "dark")}
                {c.id !== null && !c.opponent && (
                  <Tooltip label={t("Remove club")}>
                    <ActionIcon
                      variant="subtle"
                      color="red"
                      mt={28}
                      aria-label={t("Remove club")}
                      onClick={() =>
                        confirmPost({
                          title: t("Remove the club?"),
                          body: c.name,
                          confirm: t("Remove"),
                          cancel: t("Cancel"),
                          url: "/club-logos/",
                          data: { action: "delete", name: c.name },
                        })
                      }
                    >
                      <IconTrash size={16} />
                    </ActionIcon>
                  </Tooltip>
                )}
              </Group>
            </Group>
          </Paper>
        ))}
        {shown.length === 0 && (
          <Text c="dimmed" ta="center" py="xl">
            {clubs.length ? t("No club found") : t("No opponents in the schedule yet - add a club by hand.")}
          </Text>
        )}
      </Stack>
    </>
  );
}
