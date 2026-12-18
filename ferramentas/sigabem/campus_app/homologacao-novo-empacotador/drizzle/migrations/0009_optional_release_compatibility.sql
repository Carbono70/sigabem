CREATE TABLE public.distribution_compatibility_declarations (package_id text NOT NULL, package_version text NOT NULL, sha256 text NOT NULL, declaration jsonb NOT NULL, created_at timestamptz NOT NULL DEFAULT now(), PRIMARY KEY(package_id,package_version));
GRANT ALL ON public.distribution_compatibility_declarations TO service_role;
ALTER TABLE public.distribution_compatibility_declarations ENABLE ROW LEVEL SECURITY;
COMMENT ON TABLE public.distribution_compatibility_declarations IS 'Frozen optional publisher declaration; private RPC only; no changes to v1/v2 strict release payloads or existing releases.';
CREATE FUNCTION public.validate_distribution_compatibility(p_declaration jsonb) RETURNS void LANGUAGE plpgsql SET search_path='' AS $$ DECLARE c jsonb; BEGIN
IF jsonb_typeof(p_declaration) IS DISTINCT FROM 'object' OR octet_length(p_declaration::text)>16384 OR EXISTS(SELECT 1 FROM jsonb_object_keys(p_declaration) k WHERE k NOT IN ('manifest_schema_version','compatibility')) OR jsonb_typeof(p_declaration->'manifest_schema_version') IS DISTINCT FROM 'number' OR (p_declaration->>'manifest_schema_version') !~ '^[0-9]{1,4}$' THEN RAISE EXCEPTION 'invalid_compatibility_declaration' USING ERRCODE='PT400'; END IF;
c:=p_declaration->'compatibility';
IF c IS NULL OR c='null'::jsonb THEN IF p_declaration->>'manifest_schema_version'='2' THEN RAISE EXCEPTION 'invalid_compatibility_declaration' USING ERRCODE='PT400'; END IF; RETURN; END IF;
IF jsonb_typeof(c) IS DISTINCT FROM 'object' OR jsonb_typeof(c->'app_id') IS DISTINCT FROM 'string' OR length(c->>'app_id') NOT BETWEEN 1 AND 200 OR jsonb_typeof(c->'min_app_version') IS DISTINCT FROM 'string' OR (c->>'min_app_version') !~ '^(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)$' OR jsonb_typeof(c->'required_features') IS DISTINCT FROM 'array' THEN RAISE EXCEPTION 'invalid_compatibility_declaration' USING ERRCODE='PT400'; END IF;
IF jsonb_array_length(c->'required_features')>100 OR EXISTS(SELECT 1 FROM jsonb_array_elements(c->'required_features') x WHERE jsonb_typeof(x) IS DISTINCT FROM 'string' OR length(x#>>'{}') NOT BETWEEN 1 AND 200) OR (c ? 'max_app_version' AND (jsonb_typeof(c->'max_app_version') IS DISTINCT FROM 'string' OR (c->>'max_app_version') !~ '^(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)$')) THEN RAISE EXCEPTION 'invalid_compatibility_declaration' USING ERRCODE='PT400'; END IF;
END $$;
REVOKE ALL ON FUNCTION public.validate_distribution_compatibility(jsonb) FROM PUBLIC,anon,authenticated;
CREATE FUNCTION public.reserve_distribution_upload_with_compatibility(p_release jsonb,p_declaration jsonb) RETURNS jsonb LANGUAGE plpgsql SECURITY DEFINER SET search_path='' AS $$ DECLARE result jsonb; d public.distribution_compatibility_declarations; BEGIN
IF auth.uid() IS NULL OR NOT public.distribution_publisher_matches(auth.uid()) THEN RAISE EXCEPTION 'publisher_not_authorized' USING ERRCODE='PT403'; END IF;
PERFORM public.validate_distribution_compatibility(p_declaration);PERFORM pg_advisory_xact_lock(hashtext('sigabem-dist:'||(p_release->>'package_id')));
result:=public.reserve_distribution_upload(p_release);
SELECT * INTO d FROM public.distribution_compatibility_declarations WHERE package_id=p_release->>'package_id' AND package_version=p_release->>'package_version';
IF FOUND THEN IF d.sha256 IS DISTINCT FROM p_release->>'sha256' OR d.declaration IS DISTINCT FROM p_declaration THEN RAISE EXCEPTION 'compatibility_conflict' USING ERRCODE='PT409'; END IF;
ELSIF result->>'status'='already_published' THEN RAISE EXCEPTION 'published_metadata_immutable' USING ERRCODE='PT409';
ELSE INSERT INTO public.distribution_compatibility_declarations(package_id,package_version,sha256,declaration) VALUES(p_release->>'package_id',p_release->>'package_version',p_release->>'sha256',p_declaration); END IF;
RETURN result; END $$;
REVOKE ALL ON FUNCTION public.reserve_distribution_upload_with_compatibility(jsonb,jsonb) FROM PUBLIC,anon;
GRANT EXECUTE ON FUNCTION public.reserve_distribution_upload_with_compatibility(jsonb,jsonb) TO authenticated;
CREATE FUNCTION public.reserve_distribution_upload_v2_with_compatibility(p_release jsonb,p_distribution jsonb,p_index_sha256 text,p_index_bytes bigint,p_declaration jsonb) RETURNS jsonb LANGUAGE plpgsql SECURITY DEFINER SET search_path='' AS $$ DECLARE result jsonb; d public.distribution_compatibility_declarations; BEGIN
IF auth.uid() IS NULL OR NOT public.distribution_publisher_matches(auth.uid()) THEN RAISE EXCEPTION 'publisher_not_authorized' USING ERRCODE='PT403'; END IF;
PERFORM public.validate_distribution_compatibility(p_declaration);PERFORM pg_advisory_xact_lock(hashtext('sigabem-dist:'||(p_release->>'package_id')));
result:=public.reserve_distribution_upload_v2(p_release,p_distribution,p_index_sha256,p_index_bytes);
SELECT * INTO d FROM public.distribution_compatibility_declarations WHERE package_id=p_release->>'package_id' AND package_version=p_release->>'package_version';
IF FOUND THEN IF d.sha256 IS DISTINCT FROM p_release->>'sha256' OR d.declaration IS DISTINCT FROM p_declaration THEN RAISE EXCEPTION 'compatibility_conflict' USING ERRCODE='PT409'; END IF;
ELSIF result->>'status'='already_published' THEN RAISE EXCEPTION 'published_metadata_immutable' USING ERRCODE='PT409';
ELSE INSERT INTO public.distribution_compatibility_declarations(package_id,package_version,sha256,declaration) VALUES(p_release->>'package_id',p_release->>'package_version',p_release->>'sha256',p_declaration); END IF;
RETURN result; END $$;
REVOKE ALL ON FUNCTION public.reserve_distribution_upload_v2_with_compatibility(jsonb,jsonb,text,bigint,jsonb) FROM PUBLIC,anon;
GRANT EXECUTE ON FUNCTION public.reserve_distribution_upload_v2_with_compatibility(jsonb,jsonb,text,bigint,jsonb) TO authenticated;
CREATE FUNCTION public.distribution_catalog_v3() RETURNS jsonb LANGUAGE plpgsql STABLE SECURITY DEFINER SET search_path='' AS $$ BEGIN
IF auth.uid() IS NULL OR NOT public.can_read_distribution() THEN RAISE EXCEPTION 'reader_not_authorized' USING ERRCODE='PT403'; END IF;
RETURN coalesce((SELECT jsonb_agg(to_jsonb(h)||jsonb_build_object('manifest_schema_version',d.declaration->'manifest_schema_version','compatibility',d.declaration->'compatibility') ORDER BY h.created_at DESC,h.package_id,h.package_version) FROM (SELECT DISTINCT ON(package_id) * FROM public.distribution_release_history ORDER BY package_id,release_sequence DESC) h LEFT JOIN public.distribution_compatibility_declarations d ON d.package_id=h.package_id AND d.package_version=h.package_version AND d.sha256=h.sha256),'[]'::jsonb); END $$;
REVOKE ALL ON FUNCTION public.distribution_catalog_v3() FROM PUBLIC,anon;
GRANT EXECUTE ON FUNCTION public.distribution_catalog_v3() TO authenticated;