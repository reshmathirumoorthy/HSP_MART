import Link from "next/link";
import Image from "next/image";
import { ArrowRight, Mail, MapPin, Phone } from "lucide-react";
import { company } from "@/data/company";
import { products, type Product } from "@/data/products";
import { ProductCard } from "@/components/ProductCard";
import { home } from "@/lib/siteData";
import styles from "./HomeSections.module.css";

/** Products picked in the admin app win; otherwise the section's automatic rule applies. */
function pick(ids: string[] | undefined, auto: () => Product[], limit: number): Product[] {
  if (ids?.length) {
    const byId = new Map(products.map((p) => [p.id, p]));
    return ids.map((id) => byId.get(id)).filter((p): p is Product => !!p && p.active).slice(0, limit);
  }
  return auto().slice(0, limit);
}

const withPhoto = (p: Product) => p.active && p.images[0]?.startsWith("https://");

const collections = [
  { name: "Corporate Gifts", description: "Refined gestures for clients and teams.", href: "/bulk-quote", image: "/images/categories/collection-corporate-gifts.jpg", alt: "Corporate gift collection" },
  { name: "Festive Collection", description: "Seasonal hampers composed for celebration.", href: "/products?category=gifts", image: "/images/categories/collection-festive.jpg", alt: "Festive gifting selection" },
  { name: "Wedding Gifts", description: "Thoughtful keepsakes for treasured beginnings.", href: "/products?category=gifts", image: "/images/categories/collection-wedding-gifts.jpg", alt: "Wedding gift assortment" },
  { name: "Occasions", description: "Meaningful gifts for every milestone.", href: "/products?category=gifts", image: "/images/categories/collection-occasions.jpg", alt: "Gifts for special occasions" },
  { name: "Office Essentials", description: "Premium tools for distinguished workspaces.", href: "/products?category=office", image: "/images/categories/collection-office-essentials.jpg", alt: "Office essentials" },
];

export function CollectionDiscovery() {
  return (
    <section className={styles.section} aria-labelledby="collections-heading">
      <div className="shell">
        <header className={styles.head}>
          <div>
            <p className={styles.eyebrow}>The Collections</p>
            <h2 id="collections-heading" className={styles.h2}>Discover by occasion</h2>
          </div>
          <p className={styles.headCopy}>From boardroom gestures to personal celebrations, find a collection composed for the moment.</p>
          <Link href="/products" className={styles.headLink}>View all collections <ArrowRight aria-hidden /></Link>
        </header>
        <ul className={styles.collectionGrid}>
          {collections.map((item, index) => (
            <li key={item.name}>
              <Link href={item.href} className={styles.collectionCard}>
                <div className={styles.collectionMedia}>
                  <Image src={item.image} alt={item.alt} fill sizes="(max-width: 640px) 60vw, (max-width: 1100px) 45vw, 32vw" className={styles.collectionImage} />
                  <div className={styles.collectionOverlay} aria-hidden="true" />
                  <div className={styles.collectionContent}>
                    <span className={styles.collectionIndex}>0{index + 1}</span>
                    <div>
                      <h3 className={styles.collectionName}>{item.name}</h3>
                      <p className={styles.collectionDesc}>{item.description}</p>
                      <span className={styles.collectionCta}>Explore <ArrowRight aria-hidden /></span>
                    </div>
                  </div>
                </div>
              </Link>
            </li>
          ))}
        </ul>
      </div>
    </section>
  );
}

/** Hampers first: the house's signature, curated and packed in-house. */
export function SignatureHampers() {
  const c = home.hampers;
  const list = pick(c.productIds, () =>
    products.filter(
      (p) =>
        withPhoto(p) &&
        p.categorySlug === "gifts" &&
        /hamper|basket|platter/i.test(p.name) &&
        p.stockStatus !== "out_of_stock",
    ), 8);
  if (!list.length) return null;

  return (
    <section className={styles.section} aria-labelledby="hampers-heading">
      <div className="shell">
        <header className={styles.head}>
          <div>
            <p className={styles.eyebrow}>Signature Hampers</p>
            <h2 id="hampers-heading" className={styles.h2}>{c.title}</h2>
          </div>
          <p className={styles.headCopy}>{c.copy}</p>
          <Link href={c.link.href} className={styles.headLink}>{c.link.label} <ArrowRight aria-hidden /></Link>
        </header>
        <ul className={styles.plates}>
          {list.map((p) => (
            <li key={p.id}><ProductCard product={p} /></li>
          ))}
        </ul>
      </div>
    </section>
  );
}

