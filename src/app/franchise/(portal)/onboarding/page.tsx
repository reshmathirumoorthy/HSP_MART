import type { Metadata } from "next";
import { OnboardingSections, type OnboardingData } from "@/components/franchise/onboarding/OnboardingSections";
import { api } from "@/lib/api";
import { getT } from "@/lib/i18n/server";
import { loadSiteData } from "@/lib/siteData.server";

export async function generateMetadata(): Promise<Metadata> {
  const { t } = await getT();
  return { title: t("franchise.onboarding.title"), robots: { index: false } };
}

/**
 * Protected by the existing (portal) layout's requireFranchise() guard. All reads and writes go
 * through the same partner onboarding APIs and server actions used by /partner/onboarding.
 */
export default async function FranchiseOnboardingPage({
  searchParams,
}: {
  searchParams: Promise<{ error?: string; ok?: string }>;
}) {
  await loadSiteData();
  const [data, flash, { locale, t }] = await Promise.all([
    api.get<OnboardingData>("/partner/onboarding"),
    searchParams,
    getT(),
  ]);

  return <OnboardingSections data={data} flash={flash} t={t} locale={locale} />;
}
