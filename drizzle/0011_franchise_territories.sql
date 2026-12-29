-- Franchise territory management: additive service-area table. Existing franchise/partner records are untouched.
-- IF NOT EXISTS / guarded DO blocks keep this safe on a database that already has part of the schema.
DO $$ BEGIN
  CREATE TYPE "public"."territory_status" AS ENUM('active', 'inactive');
EXCEPTION WHEN duplicate_object THEN NULL;
END $$;--> statement-breakpoint
CREATE TABLE IF NOT EXISTS "franchise_territories" (
	"id" uuid PRIMARY KEY DEFAULT gen_random_uuid() NOT NULL,
	"name" text NOT NULL,
	"state" text NOT NULL,
	"district" text NOT NULL,
	"city" text NOT NULL,
	"status" "territory_status" DEFAULT 'inactive' NOT NULL,
	"partner_id" uuid,
	"created_at" timestamp with time zone DEFAULT now() NOT NULL,
	"updated_at" timestamp with time zone DEFAULT now() NOT NULL
);
--> statement-breakpoint
DO $$
BEGIN
  IF NOT EXISTS (
    SELECT 1 FROM pg_constraint
    WHERE conname = 'franchise_territories_partner_id_partners_id_fk'
      AND conrelid = 'public.franchise_territories'::regclass
  ) THEN
    ALTER TABLE "franchise_territories" ADD CONSTRAINT "franchise_territories_partner_id_partners_id_fk"
      FOREIGN KEY ("partner_id") REFERENCES "public"."partners"("id") ON DELETE no action ON UPDATE no action;
  END IF;
END $$;--> statement-breakpoint
CREATE UNIQUE INDEX IF NOT EXISTS "franchise_territories_identity_uq" ON "franchise_territories" USING btree ("state","district","city","name");--> statement-breakpoint
CREATE INDEX IF NOT EXISTS "franchise_territories_partner_idx" ON "franchise_territories" USING btree ("partner_id");--> statement-breakpoint
CREATE INDEX IF NOT EXISTS "franchise_territories_status_idx" ON "franchise_territories" USING btree ("status");
