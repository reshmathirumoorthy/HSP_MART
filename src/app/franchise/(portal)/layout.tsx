import type { ReactNode } from "react";
import { FranchisePortalShell } from "@/components/franchise/FranchisePortalShell";
import { requireFranchise } from "@/lib/auth/dal";
import { loadSiteData } from "@/lib/siteData.server";

/**
 * Guards every route in the franchise portal group. `/franchise/login` lives outside this group,
 * so it stays public while all protected franchise pages inherit the shell and backend role check.
 */
export default async function FranchisePortalLayout({ children }: { children: ReactNode }) {
  await loadSiteData();
  const user = await requireFranchise("/franchise/dashboard");

  return <FranchisePortalShell user={user}>{children}</FranchisePortalShell>;
}
