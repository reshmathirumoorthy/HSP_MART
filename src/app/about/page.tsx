import type { Metadata } from "next";
import Image from "next/image";
import Link from "next/link";
import { ArrowRight, Gift, PackageCheck, ShoppingBag, Sparkles } from "lucide-react";
import { company } from "@/data/company";
import { loadSiteData } from "@/lib/siteData.server";
import { siteUrl } from "@/lib/siteData";
import { JsonLd } from "@/components/seo/JsonLd";
import { breadcrumbJsonLd, organizationJsonLd } from "@/lib/seo";
import styles from "./AboutPage.module.css";

export async function generateMetadata(): Promise<Metadata> {
  await loadSiteData();
  return {
    title: "About",
    description: company.tagline,
    openGraph: {
      title: `About | ${company.companyName}`,
      description: company.description,
      url: "/about",
      siteName: company.companyName,
      type: "website",
    },
  };
}

const PORTFOLIO_PILLARS = [
  {
    index: "01",
    title: "Corporate & Occasion Gifting",
    description:
      "Curated hampers and gift sets for corporate milestones, festive celebrations, weddings, and personal occasions.",
    href: "/products?category=gifts",
    cta: "Explore gifting",
    image: "/images/heroes/hero-corporate-gifts.jpg",
    alt: "Bespoke matte-black and espresso corporate gift hampers finished with champagne-gold satin ribbons",
  },
  {
    index: "02",
    title: "Presentation Boards",
    description:
      "Magnetic whiteboards, notice and chalk boards, easel stands, and meeting essentials for workspaces and institutions.",
    href: "/products?category=presentation",
    cta: "Explore boards",
    image: "/images/heroes/hero-boards-presentation.jpg",
    alt: "Executive walnut boardroom featuring frameless glass magnetic and freestanding presentation boards",
  },
  {
    index: "03",
    title: "Office Essentials",
    description:
      "Everyday stationery, notebooks, desk accessories, and writing instruments composed for refined workspaces.",
    href: "/products?category=office",
    cta: "Explore office essentials",
    image: "/images/heroes/hero-products-collection.jpg",
    alt: "Executive walnut desk arranged with leather notebooks, gold-nibbed fountain pens, and desk accessories",
  },
  {
    index: "04",
    title: "Custom Products & Branding",
    description:
      "Selected gifts, platters, and packaging tailored with company logos, personal names, and bespoke presentation.",
    href: "/products?category=custom",
    cta: "Explore customisation",
    image: "/images/about/about-custom-branding.jpg",
    alt: "Velvet-lined espresso presentation box with grained leather journal, fountain pen, and brass wax seal craft",
  },
] as const;

const COMMITMENT_VALUES = [
  {
    index: "01",
    title: "Carefully curated collections",
    copy: "Every gift hamper, board, and workspace essential is selected to balance visual refinement with everyday utility.",
  },
  {
    index: "02",
    title: "Thoughtful presentation",
    copy: "From rigid gift boxes and satin ribbons to finished platters, every piece is prepared so it arrives ready to present.",
  },
  {
    index: "03",
    title: "Personalization and custom branding",
    copy: "Selected items and packaging can be tailored with names, company logos, and bespoke notes for memorable corporate and personal gifting.",
  },
  {
    index: "04",
    title: "Support for individual and business orders",
    copy: "Whether ordering a single gift for a personal milestone or coordinating bulk quantities for teams and events, our catalogue supports both seamlessly.",
  },
] as const;

const SHOPPING_FALLBACK = [
  {
    id: "everyday",
    name: "Everyday Shopping",
    description: "Single-unit and small-quantity purchases for personal and desk use.",
  },
  {
    id: "bulk",
    name: "Bulk Orders",
    description: "Request a quote for larger quantities for teams, offices and events.",
  },
  {
    id: "customization",
    name: "Customization",
    description: "Selected products can be branded with a logo, name or packaging options.",
  },
  {
    id: "corporate",
    name: "Corporate Gifting",
    description: "Gift sets and kits for employees, clients and occasions.",
  },
] as const;

function shopMetaFor(name: string, index: number) {
  const key = name.toLowerCase();
  if (key.includes("bulk")) {
    return { Icon: PackageCheck, href: "/bulk-quote", cta: "Request a quote" };
  }
  if (key.includes("custom")) {
    return { Icon: Sparkles, href: "/products?customizable=1", cta: "Browse customisable" };
  }
  if (key.includes("corporate") || key.includes("gift")) {
    return {
      Icon: Gift,
      href: "/products?category=gifts&subcategory=Corporate%20Gifting",
      cta: "Explore corporate gifts",
    };
  }
  if (key.includes("everyday") || index === 0) {
    return { Icon: ShoppingBag, href: "/products", cta: "Browse catalogue" };
  }
  return { Icon: ShoppingBag, href: "/products", cta: "Explore products" };
}

