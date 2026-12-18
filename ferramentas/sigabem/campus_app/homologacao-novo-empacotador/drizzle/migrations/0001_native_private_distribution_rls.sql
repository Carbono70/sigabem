CREATE TABLE IF NOT EXISTS public.distribution_releases (
 package_id text PRIMARY KEY,
 package_version text NOT NULL,
 release_sequence bigint NOT NULL CHECK (release_sequence > 0),
 sha256 text NOT NULL CHECK (sha256 ~ '^[a-f0-9]{64}$'),
 bytes bigint NOT NULL CHECK (bytes > 0 AND bytes <= 52428800),
 publication_status text NOT NULL,
 map_name text NOT NULL,
 description text NOT NULL DEFAULT '',
 object_path text NOT NULL UNIQUE CHECK (object_path LIKE 'packages/%' AND object_path NOT LIKE '%..%'),
 created_at timestamptz NOT NULL DEFAULT now()
);
GRANT SELECT ON public.distribution_releases TO authenticated;
GRANT ALL ON public.distribution_releases TO service_role;
REVOKE ALL ON public.distribution_releases FROM anon;
REVOKE INSERT, UPDATE, DELETE ON public.distribution_releases FROM authenticated;
ALTER TABLE public.distribution_releases ENABLE ROW LEVEL SECURITY;
CREATE OR REPLACE FUNCTION public.can_read_distribution() RETURNS boolean
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = '' AS $$
 SELECT EXISTS (
 SELECT 1 FROM public.distribution_validators v
 WHERE v.active AND (
   v.user_id = auth.uid() OR
   EXISTS (SELECT 1 FROM auth.users u WHERE u.id = auth.uid() AND u.email_confirmed_at IS NOT NULL AND v.email = lower(u.email))
 )
 );
$$;
REVOKE ALL ON FUNCTION public.can_read_distribution() FROM PUBLIC, anon;
GRANT EXECUTE ON FUNCTION public.can_read_distribution() TO authenticated, service_role;
DO $$ BEGIN
 IF NOT EXISTS (SELECT 1 FROM pg_policies WHERE schemaname='public' AND tablename='distribution_releases' AND policyname='Approved validators read registered releases') THEN
 CREATE POLICY "Approved validators read registered releases" ON public.distribution_releases FOR SELECT TO authenticated USING ((SELECT public.can_read_distribution()));
 END IF;
 IF NOT EXISTS (SELECT 1 FROM pg_policies WHERE schemaname='storage' AND tablename='objects' AND policyname='Approved validators read registered private packages') THEN
 CREATE POLICY "Approved validators read registered private packages" ON storage.objects FOR SELECT TO authenticated USING (
 bucket_id = 'map-distributions-private' AND (SELECT public.can_read_distribution()) AND EXISTS (SELECT 1 FROM public.distribution_releases r WHERE r.object_path = storage.objects.name)
 );
 END IF;
END $$;
CREATE OR REPLACE FUNCTION public.register_distribution_release(p_release jsonb) RETURNS void
LANGUAGE plpgsql SECURITY INVOKER SET search_path = '' AS $$
DECLARE old public.distribution_releases; BEGIN
 PERFORM pg_advisory_xact_lock(hashtext(p_release->>'package_id'));
 SELECT * INTO old FROM public.distribution_releases WHERE package_id = p_release->>'package_id' FOR UPDATE;
 IF FOUND AND ((p_release->>'release_sequence')::bigint <= old.release_sequence OR p_release->>'package_version' = old.package_version OR p_release->>'sha256' = old.sha256) THEN
 RAISE EXCEPTION 'Release sequence/version/hash must advance';
 END IF;
 IF NOT EXISTS (SELECT 1 FROM storage.objects WHERE bucket_id = 'map-distributions-private' AND name = p_release->>'object_path') THEN RAISE EXCEPTION 'Private package object missing'; END IF;
 INSERT INTO public.distribution_releases(package_id,package_version,release_sequence,sha256,bytes,publication_status,map_name,description,object_path)
 VALUES (p_release->>'package_id',p_release->>'package_version',(p_release->>'release_sequence')::bigint,p_release->>'sha256',(p_release->>'bytes')::bigint,p_release->>'publication_status',p_release->>'map_name',coalesce(p_release->>'description',''),p_release->>'object_path')
 ON CONFLICT(package_id) DO UPDATE SET package_version=EXCLUDED.package_version,release_sequence=EXCLUDED.release_sequence,sha256=EXCLUDED.sha256,bytes=EXCLUDED.bytes,publication_status=EXCLUDED.publication_status,map_name=EXCLUDED.map_name,description=EXCLUDED.description,object_path=EXCLUDED.object_path;
END; $$;
REVOKE ALL ON FUNCTION public.register_distribution_release(jsonb) FROM PUBLIC, anon, authenticated;
GRANT EXECUTE ON FUNCTION public.register_distribution_release(jsonb) TO service_role;
COMMENT ON TABLE public.distribution_releases IS 'Current registered private packages; native REST SELECT and Storage signing require live validator RLS. Service-only metadata writes.';
COMMENT ON FUNCTION public.can_read_distribution() IS 'Caller-only live approval: explicit user ID OR confirmed email from Auth, never user-editable JWT metadata.';
