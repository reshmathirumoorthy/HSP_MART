import { JsonLd } from "@/components/seo/JsonLd";
import { HomeHero } from "@/components/home/HomeHero";
import {
  CloseContact,
  CollectionDiscovery,
  FranchiseOpportunity,
  OneHouse,
  OrderTrail,
  ReadyToDispatch,
  SignatureHampers,
  TrustHighlights,
  WeddingCelebration,
} from "@/components/home/HomeSections";
import { NewArrivals } from "@/components/NewArrivals";
import { RecentlyViewed } from "@/components/discovery/RecentlyViewed";
import { organizationJsonLd } from "@/lib/seo";
import { loadSiteData } from "@/lib/siteData.server";

/**
 * HSP Mart home: bespoke luxury gifting house.
 * Cinematic hero, collection discovery, signature hampers, corporate gifting,
 * bespoke gifting, wedding/celebration, atelier process, trust, arrivals, franchise, contact.
 */
export default async function HomePage() {
  await loadSiteData();
  return (
    <>
      <JsonLd data={organizationJsonLd()} />
      <HomeHero />
      <CollectionDiscovery />
      <SignatureHampers />
      <ReadyToDispatch />
      <OneHouse />
      <WeddingCelebration />
      <OrderTrail />
      <TrustHighlights />
      <NewArrivals />
      <FranchiseOpportunity />
      <RecentlyViewed title="Recently viewed" />
      <CloseContact />
    </>
  );
}
