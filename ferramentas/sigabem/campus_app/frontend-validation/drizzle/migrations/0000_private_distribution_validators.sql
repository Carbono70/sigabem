CREATE TABLE public.distribution_validators (
 id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
 user_id uuid,
 email text,
 active boolean NOT NULL DEFAULT true,
 created_at timestamptz NOT NULL DEFAULT now(),
 CONSTRAINT validator_identity CHECK (user_id IS NOT NULL OR email IS NOT NULL),
 CONSTRAINT validator_email_normalized CHECK (email IS NULL OR email = lower(trim(email)))
);
GRANT ALL ON public.distribution_validators TO service_role;
ALTER TABLE public.distribution_validators ENABLE ROW LEVEL SECURITY;
CREATE FUNCTION public.can_read_distribution() RETURNS boolean
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = '' AS $$
 SELECT EXISTS (
 SELECT 1 FROM public.distribution_validators v
 JOIN auth.users u ON u.id = auth.uid()
 WHERE v.active AND (v.user_id = u.id OR (u.email_confirmed_at IS NOT NULL AND v.email = lower(u.email)))
 );
$$;
REVOKE ALL ON FUNCTION public.can_read_distribution() FROM PUBLIC, anon;
GRANT EXECUTE ON FUNCTION public.can_read_distribution() TO authenticated, service_role;
COMMENT ON TABLE public.distribution_validators IS 'Admin/service-managed repository approval only; signup never grants access. Initially empty.';
COMMENT ON FUNCTION public.can_read_distribution() IS 'Evaluates the authenticated caller only, supports explicit user ID or verified email.';