export function ReadyToDispatch() {
  const c = home.dispatch;
  const list = pick(c.productIds, () =>
    products.filter(
      (p) =>
        withPhoto(p) &&
        p.subcategory === "Corporate Gifting" &&
        p.stockStatus === "in_stock" &&
        !p.priceOnRequest &&
        p.price > 0,
    ), 8);
  if (!list.length) return null;

  return (
    <section className={styles.section} aria-labelledby="dispatch-heading">
      <div className="shell">
        <header className={styles.head}>
          <div>
            <p className={styles.eyebrow}>Corporate Gifting</p>
            <h2 id="dispatch-heading" className={styles.h2}>{c.title}</h2>
          </div>
          <p className={styles.headCopy}>{c.copy}</p>
          <Link href={c.link.href} className={styles.headLink}>{c.link.label} <ArrowRight aria-hidden /></Link>
        </header>
        <ul className={styles.plates}>
          {list.map((p) => (
            <li key={p.id}><ProductCard product={p} /></li>
          ))}
        </ul>
      </div>
    </section>
  );
}

export function OrderTrail() {
  const c = home.trail;
  return (
    <section className={`${styles.section} ${styles.trailSection}`} aria-labelledby="trail-heading">
      <div className="shell">
        <header className={styles.head}>
          <div>
            <p className={styles.eyebrow}>The Atelier</p>
            <h2 id="trail-heading" className={styles.h2}>{c.title}</h2>
          </div>
          <p className={styles.headCopy}>{c.copy}</p>
        </header>
        <ol className={styles.trail}>
          {c.steps.map((step, i) => (
            <li key={step.title} className={styles.step}>
              <span className={styles.stepNo} data-num>{i + 1}</span>
              <h3 className={styles.stepTitle}>{step.title}</h3>
              <p className={styles.stepCopy}>{step.copy}</p>
            </li>
          ))}
        </ol>
        <div className={styles.trailEnd}>
          <Link href={c.cta.href} className={styles.trailCta}>{c.cta.label} <ArrowRight aria-hidden /></Link>
          <span className={styles.trailNote}>{c.note}</span>
        </div>
      </div>
    </section>
  );
}

export function OneHouse() {
  const c = home.house;
  const boards = pick(c.productIds, () =>
    products.filter((p) => withPhoto(p) && p.categorySlug === "presentation" && !p.priceOnRequest), 3);
  const hasQuoteLink = c.links.some((l) => /quote/i.test(l.label) || l.href.includes("bulk-quote"));
  const hasCorporateLink = c.links.some((l) => /corporate/i.test(l.label) || l.href.includes("corporate"));

  return (
    <section className={`${styles.section} ${styles.house}`} aria-labelledby="house-heading">
      <div className={`shell ${styles.houseGrid}`}>
        <div className={styles.houseCopy}>
          <p className={styles.eyebrow}>Corporate &amp; Bespoke Gifting</p>
          <h2 id="house-heading" className={styles.h2}>{c.title}</h2>
          <p>{c.copy}</p>
          <div className={styles.houseLinks}>
            {c.links.map((l) => (
              <Link key={l.href} href={l.href}>{l.label} <ArrowRight aria-hidden /></Link>
            ))}
            {!hasCorporateLink ? (
              <Link href="/products?category=gifts">Explore Corporate Gifts <ArrowRight aria-hidden /></Link>
            ) : null}
            {!hasQuoteLink ? (
              <Link href="/bulk-quote">Request a Quote <ArrowRight aria-hidden /></Link>
            ) : null}
          </div>
        </div>
        {boards.length ? (
          <ul className={styles.housePlates}>
            {boards.map((p) => (<li key={p.id}><ProductCard product={p} /></li>))}
          </ul>
        ) : null}
      </div>
    </section>
  );
}

