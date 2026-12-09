import { Head } from "@inertiajs/react";
import { OtherClubLogos, type Club, type OpenTeam } from "../../components/ClubLogos";
import { PageHeader } from "../../components/ui";
import { useT } from "../../i18n";

/** Administration -> Other clubs: clubs, their teams and logos for the live ticker. */
export default function Clubs({ clubs = [], openTeams = [] }: { clubs?: Club[]; openTeams?: OpenTeam[] }) {
  const t = useT();
  return (
    <>
      <Head title={t("Other clubs")} />
      <PageHeader
        title={t("Other clubs")}
        subtitle={t("The clubs of our leagues come from nuLiga with their teams; more clubs and teams can be added by hand. A logo shows next to every team of the club in the live ticker and on the live screens.")}
      />
      <OtherClubLogos clubs={clubs} openTeams={openTeams} />
    </>
  );
}
