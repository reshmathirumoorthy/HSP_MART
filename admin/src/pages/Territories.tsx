import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { api, when } from "../api";
import { Badge, btn, btnGhost, Card, ErrorText, Field, input, Loading, PageTitle, useAction } from "../ui";

type Territory = {
  id: string;
  name: string;
  state: string;
  district: string;
  city: string;
  status: string;
  partnerId: string | null;
  createdAt: string;
  updatedAt: string;
  partnerCode: string | null;
  partnerStatus: string | null;
  partnerType: string | null;
  partnerName: string | null;
  partnerEmail: string | null;
  partnerPhone: string | null;
  partnerCity: string | null;
  partnerState: string | null;
  partnerKycVerifiedAt: string | null;
};

type Franchise = {
  id: string;
  code: string;
  status: string;
  name: string | null;
  email: string | null;
  phone: string | null;
  city: string | null;
  state: string | null;
  kycVerifiedAt: string | null;
};

type Form = { name: string; state: string; district: string; city: string; status: string };
const BLANK: Form = { name: "", state: "", district: "", city: "", status: "inactive" };
const KEY = [["territories"], ["franchise"], ["partners"]];
const FINANCE = ["hsp_admin", "hsp_finance"];

function validate(f: Form): string | null {
  if (!f.name.trim()) return "Territory name is required.";
  if (!f.state.trim()) return "State is required.";
  if (!f.district.trim()) return "District is required.";
  if (!f.city.trim()) return "City or service area is required.";
  if ([f.name, f.state, f.district, f.city].some((v) => v.trim().length > 120)) return "Fields must be 120 characters or fewer.";
  return null;
}

export default function Territories({ role }: { role: string }) {
  const canManage = FINANCE.includes(role);
  const [status, setStatus] = useState("all");
  const [state, setState] = useState("");
  const [district, setDistrict] = useState("");
  const [city, setCity] = useState("");
  const [search, setSearch] = useState("");
  const [form, setForm] = useState<Form>(BLANK);
  const [formError, setFormError] = useState<string | null>(null);

  const path = (() => {
    const params = new URLSearchParams();
    if (status !== "all") params.set("status", status);
    if (state.trim()) params.set("state", state.trim());
    if (district.trim()) params.set("district", district.trim());
    if (city.trim()) params.set("city", city.trim());
    if (search.trim()) params.set("search", search.trim());
    const suffix = params.toString();
    return `/admin/franchise/territories${suffix ? `?${suffix}` : ""}`;
  })();

  const q = useQuery({ queryKey: ["territories", path], queryFn: () => api<{ territories: Territory[] }>(path) });
  const apps = useQuery({
    queryKey: ["franchise"],
    queryFn: () => api<{ applications: Franchise[] }>("/admin/franchise/applications"),
    enabled: canManage,
  });
  const create = useAction("/admin/franchise/territories", KEY);
  const franchises = (apps.data?.applications ?? []).filter((a) => a.status === "active" && a.kycVerifiedAt);

  if (q.error) {
    return (
      <div className="space-y-3" data-testid="territories-error">
        <PageTitle>Territories</PageTitle>
        <ErrorText error={q.error} />
        <button className={btnGhost} data-testid="territories-retry" onClick={() => q.refetch()}>Retry</button>
      </div>
    );
  }
  if (q.isLoading || !q.data) return <div data-testid="territories-loading"><Loading /></div>;

  const territories = q.data.territories;

  return (
    <div className="space-y-6">
      <PageTitle>Territories</PageTitle>
      <p className="text-sm text-muted">Franchise service areas, assignments and availability. Territories are non-exclusive and a franchise may hold more than one.</p>

      {!canManage && <p className="text-sm text-bad">Only HSP admin and finance can manage territories.</p>}

      {canManage && (
        <Card title="Create territory" testId="territory-create-card">
          <form className="grid gap-3 sm:grid-cols-2 lg:grid-cols-5" data-testid="territory-create-form" onSubmit={(e) => {
            e.preventDefault();
            const error = validate(form);
            setFormError(error);
            if (error) return;
            create.run({ ...form, name: form.name.trim(), state: form.state.trim(), district: form.district.trim(), city: form.city.trim() },
              "Territory created");
          }}>
            <Field label="Territory name">
              <input aria-label="Territory name" data-testid="territory-create-name" className={input} maxLength={120} value={form.name}
                onChange={(e) => setForm({ ...form, name: e.target.value })} placeholder="e.g. West Nagpur" />
            </Field>
            <Field label="State">
              <input aria-label="State" data-testid="territory-create-state" className={input} maxLength={80} value={form.state}
                onChange={(e) => setForm({ ...form, state: e.target.value })} placeholder="e.g. MH" />
            </Field>
            <Field label="District">
              <input aria-label="District" data-testid="territory-create-district" className={input} maxLength={120} value={form.district}
                onChange={(e) => setForm({ ...form, district: e.target.value })} placeholder="e.g. Nagpur" />
            </Field>
            <Field label="City / service area">
              <input aria-label="City or service area" data-testid="territory-create-city" className={input} maxLength={120} value={form.city}
                onChange={(e) => setForm({ ...form, city: e.target.value })} placeholder="e.g. Nagpur" />
            </Field>
            <Field label="Status">
              <select aria-label="New territory status" data-testid="territory-create-status" className={input} value={form.status}
                onChange={(e) => setForm({ ...form, status: e.target.value })}>
                <option value="inactive">Inactive</option>
                <option value="active">Active</option>
              </select>
            </Field>
            <div className="sm:col-span-2 lg:col-span-5">
              {formError && <p role="alert" className="mb-2 text-sm text-bad" data-testid="territory-create-validation">{formError}</p>}
              <button className={btn} disabled={create.pending} data-testid="territory-create-submit">Create territory</button>
              <div className="mt-2">{create.feedback}</div>
            </div>
          </form>
        </Card>
      )}

      <Card title="Territory register" testId="territory-register" action={
        <div className="flex flex-wrap gap-2">
          <label className="text-xs text-muted">
            Status
            <select aria-label="Filter territories by status" className={`${input} ml-1 w-auto`} value={status} onChange={(e) => setStatus(e.target.value)}>
              <option value="all">All</option>
              <option value="active">Active</option>
              <option value="inactive">Inactive</option>
            </select>
          </label>
          <label className="text-xs text-muted">
            State
            <input aria-label="Filter by state" className={`${input} ml-1 w-28`} value={state} onChange={(e) => setState(e.target.value)} placeholder="MH" />
          </label>
          <label className="text-xs text-muted">
            District
            <input aria-label="Filter by district" className={`${input} ml-1 w-32`} value={district} onChange={(e) => setDistrict(e.target.value)} />
          </label>
          <label className="text-xs text-muted">
            City
            <input aria-label="Filter by city" className={`${input} ml-1 w-32`} value={city} onChange={(e) => setCity(e.target.value)} />
          </label>
          <label className="text-xs text-muted">
            Search
            <input aria-label="Search territories" className={`${input} ml-1 w-40`} value={search} onChange={(e) => setSearch(e.target.value)} placeholder="Name or franchise" />
          </label>
        </div>
      }>
        {!territories.length && <p className="text-sm text-muted" data-testid="territories-empty">No territories match these filters.</p>}
        <div className="space-y-3" data-testid="territory-list">
          {territories.map((t) => <TerritoryRow key={`${t.id}:${t.partnerId ?? "none"}`} territory={t} franchises={franchises} canManage={canManage} apps={apps} />)}
        </div>
      </Card>
    </div>
  );
}

