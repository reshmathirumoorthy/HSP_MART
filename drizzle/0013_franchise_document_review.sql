-- Phase 7C-1: onboarding-document review foundation. Additive only; existing file rows and history are preserved.
-- No CHECK constraint is added: review_status is shared with artwork, so allowed onboarding decisions are
-- validated by the review service instead of constraining the shared text column.
ALTER TABLE "files" ADD COLUMN IF NOT EXISTS "reviewed_by" uuid;--> statement-breakpoint
ALTER TABLE "files" ADD COLUMN IF NOT EXISTS "reviewed_at" timestamp with time zone;--> statement-breakpoint
DO $$
BEGIN
  IF NOT EXISTS (
    SELECT 1 FROM pg_constraint
    WHERE conname = 'files_reviewed_by_users_id_fk'
      AND conrelid = 'public.files'::regclass
  ) THEN
    ALTER TABLE "files" ADD CONSTRAINT "files_reviewed_by_users_id_fk"
      FOREIGN KEY ("reviewed_by") REFERENCES "public"."users"("id") ON DELETE no action ON UPDATE no action;
  END IF;
END $$;--> statement-breakpoint
-- Legacy onboarding documents had no explicit review state; treat them as awaiting review.
UPDATE "files" SET "review_status" = 'submitted'
WHERE "kind" = 'document' AND "entity" = 'franchise_onboarding' AND "review_status" IS NULL;--> statement-breakpoint
-- Rollback (manual): restore any backfilled rows from audit history, then:
-- ALTER TABLE "files" DROP CONSTRAINT IF EXISTS "files_reviewed_by_users_id_fk";
-- ALTER TABLE "files" DROP COLUMN IF EXISTS "reviewed_at";
-- ALTER TABLE "files" DROP COLUMN IF EXISTS "reviewed_by";
