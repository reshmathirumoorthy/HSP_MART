-- Franchise application rejection: keep the application record and record why it was declined.
-- IF NOT EXISTS keeps this safe on databases that already have part of the schema.
ALTER TYPE "public"."partner_status" ADD VALUE IF NOT EXISTS 'rejected' BEFORE 'terminated';--> statement-breakpoint
ALTER TABLE "partners" ADD COLUMN IF NOT EXISTS "rejection_reason" text;--> statement-breakpoint
ALTER TABLE "partners" ADD COLUMN IF NOT EXISTS "rejected_at" timestamp with time zone;