export default async function AboutPage() {
  await loadSiteData();

  const legalName = company.legalName || "HSP Office Basics Private Limited";
  const brandName = company.companyName || "HSP Mart";
  const services =
    Array.isArray(company.services) && company.services.length > 0
      ? company.services
      : SHOPPING_FALLBACK;
  const categories =
    Array.isArray(company.categories) && company.categories.length > 0
      ? company.categories
      : [
          "Gifting",
          "Custom Products",
          "Presentation",
          "Stationery",
          "Office Essentials",
          "Desk & Accessories",
          "Writing Instruments",
        ];

  return (
    <div className={styles.page} data-nav-surface="dark" data-about-canvas="dark">
      <JsonLd data={organizationJsonLd()} />
      <JsonLd
        data={breadcrumbJsonLd([
          { name: "Home", url: `${siteUrl()}/` },
          { name: "About", url: `${siteUrl()}/about` },
        ])}
      />

      {/* Section 1 — Editorial About Hero */}
      <section className={styles.hero} aria-labelledby="about-hero-heading">
        <div className={styles.shell}>
          <div className={styles.heroGrid}>
            <div className={styles.heroCopy}>
              <p className={styles.eyebrow}>
                <span className={styles.eyebrowRule} aria-hidden="true" />
                Our Story
              </p>
              <h1 id="about-hero-heading" className={styles.heroTitle}>
                Thoughtful Gifting.
                <span className={styles.heroTitleAccent}>Exceptional Experiences.</span>
              </h1>
              <p className={styles.heroIntro}>
                {company.description ||
                  `${brandName} is the online storefront of ${legalName}. We curate and hand-pack corporate, festive, wedding and occasion gifts, and supply presentation boards and office essentials alongside them.`}
              </p>
              <div className={styles.heroDivider} aria-hidden="true" />
              <p className={styles.heroSupport}>
                Designed for individual orders and structured for bulk corporate
                requirements—with custom logo branding, curated packaging, and cohesive
                presentation across every collection.
              </p>
            </div>

            <div className={styles.heroVisual}>
              <div className={styles.heroFrame}>
                <Image
                  src="/images/about/about-hero-atelier.jpg"
                  alt="HSP Mart gifting atelier table with ivory and espresso gift boxes, champagne satin ribbon, brass shears, leather journal, and white roses"
                  fill
                  priority
                  sizes="(max-width: 900px) 100vw, 44vw"
                  className={styles.heroImage}
                />
              </div>
              <p className={styles.heroCaption}>HSP Mart · The Atelier</p>
            </div>
          </div>
        </div>
      </section>

      {/* Section 2 — Who We Are */}
      <section className={styles.purposeSection} aria-labelledby="about-purpose-heading">
        <div className={styles.shell}>
          <div className={styles.purposeGrid}>
            <div className={styles.purposeLeft}>
              <p className={styles.sectionEyebrow}>Our Purpose</p>
              <h2 id="about-purpose-heading" className={styles.sectionTitle}>
                Who We Are
              </h2>
              <p className={styles.purposeRule}>{legalName}</p>
            </div>

            <div className={styles.purposeRight}>
              <p className={styles.purposeBody}>
                <strong>{brandName}</strong> is the online storefront of{" "}
                <strong>{legalName}</strong>. We bring together corporate, festive, wedding,
                and occasion gifting alongside presentation boards and everyday office
                essentials under one curated house.
              </p>
              <p className={styles.purposeSub}>
                {company.businessType
                  ? `${company.businessType}. `
                  : "Corporate and occasion gifting, presentation boards and office supplies — retail and bulk. "}
                Individuals can order single pieces directly online, while businesses and
                teams can request bulk quotations with custom logo branding and bespoke
                packaging tailored to their occasion.
              </p>
              <div className={styles.categoryStrip} aria-label="Catalogue categories">
                {categories.map((cat) => (
                  <span key={cat} className={styles.categoryTag}>
                    {cat}
                  </span>
                ))}
              </div>
            </div>
          </div>
        </div>
      </section>

      {/* Section 3 — What We Bring Together */}
      <section className={styles.portfolioSection} aria-labelledby="about-portfolio-heading">
        <div className={styles.shell}>
          <header className={styles.sectionHead}>
            <div>
              <p className={styles.sectionEyebrow}>The Portfolio</p>
              <h2 id="about-portfolio-heading" className={styles.sectionTitle}>
                What We Bring Together
              </h2>
            </div>
            <p className={styles.sectionLead}>
              Four distinct pillars united by consistent presentation—spanning bespoke
              gifting, boardroom tools, office essentials, and tailored branding.
            </p>
          </header>

          <ul className={styles.pillarGrid}>
            {PORTFOLIO_PILLARS.map((pillar) => (
              <li key={pillar.title}>
                <Link href={pillar.href} className={styles.pillarCard}>
                  <div className={styles.pillarMedia}>
                    <Image
                      src={pillar.image}
                      alt={pillar.alt}
                      fill
                      sizes="(max-width: 640px) 100vw, (max-width: 1120px) 50vw, 25vw"
                      className={styles.pillarImage}
                    />
                  </div>
                  <div className={styles.pillarBody}>
                    <span className={styles.pillarIndex}>{pillar.index}</span>
                    <h3 className={styles.pillarTitle}>{pillar.title}</h3>
                    <p className={styles.pillarDesc}>{pillar.description}</p>
                    <span className={styles.pillarLink}>
                      {pillar.cta} <ArrowRight aria-hidden="true" />
                    </span>
                  </div>
                </Link>
              </li>
            ))}
          </ul>
        </div>
      </section>

      {/* Section 4 — How You Can Shop */}
      <section className={styles.shopSection} aria-labelledby="about-services-heading">
        <div className={styles.shell}>
          <header className={styles.sectionHead}>
            <div>
              <p className={styles.sectionEyebrow}>Ways to Order</p>
              <h2 id="about-services-heading" className={styles.sectionTitle}>
                How You Can Shop
              </h2>
            </div>
            <p className={styles.sectionLead}>
              Flexible ordering pathways designed for single personal gifts, office
              replenishment, branded merchandise, and large corporate dispatches.
            </p>
          </header>

          <ul className={styles.shopGrid}>
            {services.map((service, index) => {
              const { Icon, href, cta } = shopMetaFor(service.name, index);
              return (
                <li key={service.id} className={styles.shopCard}>
                  <div className={styles.shopCardTop}>
                    <span className={styles.shopIconWrap} aria-hidden="true">
                      <Icon />
                    </span>
                    <span className={styles.shopNum}>0{index + 1}</span>
                  </div>
                  <h3 className={styles.shopTitle}>{service.name}</h3>
                  <p className={styles.shopDesc}>{service.description}</p>
                  <Link href={href} className={styles.shopCta}>
                    {cta} <ArrowRight aria-hidden="true" />
                  </Link>
                </li>
              );
            })}
          </ul>
        </div>
      </section>

      {/* Section 5 — Our Commitment */}
      <section className={styles.commitmentSection} aria-labelledby="about-commitment-heading">
        <div className={styles.shell}>
          <div className={styles.commitmentGrid}>
            <div className={styles.commitmentIntro}>
              <p className={styles.sectionEyebrow}>Our Commitment</p>
              <h2 id="about-commitment-heading" className={styles.sectionTitle}>
                Every Detail, Thoughtfully Considered.
              </h2>
              <p className={styles.commitmentQuote}>
                Gifting and workspace presentation leave a lasting impression. We focus on
                material quality, refined finishing, and dependable coordination from
                selection to dispatch.
              </p>
            </div>

            <ol className={styles.commitmentList}>
              {COMMITMENT_VALUES.map((item) => (
                <li key={item.index} className={styles.commitmentItem}>
                  <span className={styles.commitmentNo}>{item.index}</span>
                  <div>
                    <h3 className={styles.commitmentItemTitle}>{item.title}</h3>
                    <p className={styles.commitmentItemCopy}>{item.copy}</p>
                  </div>
                </li>
              ))}
            </ol>
          </div>
        </div>
      </section>

      {/* Section 6 — Company Information */}
      <section className={styles.legalSection} aria-labelledby="about-legal-heading">
        <div className={styles.shell}>
          <div className={styles.legalBar}>
            <div>
              <p className={styles.sectionEyebrow}>Company Information</p>
              <h2 id="about-legal-heading" className={styles.legalName}>
                {legalName}
              </h2>
            </div>

            <p className={styles.legalText}>
              {brandName} is the online storefront of {legalName}.
            </p>

            <div className={styles.legalMeta}>
              {company.contact?.email ? (
                <a href={`mailto:${company.contact.email}`} className={styles.legalLink}>
                  {company.contact.email}
                </a>
              ) : null}
              {company.contact?.phone ? (
                <a
                  href={`tel:${company.contact.phone.replace(/\s+/g, "")}`}
                  className={styles.legalLink}
                >
                  {company.contact.phone}
                </a>
              ) : null}
            </div>
          </div>
        </div>
      </section>

      {/* Section 7 — Final CTA */}
      <section className={styles.ctaSection} aria-labelledby="about-cta-heading">
        <div className={styles.shell}>
          <div className={styles.ctaPanel}>
            <p className={styles.sectionEyebrow}>Begin With HSP Mart</p>
            <h2 id="about-cta-heading" className={styles.ctaTitle}>
              Let&apos;s Make Every Gift Meaningful.
            </h2>
            <p className={styles.ctaCopy}>
              Explore our curated collections or connect with us for a gifting solution
              tailored to your needs.
            </p>
            <div className={styles.ctaActions}>
              <Link href="/products" className={styles.btnPrimary}>
                Explore Collections <ArrowRight aria-hidden="true" />
              </Link>
              <Link href="/bulk-quote" className={styles.btnSecondary}>
                Request a Bulk Quote
              </Link>
              <Link href="/contact" className={styles.btnOutline}>
                Contact Us
              </Link>
            </div>
          </div>
        </div>
      </section>
    </div>
  );
}
