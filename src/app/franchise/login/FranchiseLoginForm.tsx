"use client";

import { useActionState } from "react";
import { loginAction, type LoginState } from "@/app/login/actions";
import type { MessageKey } from "@/lib/i18n/dict";
import styles from "./franchise-login.module.css";

export function FranchiseLoginForm({
  next,
  m,
}: {
  next?: string;
  m: Record<MessageKey, string>;
}) {
  const [state, action, pending] = useActionState<LoginState, FormData>(loginAction, {
    step: "identify",
  });

  return (
    <form action={action} className={styles.form} data-testid="franchise-login-form" noValidate>
      <input type="hidden" name="portal" value="franchise" />
      {next && <input type="hidden" name="next" value={next} />}

      {state.step === "identify" ? (
        <>
          <label className={styles.label} htmlFor="franchise-identifier">
            {m["login.identifier"]}
          </label>
          <input
            id="franchise-identifier"
            name="identifier"
            type="text"
            autoComplete="username"
            inputMode="email"
            required
            defaultValue={state.identifier ?? ""}
            placeholder="you@company.com or 98xxxxxxxx"
            className={styles.input}
            aria-describedby={state.error ? "franchise-auth-error" : undefined}
          />
          <div className={styles.actions}>
            <button
              type="submit"
              name="intent"
              value="request"
              className={styles.button}
              disabled={pending}
            >
              {pending ? m["login.sending"] : m["login.send"]}
            </button>
          </div>
        </>
      ) : (
        <>
          <p className={styles.notice} role="status">
            {m["login.sent"]} <span className={styles.identifier}>{state.display}</span>.
          </p>
          {state.devCode && (
            <p data-testid="dev-otp" className={styles.devCode}>
              Development code: <code className="font-semibold">{state.devCode}</code>
            </p>
          )}

          <label className={styles.label} htmlFor="franchise-code">
            {m["login.code"]}
          </label>
          <input
            id="franchise-code"
            name="code"
            type="text"
            inputMode="numeric"
            autoComplete="one-time-code"
            pattern="[0-9]*"
            maxLength={6}
            required
            className={`${styles.input} ${styles.inputCode}`}
            aria-describedby={state.error ? "franchise-auth-error" : undefined}
          />
          <input type="hidden" name="identifier" value={state.identifier} />
          <div className={styles.actions}>
            <button
              type="submit"
              name="intent"
              value="verify"
              className={styles.button}
              disabled={pending}
            >
              {pending ? m["login.verifying"] : m["login.submit"]}
            </button>
            <button
              type="submit"
              name="intent"
              value="resend"
              className={`${styles.button} ${styles.buttonSecondary}`}
              disabled={pending}
            >
              {m["franchise.code.resend"]}
            </button>
          </div>
        </>
      )}

      {state.notice && (
        <p role="status" className={styles.notice}>
          {state.notice}
        </p>
      )}
      {state.error && (
        <p
          id="franchise-auth-error"
          role="alert"
          data-testid="form-error"
          className={styles.error}
        >
          {state.error}
        </p>
      )}
    </form>
  );
}
