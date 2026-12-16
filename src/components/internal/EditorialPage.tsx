import type { ReactNode } from "react";
import styles from "./editorial-page.module.css";

type PageHeroProps = {
  eyebrow?: ReactNode;
  title: ReactNode;
  lead?: ReactNode;
  meta?: ReactNode;
  actions?: ReactNode;
  aside?: ReactNode;
  compact?: boolean;
  className?: string;
};

/**
 * Shared editorial page opening for internal storefront routes.
 * It is intentionally separate from the frozen homepage components.
 */
export function PageHero({
  eyebrow,
  title,
  lead,
  meta,
  actions,
  aside,
  compact,
  className,
}: PageHeroProps) {
  return (
    <section
      className={[styles.hero, compact ? styles.heroCompact : "", className ?? ""]
        .filter(Boolean)
        .join(" ")}
      data-nav-surface="dark"
    >
      <div className={styles.heroInner} data-layout={aside ? "split" : "single"}>
        <div className={styles.heroCopy}>
          {eyebrow ? (
            <p className={styles.eyebrow}>
              <span className={styles.eyebrowRule} aria-hidden="true" />
              {eyebrow}
            </p>
          ) : null}
          <h1 className={styles.heroTitle}>{title}</h1>
          {lead ? <div className={styles.heroLead}>{lead}</div> : null}
          {meta ? <div className={styles.heroMeta}>{meta}</div> : null}
          {actions ? <div className={styles.heroActions}>{actions}</div> : null}
        </div>
        {aside ? <div className={styles.heroAside}>{aside}</div> : null}
      </div>
    </section>
  );
}

type SectionHeaderProps = {
  eyebrow?: ReactNode;
  title: ReactNode;
  description?: ReactNode;
  action?: ReactNode;
  className?: string;
};

export function SectionHeader({
  eyebrow,
  title,
  description,
  action,
  className,
}: SectionHeaderProps) {
  return (
    <header className={[styles.sectionHeader, className ?? ""].filter(Boolean).join(" ")}>
      <div className={styles.sectionHeaderCopy}>
        {eyebrow ? <p className={styles.sectionEyebrow}>{eyebrow}</p> : null}
        <h2 className={styles.sectionTitle}>{title}</h2>
      </div>
      {description ? <p className={styles.sectionDescription}>{description}</p> : null}
      {action ? <div className={styles.sectionAction}>{action}</div> : null}
    </header>
  );
}

type SurfacePanelProps = {
  title?: ReactNode;
  eyebrow?: ReactNode;
  action?: ReactNode;
  children: ReactNode;
  tone?: "paper" | "ivory" | "dark";
  className?: string;
};

export function SurfacePanel({
  title,
  eyebrow,
  action,
  children,
  tone = "paper",
  className,
}: SurfacePanelProps) {
  return (
    <section
      className={[styles.panel, className ?? ""].filter(Boolean).join(" ")}
      data-tone={tone}
    >
      {title || eyebrow || action ? (
        <header className={styles.panelHeader}>
          <div>
            {eyebrow ? <p className={styles.panelEyebrow}>{eyebrow}</p> : null}
            {title ? <h3 className={styles.panelTitle}>{title}</h3> : null}
          </div>
          {action ? <div className={styles.panelAction}>{action}</div> : null}
        </header>
      ) : null}
      <div className={styles.panelBody}>{children}</div>
    </section>
  );
}

type FactRowProps = {
  label: ReactNode;
  children: ReactNode;
};

export function FactRow({ label, children }: FactRowProps) {
  return (
    <div className={styles.factRow}>
      <dt className={styles.factLabel}>{label}</dt>
      <dd className={styles.factValue}>{children}</dd>
    </div>
  );
}
