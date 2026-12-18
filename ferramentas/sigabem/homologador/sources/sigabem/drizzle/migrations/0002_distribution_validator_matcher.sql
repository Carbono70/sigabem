CREATE OR REPLACE FUNCTION public.distribution_validator_matches(p_user_id uuid, p_email text, p_confirmed boolean) RETURNS boolean LANGUAGE sql STABLE SET search_path = '' AS $$
 SELECT EXISTS (SELECT 1 FROM public.distribution_validators v WHERE v.active AND (v.user_id = p_user_id OR (p_confirmed IS TRUE AND p_email IS NOT NULL AND v.email = lower(p_email))));
$$;
REVOKE ALL ON FUNCTION public.distribution_validator_matches(uuid,text,boolean) FROM PUBLIC, anon, authenticated;
GRANT EXECUTE ON FUNCTION public.distribution_validator_matches(uuid,text,boolean) TO service_role;
CREATE OR REPLACE FUNCTION public.can_read_distribution() RETURNS boolean LANGUAGE sql STABLE SECURITY DEFINER SET search_path = '' AS $$
 SELECT public.distribution_validator_matches(auth.uid(), (SELECT u.email FROM auth.users u WHERE u.id = auth.uid()), (SELECT u.email_confirmed_at IS NOT NULL FROM auth.users u WHERE u.id = auth.uid()));
$$;
REVOKE ALL ON FUNCTION public.can_read_distribution() FROM PUBLIC, anon;
GRANT EXECUTE ON FUNCTION public.can_read_distribution() TO authenticated, service_role;
COMMENT ON FUNCTION public.distribution_validator_matches(uuid,text,boolean) IS 'Internal matcher; never callable by readers with caller-controlled verification claims. can_read_distribution derives verification from auth.users.';