export function TrustHighlights() {
  const items = [
    { title: "Premium quality", text: "Carefully selected gifts and materials." },
    { title: "Bespoke branding", text: "Personalisation and packaging made to fit." },
    { title: "Reliable delivery", text: "Pan-India dispatch you can count on." },
    { title: "Dedicated support", text: "Guidance for every order, large or small." },
  ];
  return (
    <section className={styles.trustSection} aria-label="Service highlights">
      <div className="shell">
        <ul className={styles.trustGrid}>
          {items.map((item) => (
            <li key={item.title} className={styles.trustItem}>
              <span className={styles.trustMark} aria-hidden="true" />
              <div>
                <p className={styles.trustTitle}>{item.title}</p>
                <p className={styles.trustText}>{item.text}</p>
              </div>
            </li>
          ))}
        </ul>
      </div>
    </section>
  );
}

export function WeddingCelebration() {
  return (
    <section className={`${styles.section} ${styles.featureSection}`} aria-labelledby="celebration-heading">
      <div className={`shell ${styles.featureGrid}`}>
        <div className={styles.featureMedia}>
          <Image src="/images/wedding-celebrations-hamper.jpg" alt="Luxury champagne-gold wedding and celebration gift hamper with flutes, candles, truffles, and silk ribbons" fill sizes="(max-width: 960px) 100vw, 50vw" className={styles.featureImage} />
        </div>
        <div className={styles.featureCopy}>
          <p className={styles.eyebrow}>Wedding &amp; Celebrations</p>
          <h2 id="celebration-heading" className={styles.h2}>For moments worth remembering.</h2>
          <p className={styles.headCopy}>From weddings and festivals to milestones and personal celebrations, we curate gifts that feel thoughtful, beautiful, and deeply personal.</p>
          <ul className={styles.featurePoints}>
            {['Wedding & festive gifting', 'Personalised keepsakes', 'Elegant packaging', 'Pan-India delivery'].map((p) => (
              <li key={p} className={styles.featurePoint}><span className={styles.trustMark} aria-hidden="true" />{p}</li>
            ))}
          </ul>
          <div className={styles.featureActions}>
            <Link href="/products?category=gifts" className={styles.trailCta}>Explore Gift Collections <ArrowRight aria-hidden /></Link>
            <Link href="/bulk-quote" className={styles.secondaryCta}>Request a Quote</Link>
          </div>
        </div>
      </div>
    </section>
  );
}

export function FranchiseOpportunity() {
  return (
    <section className={styles.section} aria-labelledby="franchise-opportunity-heading">
      <div className={`shell ${styles.franchiseBand}`}>
        <div className={styles.franchiseContent}>
          <div className={styles.franchiseCopy}>
            <p className={styles.franchiseEyebrow}>Business Opportunities</p>
            <h2 id="franchise-opportunity-heading" className={styles.h2}>Grow with HSP Mart as a franchise partner</h2>
            <p className={styles.franchiseLead}>Bring HSP Mart&apos;s corporate gifting and office supplies to your city with a structured partner programme, operational support, and a trusted B2B catalogue.</p>
          </div>
          <div className={styles.franchiseActions}>
            <Link href="/join" className={styles.franchiseCta} data-testid="home-franchise-cta">Explore Franchise Opportunities</Link>
            <p className={styles.franchiseNote}>For business partners and entrepreneurs.</p>
          </div>
        </div>
        <div className={styles.franchiseMedia}>
          <Image
            src="/images/franchise-editorial-display.jpg"
            alt="Curated corporate gift hampers, champagne-gold packaging, and executive leather stationery display"
            fill
            sizes="(max-width: 1024px) 100vw, 440px"
            className={styles.franchiseImage}
          />
        </div>
      </div>
    </section>
  );
}

export function CloseContact() {
  const { phone, email } = company.contact;
  const c = home.close;
  return (
    <section className={styles.close} aria-labelledby="close-heading">
      <div className={`shell ${styles.closeGrid}`}>
        <h2 id="close-heading" className={styles.closeTitle}>{c.title}</h2>
        <div className={styles.closeActions}>
          <Link href={c.cta.href} className={styles.closePrimary}>{c.cta.label}</Link>
          {phone ? (<a href={`tel:${phone.replace(/\s+/g, "")}`} className={styles.closeLine}><Phone aria-hidden /> {phone}</a>) : null}
          {email ? (<a href={`mailto:${email}`} className={styles.closeLine}><Mail aria-hidden /> {email}</a>) : null}
          <p className={styles.closeLine}><MapPin aria-hidden /> {c.address}</p>
        </div>
      </div>
    </section>
  );
}
