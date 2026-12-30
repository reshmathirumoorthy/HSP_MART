import type { ReactNode } from "react";
import styles from "./portal-ui.module.css";

export const inputCls = styles.input;
export const btnCls = styles.button;
export const btnGhostCls = styles.buttonGhost;

export function Flash({ error, ok }: { error?: string; ok?: string }) {
  if (!error && !ok) return null;
  return error ? (
    <p data-testid="flash-error" role="alert" className={`${styles.flash} ${styles.flashError}`}>
      {error}
    </p>
  ) : (
    <p data-testid="flash-ok" role="status" className={`${styles.flash} ${styles.flashOk}`}>
      {ok}
    </p>
  );
}

export function Badge({
  children,
  tone = "neutral",
  testId,
}: {
  children: ReactNode;
  tone?: "neutral" | "warn" | "good";
  testId?: string;
}) {
  const tones = {
    neutral: styles.badgeNeutral,
    warn: styles.badgeWarn,
    good: styles.badgeGood,
  };
  return (
    <span data-testid={testId} className={`${styles.badge} ${tones[tone]}`}>
      {children}
    </span>
  );
}

export function Card({
  title,
  subtitle,
  action,
  children,
}: {
  title?: string;
  subtitle?: string;
  action?: ReactNode;
  children: ReactNode;
}) {
  return (
    <section className={styles.card}>
      {(title || subtitle || action) && (
        <header className={styles.cardHead}>
          <div className={styles.cardHeadCopy}>
            {title && <h2 className={styles.cardTitle}>{title}</h2>}
            {subtitle && <p className={styles.cardSubtitle}>{subtitle}</p>}
          </div>
          {action ? <div className={styles.cardAction}>{action}</div> : null}
        </header>
      )}
      {children}
    </section>
  );
}

export function Row({ label, value, testId }: { label: string; value: ReactNode; testId?: string }) {
  return (
    <div className={styles.row}>
      <dt className={styles.rowLabel}>{label}</dt>
      <dd data-testid={testId} className={styles.rowValue}>
        {value}
      </dd>
    </div>
  );
}
