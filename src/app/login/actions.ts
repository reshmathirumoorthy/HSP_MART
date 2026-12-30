"use server";

import { cookies } from "next/headers";
import { redirect } from "next/navigation";
import { revalidatePath } from "next/cache";
import { LANG_COOKIE, MESSAGES, type MessageKey } from "@/lib/i18n/dict";
import { api, ApiError, BACKEND_URL } from "@/lib/api";
import {
  canEnter,
  FRANCHISE_ROLES,
  homeFor,
  safeFranchisePath,
  safeInternalPath,
  SESSION_COOKIE,
  type Role,
} from "@/lib/auth/token";

export type LoginState =
  | { step: "identify"; identifier?: string; error?: string; notice?: string }
  | { step: "verify"; identifier: string; display: string; devCode?: string; error?: string; notice?: string };

type AuthMessages = Record<MessageKey, string>;

const EMAIL = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;
const CODE = /^\d{6}$/;

async function authMessages(): Promise<AuthMessages> {
  const lang = (await cookies()).get(LANG_COOKIE)?.value;
  return MESSAGES[lang === "hi" ? "hi" : "en"];
}

function field(form: FormData, key: string): string {
  const raw = form.get(key);
  return typeof raw === "string" ? raw.trim() : "";
}

/** Mirrors the backend's email / 10-digit mobile rule so bad input never reaches the OTP service. */
function validIdentifier(raw: string): boolean {
  const value = raw.trim().toLowerCase();
  if (EMAIL.test(value)) return value.length <= 254;
  const digits = value.replace(/\D/g, "");
  const local = /^(91|0)(?=\d{10}$)/.test(digits) ? digits.slice(2) : digits;
  return /^[6-9]\d{9}$/.test(local);
}

function validCode(raw: string): boolean {
  return CODE.test(raw.replace(/[\s-]/g, ""));
}

function errorDetail(data: unknown): string | undefined {
  if (!data || typeof data !== "object") return undefined;
  const detail = (data as { detail?: unknown }).detail;
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail)) {
    const first = detail[0];
    if (first && typeof first === "object" && typeof (first as { msg?: unknown }).msg === "string") {
      return (first as { msg: string }).msg;
    }
  }
  return undefined;
}

/** The backend issues the session cookie; copy it onto this response so the browser keeps it. */
async function adoptSessionCookie(res: Response) {
  // Verify first deletes any previous session, so the response carries two `hsp_session` cookies:
  // an empty Max-Age=0 deletion followed by the real one. Pick the non-empty replacement only.
  const raw = res.headers
    .getSetCookie()
    .filter((c) => c.startsWith(`${SESSION_COOKIE}=`))
    .find((c) => c.slice(SESSION_COOKIE.length + 1).split(";")[0].length > 0 && !/max-age=0/i.test(c));
  if (!raw) return;
  const token = raw.split(";")[0].slice(SESSION_COOKIE.length + 1);
  const expires = /expires=([^;]+)/i.exec(raw)?.[1];
  (await cookies()).set(SESSION_COOKIE, token, {
    httpOnly: true,
    secure: process.env.NODE_ENV === "production",
    sameSite: "lax",
    path: "/",
    expires: expires ? new Date(expires) : undefined,
  });
}

async function requestCode(identifier: string, m: AuthMessages): Promise<LoginState> {
  try {
    const r = await api.post<{ identifier: string; devCode: string | null }>("/auth/otp", { identifier });
    return {
      step: "verify",
      identifier: r.identifier,
      display: r.identifier,
      devCode: r.devCode ?? undefined,
    };
  } catch (e) {
    if (e instanceof ApiError) {
      return {
        step: "identify",
        identifier,
        error: e.status === 429 ? e.message || m["auth.error.rateLimit"] : e.message,
      };
    }
    console.error("[auth] Failed to request sign-in code:", e);
    return {
      step: "identify",
      identifier,
      error: m["auth.error.generic"],
    };
  }
}

async function resendCode(
  prev: Extract<LoginState, { step: "verify" }>,
  form: FormData,
  m: AuthMessages,
): Promise<LoginState> {
  const identifier = field(form, "identifier") || prev.identifier;
  if (!validIdentifier(identifier)) return { ...prev, error: m["auth.error.identifier"] };
  try {
    const r = await api.post<{ identifier: string; devCode: string | null }>("/auth/otp", { identifier });
    return {
      ...prev,
      identifier: r.identifier,
      display: r.identifier,
      devCode: r.devCode ?? undefined,
      notice: m["auth.notice.resent"],
      error: undefined,
    };
  } catch (e) {
    if (e instanceof ApiError) {
      return {
        ...prev,
        error: e.status === 429 ? e.message || m["auth.error.rateLimit"] : e.message,
      };
    }
    console.error("[auth] Failed to resend sign-in code:", e);
    return {
      ...prev,
      error: m["auth.error.generic"],
    };
  }
}

export async function loginAction(prev: LoginState, form: FormData): Promise<LoginState> {
  const m = await authMessages();
  const intent = field(form, "intent");
  const identifier = field(form, "identifier");

  if (intent === "request" || prev.step === "identify") {
    if (!validIdentifier(identifier)) {
      return { step: "identify", identifier, error: m["auth.error.identifier"] };
    }
    return requestCode(identifier, m);
  }

  if (prev.step !== "verify") {
    return { step: "identify", identifier, error: m["auth.error.generic"] };
  }

  if (intent === "resend") return resendCode(prev, form, m);

  const code = field(form, "code").replace(/[\s-]/g, "");
  if (!validCode(code)) return { ...prev, error: m["auth.error.code"] };

  let res: Response;
  try {
    res = await fetch(`${BACKEND_URL}/api/auth/verify`, {
      method: "POST",
      headers: { "content-type": "application/json", "x-hsp-client": "storefront" },
      body: JSON.stringify({ identifier: prev.identifier, code }),
      cache: "no-store",
    });
  } catch (e) {
    console.error("[auth] Failed to verify sign-in code:", e);
    return { ...prev, error: m["auth.error.generic"] };
  }
  const data: unknown = await res.json().catch(() => ({}));
  if (!res.ok) {
    const message = errorDetail(data);
    return {
      ...prev,
      error: res.status === 429 ? message || m["auth.error.rateLimit"] : message || m["auth.error.generic"],
    };
  }

  // The role comes from the backend session verification response, never from the form or JWT.
  const role = (data as { role?: Role }).role;
  if (!role) return { ...prev, error: m["auth.error.generic"] };
  await adoptSessionCookie(res);

  // Carry a language chosen before sign-in into the profile.
  const lang = (await cookies()).get(LANG_COOKIE)?.value;
  if (lang === "en" || lang === "hi") await api.post("/me/locale", { locale: lang }).catch(() => {});

  if (field(form, "portal") === "franchise") {
    const next = safeFranchisePath(form.get("next"));
    const destination =
      next && next.split("?")[0] !== "/franchise/login" && FRANCHISE_ROLES.includes(role)
        ? next
        : homeFor(role);
    redirect(destination);
  }

  const next = safeInternalPath(form.get("next"));
  redirect(next && canEnter(role, next) ? next : homeFor(role));
}

export async function logoutAction() {
  await api.post("/auth/logout").catch(() => {});
  // delete() uses the same host-only path="/" cookie, so it clears the real hsp_session.
  (await cookies()).delete(SESSION_COOKIE);
  // Purge the client router cache too; otherwise a previously visited /account entry can be
  // replayed after sign-out and still show the signed-in user.
  revalidatePath("/", "layout");
  redirect("/");
}
