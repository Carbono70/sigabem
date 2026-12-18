-- Publisher allowlist (separate from distribution_validators: readers never gain write).
CREATE TABLE IF NOT EXISTS public.distribution_publishers (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id uuid UNIQUE,
  email text UNIQUE CHECK (email IS NULL OR email = lower(email)),
  active boolean NOT NULL DEFAULT true,
  created_at timestamptz NOT NULL DEFAULT now(),
  CHECK (user_id IS NOT NULL OR email IS NOT NULL)
);
REVOKE ALL ON public.distribution_publishers FROM PUBLIC, anon, authenticated;
GRANT ALL ON public.distribution_publishers TO service_role;
ALTER TABLE public.distribution_publishers ENABLE ROW LEVEL SECURITY;

-- Upload reservations: frozen metadata bound to auth.uid; never exposed directly to clients.
CREATE TABLE IF NOT EXISTS public.distribution_uploads (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id uuid NOT NULL,
  package_id text NOT NULL,
  package_version text NOT NULL,
  sha256 text NOT NULL,
  bytes bigint NOT NULL,
  publication_status text NOT NULL,
  map_name text NOT NULL,
  description text NOT NULL DEFAULT '',
  object_path text NOT NULL UNIQUE,
  status text NOT NULL DEFAULT 'reserved' CHECK (status IN ('reserved','finalized','abandoned')),
  expires_at timestamptz NOT NULL,
  release_sequence bigint,
  finalized_at timestamptz,
  created_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS distribution_uploads_identity ON public.distribution_uploads(package_id, package_version);
REVOKE ALL ON public.distribution_uploads FROM PUBLIC, anon, authenticated;
GRANT ALL ON public.distribution_uploads TO service_role;
ALTER TABLE public.distribution_uploads ENABLE ROW LEVEL SECURITY;

CREATE OR REPLACE FUNCTION public.distribution_publisher_matches(p_user_id uuid)
RETURNS boolean LANGUAGE sql STABLE SECURITY DEFINER SET search_path TO '' AS $$
  SELECT p_user_id IS NOT NULL AND EXISTS (
    SELECT 1 FROM public.distribution_publishers p
    LEFT JOIN auth.users u ON u.id = p_user_id
    WHERE p.active AND (p.user_id = p_user_id OR (u.email_confirmed_at IS NOT NULL AND u.email IS NOT NULL AND p.email = lower(u.email)))
  );
$$;
REVOKE ALL ON FUNCTION public.distribution_publisher_matches(uuid) FROM PUBLIC, anon, authenticated;
GRANT EXECUTE ON FUNCTION public.distribution_publisher_matches(uuid) TO service_role;

CREATE OR REPLACE FUNCTION public.can_publish_distribution()
RETURNS boolean LANGUAGE sql STABLE SECURITY DEFINER SET search_path TO '' AS $$
  SELECT public.distribution_publisher_matches(auth.uid());
$$;
REVOKE ALL ON FUNCTION public.can_publish_distribution() FROM PUBLIC, anon;
GRANT EXECUTE ON FUNCTION public.can_publish_distribution() TO authenticated, service_role;

CREATE OR REPLACE FUNCTION public.distribution_upload_view(u public.distribution_uploads)
RETURNS jsonb LANGUAGE sql IMMUTABLE SET search_path TO '' AS $$
  SELECT jsonb_build_object('upload_id', u.id, 'status', u.status, 'bucket', 'map-distributions-private', 'object_path', u.object_path,
    'package_id', u.package_id, 'package_version', u.package_version, 'sha256', u.sha256, 'bytes', u.bytes,
    'publication_status', u.publication_status, 'map_name', u.map_name, 'description', u.description,
    'expires_at', u.expires_at, 'max_bytes', 52428800, 'content_type', 'application/zip',
    'release_sequence', u.release_sequence, 'finalized_at', u.finalized_at);
$$;
REVOKE ALL ON FUNCTION public.distribution_upload_view(public.distribution_uploads) FROM PUBLIC, anon, authenticated;

CREATE OR REPLACE FUNCTION public.reserve_distribution_upload(p_release jsonb)
RETURNS jsonb LANGUAGE plpgsql VOLATILE SECURITY DEFINER SET search_path TO '' AS $$
DECLARE
  uid uuid := auth.uid();
  v_id text; v_version text; v_sha text; v_bytes bigint; v_status text; v_name text; v_desc text;
  cur public.distribution_releases; existing public.distribution_uploads; new_id uuid := gen_random_uuid();
BEGIN
  IF uid IS NULL OR NOT public.distribution_publisher_matches(uid) THEN RAISE EXCEPTION 'publisher_not_authorized' USING ERRCODE = 'PT403'; END IF;
  IF p_release IS NULL OR jsonb_typeof(p_release) <> 'object' THEN RAISE EXCEPTION 'invalid_request' USING ERRCODE = 'PT400'; END IF;
  IF EXISTS (SELECT 1 FROM jsonb_object_keys(p_release) k WHERE k NOT IN ('package_id','package_version','sha256','bytes','publication_status','map_name','description')) THEN
    RAISE EXCEPTION 'unknown_field' USING ERRCODE = 'PT400'; END IF;
  IF jsonb_typeof(p_release->'package_id') IS DISTINCT FROM 'string' OR jsonb_typeof(p_release->'package_version') IS DISTINCT FROM 'string' OR jsonb_typeof(p_release->'sha256') IS DISTINCT FROM 'string'
     OR jsonb_typeof(p_release->'bytes') IS DISTINCT FROM 'number' OR jsonb_typeof(p_release->'publication_status') IS DISTINCT FROM 'string' OR jsonb_typeof(p_release->'map_name') IS DISTINCT FROM 'string'
     OR (p_release ? 'description' AND jsonb_typeof(p_release->'description') <> 'string') THEN
    RAISE EXCEPTION 'invalid_field_type' USING ERRCODE = 'PT400'; END IF;
  v_id := p_release->>'package_id'; v_version := p_release->>'package_version'; v_sha := p_release->>'sha256';
  v_status := p_release->>'publication_status'; v_name := btrim(p_release->>'map_name'); v_desc := coalesce(p_release->>'description', '');
  IF v_id !~ '^[a-z0-9][a-z0-9._-]{0,127}$' THEN RAISE EXCEPTION 'invalid_package_id' USING ERRCODE = 'PT400'; END IF;
  IF v_version !~ '^[0-9A-Za-z][0-9A-Za-z.+_-]{0,63}$' THEN RAISE EXCEPTION 'invalid_package_version' USING ERRCODE = 'PT400'; END IF;
  IF v_sha !~ '^[0-9a-f]{64}$' THEN RAISE EXCEPTION 'invalid_sha256' USING ERRCODE = 'PT400'; END IF;
  IF (p_release->>'bytes') !~ '^[0-9]{1,9}$' THEN RAISE EXCEPTION 'invalid_bytes' USING ERRCODE = 'PT400'; END IF;
  v_bytes := (p_release->>'bytes')::bigint;
  IF v_bytes < 1 OR v_bytes > 52428800 THEN RAISE EXCEPTION 'bytes_out_of_range' USING ERRCODE = 'PT400'; END IF;
  IF v_status NOT IN ('interface_test','draft','guidance') THEN RAISE EXCEPTION 'invalid_publication_status' USING ERRCODE = 'PT400'; END IF;
  IF length(v_name) < 1 OR length(v_name) > 200 OR length(v_desc) > 1000 THEN RAISE EXCEPTION 'invalid_text_length' USING ERRCODE = 'PT400'; END IF;

  PERFORM pg_advisory_xact_lock(hashtext('sigabem-dist:' || v_id));
  UPDATE public.distribution_uploads SET status = 'abandoned' WHERE status = 'reserved' AND expires_at <= now()
    AND package_id = v_id AND NOT EXISTS (SELECT 1 FROM storage.objects o WHERE o.bucket_id = 'map-distributions-private' AND o.name = object_path);

  SELECT * INTO cur FROM public.distribution_releases WHERE package_id = v_id;
  IF FOUND THEN
    IF cur.package_version = v_version THEN
      IF cur.sha256 = v_sha AND cur.bytes = v_bytes THEN
        RETURN jsonb_build_object('status', 'already_published', 'package_id', v_id, 'package_version', v_version, 'release_sequence', cur.release_sequence, 'sha256', v_sha);
      END IF;
      RAISE EXCEPTION 'version_conflict' USING ERRCODE = 'PT409';
    END IF;
    IF cur.sha256 = v_sha THEN RAISE EXCEPTION 'hash_already_published' USING ERRCODE = 'PT409'; END IF;
  END IF;
  -- Earlier published versions (historical objects and finalized uploads) stay immutable.
  IF EXISTS (SELECT 1 FROM public.distribution_uploads WHERE package_id = v_id AND package_version = v_version AND status = 'finalized')
     OR EXISTS (SELECT 1 FROM storage.objects o WHERE o.bucket_id = 'map-distributions-private'
        AND starts_with(o.name, 'packages/' || v_id || '/') AND o.name ~ ('^packages/[^/]+/[0-9]+-' || regexp_replace(v_version, '([.+])', '\\\1', 'g') || '-[0-9a-f]{64}\.zip$')) THEN
    RAISE EXCEPTION 'version_already_published' USING ERRCODE = 'PT409';
  END IF;

  SELECT * INTO existing FROM public.distribution_uploads WHERE package_id = v_id AND package_version = v_version AND status = 'reserved' ORDER BY created_at DESC LIMIT 1;
  IF FOUND THEN
    IF existing.user_id = uid AND existing.sha256 = v_sha AND existing.bytes = v_bytes AND existing.publication_status = v_status AND existing.map_name = v_name AND existing.description = v_desc AND existing.expires_at > now() THEN
      RETURN public.distribution_upload_view(existing);
    END IF;
    RAISE EXCEPTION 'reservation_conflict' USING ERRCODE = 'PT409';
  END IF;

  INSERT INTO public.distribution_uploads(id, user_id, package_id, package_version, sha256, bytes, publication_status, map_name, description, object_path, expires_at)
  VALUES (new_id, uid, v_id, v_version, v_sha, v_bytes, v_status, v_name, v_desc, 'packages/' || v_id || '/u-' || new_id::text || '.zip', now() + interval '30 minutes')
  RETURNING * INTO existing;
  RETURN public.distribution_upload_view(existing);
END; $$;
REVOKE ALL ON FUNCTION public.reserve_distribution_upload(jsonb) FROM PUBLIC, anon;
GRANT EXECUTE ON FUNCTION public.reserve_distribution_upload(jsonb) TO authenticated;

-- Storage INSERT check: live publisher + own unexpired reservation for exactly this path.
CREATE OR REPLACE FUNCTION public.can_upload_distribution_object(p_name text)
RETURNS boolean LANGUAGE sql STABLE SECURITY DEFINER SET search_path TO '' AS $$
  SELECT auth.uid() IS NOT NULL AND public.distribution_publisher_matches(auth.uid()) AND EXISTS (
    SELECT 1 FROM public.distribution_uploads u WHERE u.object_path = p_name AND u.user_id = auth.uid() AND u.status = 'reserved' AND u.expires_at > now()
  );
$$;
REVOKE ALL ON FUNCTION public.can_upload_distribution_object(text) FROM PUBLIC, anon;
GRANT EXECUTE ON FUNCTION public.can_upload_distribution_object(text) TO authenticated;

DO $$ BEGIN
  DROP POLICY IF EXISTS "Publishers upload reserved private packages" ON storage.objects;
  CREATE POLICY "Publishers upload reserved private packages" ON storage.objects FOR INSERT TO authenticated
    WITH CHECK (bucket_id = 'map-distributions-private' AND (SELECT public.can_upload_distribution_object(name)));
END $$;

CREATE OR REPLACE FUNCTION public.finalize_distribution_upload(p_upload_id uuid)
RETURNS jsonb LANGUAGE plpgsql VOLATILE SECURITY DEFINER SET search_path TO '' AS $$
DECLARE uid uuid := auth.uid(); u public.distribution_uploads; obj storage.objects; cur public.distribution_releases; seq bigint;
BEGIN
  IF uid IS NULL OR NOT public.distribution_publisher_matches(uid) THEN RAISE EXCEPTION 'publisher_not_authorized' USING ERRCODE = 'PT403'; END IF;
  SELECT * INTO u FROM public.distribution_uploads WHERE id = p_upload_id;
  IF NOT FOUND OR u.user_id <> uid THEN RAISE EXCEPTION 'upload_not_found' USING ERRCODE = 'PT404'; END IF;
  PERFORM pg_advisory_xact_lock(hashtext('sigabem-dist:' || u.package_id));
  SELECT * INTO u FROM public.distribution_uploads WHERE id = p_upload_id FOR UPDATE;
  IF u.status = 'finalized' THEN RETURN public.distribution_upload_view(u); END IF;
  IF u.status = 'abandoned' THEN RAISE EXCEPTION 'upload_abandoned' USING ERRCODE = 'PT410'; END IF;
  SELECT * INTO obj FROM storage.objects WHERE bucket_id = 'map-distributions-private' AND name = u.object_path;
  IF NOT FOUND THEN
    IF u.expires_at <= now() THEN RAISE EXCEPTION 'reservation_expired' USING ERRCODE = 'PT410'; END IF;
    RAISE EXCEPTION 'object_missing' USING ERRCODE = 'PT409';
  END IF;
  IF obj.created_at > u.expires_at THEN RAISE EXCEPTION 'reservation_expired' USING ERRCODE = 'PT410'; END IF;
  IF (obj.metadata->>'size') IS NULL OR (obj.metadata->>'size')::bigint <> u.bytes THEN RAISE EXCEPTION 'object_size_mismatch' USING ERRCODE = 'PT409'; END IF;
  IF coalesce(obj.metadata->>'mimetype', '') NOT IN ('application/zip', 'application/x-zip-compressed') THEN RAISE EXCEPTION 'object_mime_mismatch' USING ERRCODE = 'PT409'; END IF;
  SELECT * INTO cur FROM public.distribution_releases WHERE package_id = u.package_id FOR UPDATE;
  IF FOUND AND (cur.package_version = u.package_version OR cur.sha256 = u.sha256) THEN RAISE EXCEPTION 'version_conflict' USING ERRCODE = 'PT409'; END IF;
  seq := coalesce(cur.release_sequence, 0) + 1;
  INSERT INTO public.distribution_releases(package_id, package_version, release_sequence, sha256, bytes, publication_status, map_name, description, object_path)
  VALUES (u.package_id, u.package_version, seq, u.sha256, u.bytes, u.publication_status, u.map_name, u.description, u.object_path)
  ON CONFLICT (package_id) DO UPDATE SET package_version = EXCLUDED.package_version, release_sequence = EXCLUDED.release_sequence, sha256 = EXCLUDED.sha256,
    bytes = EXCLUDED.bytes, publication_status = EXCLUDED.publication_status, map_name = EXCLUDED.map_name, description = EXCLUDED.description, object_path = EXCLUDED.object_path;
  UPDATE public.distribution_uploads SET status = 'finalized', release_sequence = seq, finalized_at = now() WHERE id = u.id RETURNING * INTO u;
  RETURN public.distribution_upload_view(u);
END; $$;
REVOKE ALL ON FUNCTION public.finalize_distribution_upload(uuid) FROM PUBLIC, anon;
GRANT EXECUTE ON FUNCTION public.finalize_distribution_upload(uuid) TO authenticated;

CREATE OR REPLACE FUNCTION public.abandon_distribution_upload(p_upload_id uuid)
RETURNS jsonb LANGUAGE plpgsql VOLATILE SECURITY DEFINER SET search_path TO '' AS $$
DECLARE uid uuid := auth.uid(); u public.distribution_uploads;
BEGIN
  IF uid IS NULL THEN RAISE EXCEPTION 'not_authenticated' USING ERRCODE = 'PT401'; END IF;
  SELECT * INTO u FROM public.distribution_uploads WHERE id = p_upload_id FOR UPDATE;
  IF NOT FOUND OR u.user_id <> uid THEN RAISE EXCEPTION 'upload_not_found' USING ERRCODE = 'PT404'; END IF;
  IF u.status = 'finalized' THEN RAISE EXCEPTION 'already_finalized' USING ERRCODE = 'PT409'; END IF;
  IF u.status = 'reserved' THEN UPDATE public.distribution_uploads SET status = 'abandoned' WHERE id = u.id RETURNING * INTO u; END IF;
  RETURN public.distribution_upload_view(u);
END; $$;
REVOKE ALL ON FUNCTION public.abandon_distribution_upload(uuid) FROM PUBLIC, anon;
GRANT EXECUTE ON FUNCTION public.abandon_distribution_upload(uuid) TO authenticated;