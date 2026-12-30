ALTER TABLE "reseller_invoice_items" ADD COLUMN IF NOT EXISTS "hsn_sac" text;--> statement-breakpoint
ALTER TABLE "reseller_invoice_items" ADD COLUMN IF NOT EXISTS "uom" text;--> statement-breakpoint
ALTER TABLE "reseller_invoice_items" ADD COLUMN IF NOT EXISTS "discount_paise" bigint DEFAULT 0 NOT NULL;--> statement-breakpoint
ALTER TABLE "reseller_invoice_items" ADD COLUMN IF NOT EXISTS "taxable_value_paise" bigint DEFAULT 0 NOT NULL;--> statement-breakpoint
ALTER TABLE "reseller_invoice_items" ADD COLUMN IF NOT EXISTS "cgst_paise" bigint DEFAULT 0 NOT NULL;--> statement-breakpoint
ALTER TABLE "reseller_invoice_items" ADD COLUMN IF NOT EXISTS "sgst_paise" bigint DEFAULT 0 NOT NULL;--> statement-breakpoint
ALTER TABLE "reseller_invoice_items" ADD COLUMN IF NOT EXISTS "igst_paise" bigint DEFAULT 0 NOT NULL;--> statement-breakpoint
ALTER TABLE "reseller_invoices" ADD COLUMN IF NOT EXISTS "buyer_state_code" text;--> statement-breakpoint
ALTER TABLE "reseller_invoices" ADD COLUMN IF NOT EXISTS "place_of_supply_state_code" text;--> statement-breakpoint
ALTER TABLE "reseller_invoices" ADD COLUMN IF NOT EXISTS "place_of_supply_name" text;--> statement-breakpoint
ALTER TABLE "reseller_invoices" ADD COLUMN IF NOT EXISTS "seller_name" text;--> statement-breakpoint
ALTER TABLE "reseller_invoices" ADD COLUMN IF NOT EXISTS "seller_address" text;--> statement-breakpoint
ALTER TABLE "reseller_invoices" ADD COLUMN IF NOT EXISTS "seller_gstin" text;--> statement-breakpoint
ALTER TABLE "reseller_invoices" ADD COLUMN IF NOT EXISTS "seller_state_code" text;--> statement-breakpoint
ALTER TABLE "reseller_invoices" ADD COLUMN IF NOT EXISTS "is_demo" boolean DEFAULT false NOT NULL;--> statement-breakpoint
ALTER TABLE "reseller_invoices" ADD COLUMN IF NOT EXISTS "demo_watermark" text;--> statement-breakpoint
ALTER TABLE "reseller_invoices" ADD COLUMN IF NOT EXISTS "tax_mode" text;--> statement-breakpoint
ALTER TABLE "reseller_invoices" ADD COLUMN IF NOT EXISTS "taxable_value_paise" bigint DEFAULT 0 NOT NULL;--> statement-breakpoint
ALTER TABLE "reseller_invoices" ADD COLUMN IF NOT EXISTS "discount_paise" bigint DEFAULT 0 NOT NULL;--> statement-breakpoint
ALTER TABLE "reseller_invoices" ADD COLUMN IF NOT EXISTS "cgst_paise" bigint DEFAULT 0 NOT NULL;--> statement-breakpoint
ALTER TABLE "reseller_invoices" ADD COLUMN IF NOT EXISTS "sgst_paise" bigint DEFAULT 0 NOT NULL;--> statement-breakpoint
ALTER TABLE "reseller_invoices" ADD COLUMN IF NOT EXISTS "igst_paise" bigint DEFAULT 0 NOT NULL;--> statement-breakpoint
ALTER TABLE "reseller_invoices" ADD COLUMN IF NOT EXISTS "reverse_charge" boolean DEFAULT false NOT NULL;
