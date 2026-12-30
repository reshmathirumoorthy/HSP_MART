-- Franchise onboarding: additive fields on existing partner/file records. No onboarding table is created and
-- no KYC, approval, territory or agreement lifecycle rule is changed. Guards keep this safe to re-apply.
DO $$ BEGIN
  CREATE TYPE "public"."partner_onboarding_status" AS ENUM('not_started', 'in_progress', 'completed');
EXCEPTION WHEN duplicate_object THEN NULL;
END $$;--> statement-breakpoint
ALTER TABLE "files" ADD COLUMN IF NOT EXISTS "document_type" text;--> statement-breakpoint
ALTER TABLE "partners" ADD COLUMN IF NOT EXISTS "onboarding_status" "partner_onboarding_status" DEFAULT 'not_started' NOT NULL;--> statement-breakpoint
ALTER TABLE "partners" ADD COLUMN IF NOT EXISTS "onboarding_started_at" timestamp with time zone;--> statement-breakpoint
ALTER TABLE "partners" ADD COLUMN IF NOT EXISTS "onboarding_completed_at" timestamp with time zone;--> statement-breakpoint
ALTER TABLE "partners" ADD COLUMN IF NOT EXISTS "onboarding_completed_by" uuid;--> statement-breakpoint
ALTER TABLE "partners" ADD COLUMN IF NOT EXISTS "business_name" text;--> statement-breakpoint
ALTER TABLE "partners" ADD COLUMN IF NOT EXISTS "contact_name" text;--> statement-breakpoint
ALTER TABLE "partners" ADD COLUMN IF NOT EXISTS "contact_email" text;--> statement-breakpoint
ALTER TABLE "partners" ADD COLUMN IF NOT EXISTS "contact_phone" text;--> statement-breakpoint
ALTER TABLE "partners" ADD COLUMN IF NOT EXISTS "business_address" text;--> statement-breakpoint
ALTER TABLE "partners" ADD COLUMN IF NOT EXISTS "business_district" text;--> statement-breakpoint
ALTER TABLE "partners" ADD COLUMN IF NOT EXISTS "business_postal_code" text;--> statement-breakpoint
ALTER TABLE "partners" ADD COLUMN IF NOT EXISTS "agreement_accepted_by" uuid;--> statement-breakpoint
DO $$
BEGIN
  IF NOT EXISTS (
    SELECT 1 FROM pg_constraint
    WHERE conname = 'partners_onboarding_completed_by_users_id_fk'
      AND conrelid = 'public.partners'::regclass
  ) THEN
    ALTER TABLE "partners" ADD CONSTRAINT "partners_onboarding_completed_by_users_id_fk"
      FOREIGN KEY ("onboarding_completed_by") REFERENCES "public"."users"("id") ON DELETE no action ON UPDATE no action;
  END IF;
END $$;--> statement-breakpoint
DO $$
BEGIN
  IF NOT EXISTS (
    SELECT 1 FROM pg_constraint
    WHERE conname = 'partners_agreement_accepted_by_users_id_fk'
      AND conrelid = 'public.partners'::regclass
  ) THEN
    ALTER TABLE "partners" ADD CONSTRAINT "partners_agreement_accepted_by_users_id_fk"
      FOREIGN KEY ("agreement_accepted_by") REFERENCES "public"."users"("id") ON DELETE no action ON UPDATE no action;
  END IF;
END $$;
