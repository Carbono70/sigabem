REVOKE ALL ON public.distribution_compatibility_declarations FROM PUBLIC, anon, authenticated;
GRANT ALL ON public.distribution_compatibility_declarations TO service_role;
COMMENT ON TABLE public.distribution_compatibility_declarations IS 'Private frozen publisher declarations, reachable only via live-authorized SECURITY DEFINER RPC; direct anon/authenticated privileges explicitly revoked.';