REVOKE ALL ON public.distribution_validators FROM anon, authenticated, PUBLIC;
GRANT ALL ON public.distribution_validators TO service_role;
REVOKE ALL ON FUNCTION public.distribution_validator_matches(uuid,text,boolean) FROM PUBLIC, anon, authenticated;
GRANT EXECUTE ON FUNCTION public.distribution_validator_matches(uuid,text,boolean) TO service_role;