function TerritoryRow({ territory: t, franchises, canManage, apps }: {
  territory: Territory;
  franchises: Franchise[];
  canManage: boolean;
  apps: { error: unknown };
}) {
  const [editing, setEditing] = useState(false);
  const [form, setForm] = useState({ name: t.name, state: t.state, district: t.district, city: t.city });
  const [editError, setEditError] = useState<string | null>(null);
  const [partnerId, setPartnerId] = useState(t.partnerId ?? "");
  const edit = useAction(`/admin/franchise/territories/${t.id}/edit`, KEY);
  const assign = useAction(`/admin/franchise/territories/${t.id}/assign`, KEY);
  const statusAction = useAction(`/admin/franchise/territories/${t.id}/status`, KEY);

  const contact = [t.partnerEmail, t.partnerPhone].filter(Boolean).join(" · ") || "No contact details";

  return (
    <section className="rounded-lg border border-line p-3" data-testid={`territory-row-${t.id}`}>
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0">
          <p className="font-medium">{t.name} <Badge>{t.status}</Badge></p>
          <p className="text-xs text-muted">{[t.city, t.district, t.state].filter(Boolean).join(", ")}</p>
          <p className="mt-1 text-xs text-muted">
            Assigned: {t.partnerCode ? `${t.partnerCode} · ${t.partnerName || contact} · ${t.partnerStatus || "status unknown"}` : "Unassigned"}
          </p>
          <p className="text-xs text-muted">Created {when(t.createdAt)} · Updated {when(t.updatedAt)}</p>
        </div>
        {canManage && (
          <div className="flex flex-wrap gap-2">
            <button className={btnGhost} data-testid={`territory-edit-toggle-${t.id}`} onClick={() => {
              setEditing(!editing);
              setEditError(null);
              setForm({ name: t.name, state: t.state, district: t.district, city: t.city });
            }}>{editing ? "Cancel edit" : "Edit details"}</button>
            <button className={btnGhost} data-testid={`territory-status-${t.id}`} disabled={statusAction.pending}
              onClick={() => {
                const next = t.status === "active" ? "inactive" : "active";
                const message = next === "inactive"
                  ? `Deactivate ${t.name}? Franchise users will stop seeing it as active.`
                  : `Activate ${t.name}? Confirm that its assignment is still valid.`;
                if (window.confirm(message)) statusAction.run({ status: next }, next === "active" ? "Territory activated" : "Territory deactivated");
              }}>{t.status === "active" ? "Deactivate" : "Activate"}</button>
          </div>
        )}
      </div>

      <div className="mt-2 space-y-1">{edit.feedback}{assign.feedback}{statusAction.feedback}</div>

      {canManage && editing && (
        <form className="mt-3 grid gap-3 sm:grid-cols-2 lg:grid-cols-4" data-testid={`territory-edit-form-${t.id}`} onSubmit={(e) => {
          e.preventDefault();
          const error = validate({ ...form, status: t.status });
          setEditError(error);
          if (error) return;
          edit.run(form, "Territory details saved");
        }}>
          <Field label="Territory name"><input aria-label="Edit territory name" className={input} maxLength={120} value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} /></Field>
          <Field label="State"><input aria-label="Edit state" className={input} maxLength={80} value={form.state} onChange={(e) => setForm({ ...form, state: e.target.value })} /></Field>
          <Field label="District"><input aria-label="Edit district" className={input} maxLength={120} value={form.district} onChange={(e) => setForm({ ...form, district: e.target.value })} /></Field>
          <Field label="City / service area"><input aria-label="Edit city or service area" className={input} maxLength={120} value={form.city} onChange={(e) => setForm({ ...form, city: e.target.value })} /></Field>
          <div className="sm:col-span-2 lg:col-span-4">
            {editError && <p role="alert" className="mb-2 text-sm text-bad" data-testid={`territory-edit-validation-${t.id}`}>{editError}</p>}
            <button className={btn} disabled={edit.pending} data-testid={`territory-edit-save-${t.id}`}>Save details</button>
          </div>
        </form>
      )}

      {canManage && (
        <div className="mt-3 flex flex-wrap items-end gap-2">
          <Field label="Assigned franchise">
            <select aria-label={`Assign territory ${t.name}`} data-testid={`territory-assign-select-${t.id}`} className={`${input} w-full sm:w-72`}
              value={partnerId} onChange={(e) => setPartnerId(e.target.value)}>
              <option value="">Unassigned</option>
              {franchises.map((f) => <option key={f.id} value={f.id}>{f.code} · {f.name || f.email || "Franchise"}</option>)}
            </select>
          </Field>
          <button className={btnGhost} disabled={assign.pending} data-testid={`territory-assign-${t.id}`} onClick={() => {
            const next = partnerId || null;
            if (t.partnerId && t.partnerId !== next) {
              const label = franchises.find((f) => f.id === next)?.code || "Unassigned";
              if (!window.confirm(`${t.partnerId === next ? "Unassign" : "Reassign"} ${t.name} to ${label}? The previous franchise will lose access immediately.`)) return;
            }
            assign.run({ partnerId: next }, next ? "Territory assigned" : "Territory unassigned");
          }}>{t.partnerId ? "Reassign / unassign" : "Assign"}</button>
          {apps.error ? <ErrorText error={apps.error} /> : null}
        </div>
      )}

      {t.partnerCode && (
        <dl className="mt-3 grid gap-x-6 gap-y-2 rounded-md bg-stone-50 p-3 text-sm sm:grid-cols-2" data-testid={`territory-franchise-details-${t.id}`}>
          <div><dt className="text-xs uppercase text-muted">Franchise</dt><dd>{t.partnerCode}</dd></div>
          <div><dt className="text-xs uppercase text-muted">Status</dt><dd>{t.partnerStatus || "—"}</dd></div>
          <div><dt className="text-xs uppercase text-muted">Contact</dt><dd>{t.partnerName || "—"}</dd></div>
          <div><dt className="text-xs uppercase text-muted">Phone / email</dt><dd>{contact}</dd></div>
          <div><dt className="text-xs uppercase text-muted">Home city</dt><dd>{[t.partnerCity, t.partnerState].filter(Boolean).join(", ") || "—"}</dd></div>
          <div><dt className="text-xs uppercase text-muted">KYC verified</dt><dd>{t.partnerKycVerifiedAt ? when(t.partnerKycVerifiedAt) : "No"}</dd></div>
        </dl>
      )}
    </section>
  );
}
