-- Reseller end-customer invoices: reseller issues invoice to their end customer.
-- HSP Mart original order invoices/ownership are unchanged.
-- Safe/idempotent DDL. Do not apply without explicit approval.

CREATE TABLE IF NOT EXISTS "reseller_invoices" (
  "id" uuid PRIMARY KEY DEFAULT gen_random_uuid() NOT NULL,
  "number" text NOT NULL,
  "reseller_partner_id" uuid NOT NULL,
  "created_by_user_id" uuid NOT NULL,
  "buyer_name" text NOT NULL,
  "buyer_email" text,
  "buyer_phone" text,
  "buyer_address" text,
  "buyer_gstin" text,
  "issue_date" date NOT NULL,
  "currency" text DEFAULT 'INR' NOT NULL,
  "notes" text,
  "subtotal_paise" bigint NOT NULL,
  "tax_paise" bigint NOT NULL,
  "total_paise" bigint NOT NULL,
  "status" text DEFAULT 'issued' NOT NULL,
  "created_at" timestamp with time zone DEFAULT now() NOT NULL,
  CONSTRAINT "reseller_invoices_number_unique" UNIQUE("number")
);
--> statement-breakpoint
CREATE TABLE IF NOT EXISTS "reseller_invoice_items" (
  "id" uuid PRIMARY KEY DEFAULT gen_random_uuid() NOT NULL,
  "invoice_id" uuid NOT NULL,
  "description" text NOT NULL,
  "quantity" integer NOT NULL,
  "unit_price_paise" bigint NOT NULL,
  "tax_rate_bps" integer DEFAULT 0 NOT NULL,
  "line_subtotal_paise" bigint NOT NULL,
  "line_tax_paise" bigint NOT NULL,
  "line_total_paise" bigint NOT NULL
);
--> statement-breakpoint
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'reseller_invoices_reseller_partner_id_partners_id_fk') THEN
    ALTER TABLE "reseller_invoices" ADD CONSTRAINT "reseller_invoices_reseller_partner_id_partners_id_fk"
      FOREIGN KEY ("reseller_partner_id") REFERENCES "public"."partners"("id") ON DELETE no action ON UPDATE no action;
  END IF;
END $$;
--> statement-breakpoint
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'reseller_invoices_created_by_user_id_users_id_fk') THEN
    ALTER TABLE "reseller_invoices" ADD CONSTRAINT "reseller_invoices_created_by_user_id_users_id_fk"
      FOREIGN KEY ("created_by_user_id") REFERENCES "public"."users"("id") ON DELETE no action ON UPDATE no action;
  END IF;
END $$;
--> statement-breakpoint
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'reseller_invoice_items_invoice_id_reseller_invoices_id_fk') THEN
    ALTER TABLE "reseller_invoice_items" ADD CONSTRAINT "reseller_invoice_items_invoice_id_reseller_invoices_id_fk"
      FOREIGN KEY ("invoice_id") REFERENCES "public"."reseller_invoices"("id") ON DELETE cascade ON UPDATE no action;
  END IF;
END $$;
--> statement-breakpoint
CREATE INDEX IF NOT EXISTS "reseller_invoices_partner_idx" ON "reseller_invoices" USING btree ("reseller_partner_id");
--> statement-breakpoint
CREATE INDEX IF NOT EXISTS "reseller_invoices_created_at_idx" ON "reseller_invoices" USING btree ("created_at");
--> statement-breakpoint
CREATE INDEX IF NOT EXISTS "reseller_invoice_items_invoice_idx" ON "reseller_invoice_items" USING btree ("invoice_id");
