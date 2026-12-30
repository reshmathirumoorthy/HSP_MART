"use client";

import { useActionState } from "react";
import { loginAction, type LoginState } from "./actions";
import type { MessageKey } from "@/lib/i18n/dict";
import styles from "./login.module.css";

export function LoginForm({ next, m }: { next?: string; m: Record<MessageKey, string> }) {
  const [state, action, pending] = useActionState<LoginState, FormData>(loginAction, {
    step: "identify",
  });

  return (
    <form action={action} className={styles.form} noValidate>
      {next && <input type="hidden" name="next" value={next} />}

      {state.step === "identify" ? (
        <>
          <label className={styles.field}>
            <span className={styles.label}>{m["login.identifier"]}</span>
            <input
              name="identifier"
              autoComplete="username"
              required
              defaultValue={state.step === "identify" ? state.identifier ?? "" : undefined}
              className={styles.input}
              placeholder="you@company.com or 98xxxxxxxx"
            />
          </label>
          <input type="hidden" name="intent" value="request" />
          <button className={styles.button} disabled={pending}>
            {pending ? m["login.sending"] : m["login.send"]}
          </button>
        </>
      ) : (
        <>
          <p className={styles.notice}>
            {m["login.sent"]} <strong>{state.display}</strong>.
          </p>
          {state.devCode && (
            <p
              data-testid="dev-otp"
              className={styles.devCode}
            >
              Development code: <code>{state.devCode}</code>
            </p>
          )}
          <label className={styles.field}>
            <span className={styles.label}>{m["login.code"]}</span>
            <input
              name="code"
              inputMode="numeric"
              autoComplete="one-time-code"
              maxLength={6}
              required
              className={`${styles.input} ${styles.inputCode}`}
            />
          </label>
          <input type="hidden" name="intent" value="verify" />
          <button className={styles.button} disabled={pending}>
            {pending ? m["login.verifying"] : m["login.submit"]}
          </button>
        </>
      )}

      {state.notice && (
        <p role="status" className={styles.status}>
          {state.notice}
        </p>
      )}

      {state.error && (
        <p role="alert" data-testid="form-error" className={styles.error}>
          {state.error}
        </p>
      )}
    </form>
  );
}
