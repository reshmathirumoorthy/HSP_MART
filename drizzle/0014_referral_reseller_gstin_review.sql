-- Referral/Reseller partner completion: additive schema for reseller partner type,
-- reseller role, commission under-review status, and GSTIN verification tracking.
-- Safe to review before apply; do not apply to dev DB without explicit approval.

ALTER TYPE "partner_type" ADD VALUE IF NOT EXISTS 'reseller';--> statement-breakpoint
ALTER TYPE "role" ADD VALUE IF NOT EXISTS 'reseller';--> statement-breakpoint
ALTER TYPE "commission_status" ADD VALUE IF NOT EXISTS 'under_review';--> statement-breakpoint
ALTER TABLE "partners" ADD COLUMN IF NOT EXISTS "gstin_verification_status" text NOT NULL DEFAULT 'not_required';--> statement-breakpoint
ALTER TABLE "partners" ADD COLUMN IF NOT EXISTS "gstin_verified_at" timestamp with time zone;--> statement-breakpoint
ALTER TABLE "partners" ADD COLUMN IF NOT EXISTS "gstin_verified_by" uuid;--> statement-breakpoint
ALTER TABLE "partners" ADD COLUMN IF NOT EXISTS "gstin_verification_note" text;--> statement-breakpoint
DO $$
BEGIN
  IF NOT EXISTS (
    SELECT 1 FROM pg_constraint
    WHERE conname = 'partners_gstin_verified_by_users_id_fk'
      AND conrelid = 'public.partners'::regclass
  ) THEN
    ALTER TABLE "partners" ADD CONSTRAINT "partners_gstin_verified_by_users_id_fk"
      FOREIGN KEY ("gstin_verified_by") REFERENCES "public"."users"("id") ON DELETE no action ON UPDATE no action;
  END IF;
END $$;--> statement-breakpoint
-- Existing referral/associate/franchise/enterprise partners: GSTIN optional, not required.
UPDATE "partners"
SET "gstin_verification_status" = CASE
  WHEN "type"::text = 'reseller' AND "gstin" IS NOT NULL AND btrim("gstin") <> '' THEN 'pending_verification'
  WHEN "type"::text = 'reseller' THEN 'missing'
  ELSE 'not_required'
END
WHERE "gstin_verification_status" = 'not_required' OR "gstin_verification_status" IS NULL;
