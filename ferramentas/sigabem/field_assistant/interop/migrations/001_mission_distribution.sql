-- DELIVERY ONLY — protocol 1. Never apply automatically; no evidence uploads.
begin;
create table public.tactile_repository_allowlist (
 id uuid primary key default gen_random_uuid(),project_id text not null,team_id text not null,
 role text not null check(role in ('reader','publisher')),user_id uuid references auth.users(id),email text,
 active boolean not null default true,check(user_id is not null or email is not null),
 check(email is null or email=lower(trim(email)))
);
grant select on public.tactile_repository_allowlist to authenticated;
grant all on public.tactile_repository_allowlist to service_role;
alter table public.tactile_repository_allowlist enable row level security;
-- No client membership writes; administrative grants only. Roles never live in profiles.
create function public.tactile_allowed(p_project_id text,p_team_id text,p_role text)
returns boolean language sql stable security definer set search_path=public,pg_temp as $$
 select exists(select 1 from auth.users u join public.tactile_repository_allowlist a
 on (a.user_id=u.id or a.email=lower(u.email)) where u.id=auth.uid() and u.email_confirmed_at is not null
 and a.active and a.project_id=p_project_id and a.team_id=p_team_id and a.role=p_role)
$$;
revoke all on function public.tactile_allowed(text,text,text) from public,anon;
grant execute on function public.tactile_allowed(text,text,text) to authenticated;
create table public.tactile_uploads (
 upload_id uuid primary key default gen_random_uuid(),package_id text not null,project_id text not null,team_id text not null,
 title text not null check(length(trim(title)) between 1 and 160),sha256 text not null check(sha256~'^[a-f0-9]{64}$'),
 bytes bigint not null check(bytes between 1 and 52428800),mission_count int not null check(mission_count between 1 and 1000),
 module_version int not null default 2 check(module_version=2),owner_id uuid not null references auth.users(id),
 object_path text not null unique,state text not null default 'reserved' check(state in ('reserved','finalized','abandoned')),
 expires_at timestamptz not null default now()+interval '30 minutes',created_at timestamptz not null default now()
);
grant select on public.tactile_uploads to authenticated;
grant all on public.tactile_uploads to service_role;
alter table public.tactile_uploads enable row level security;
create policy tactile_upload_owner on public.tactile_uploads for select to authenticated
 using(owner_id=auth.uid() and public.tactile_allowed(project_id,team_id,'publisher'));
create table public.tactile_packages (
 package_id text primary key,project_id text not null,team_id text not null,title text not null,
 sha256 text not null check(sha256~'^[a-f0-9]{64}$'),bytes bigint not null check(bytes between 1 and 52428800),
 mission_count int not null check(mission_count between 1 and 1000),module_version int not null check(module_version=2),
 bucket text not null default 'tactile-missions-private' check(bucket='tactile-missions-private'),object_path text not null unique,
 upload_id uuid not null unique references public.tactile_uploads(upload_id),created_at timestamptz not null default now(),
 release_sequence bigint generated always as identity
);
grant select on public.tactile_packages to authenticated;
grant all on public.tactile_packages to service_role;
alter table public.tactile_packages enable row level security;
create policy tactile_package_reader on public.tactile_packages for select to authenticated
 using(public.tactile_allowed(project_id,team_id,'reader'));
create function public.list_tactile_packages() returns jsonb language sql stable security definer set search_path=public,pg_temp as $$
 select coalesce(jsonb_agg(jsonb_build_object('package_id',p.package_id,'project_id',p.project_id,'title',p.title,'sha256',p.sha256,'bytes',p.bytes,'mission_count',p.mission_count,'bucket',p.bucket,'object_path',p.object_path,'created_at',p.created_at,'release_sequence',p.release_sequence) order by p.release_sequence desc),'[]'::jsonb)
 from public.tactile_packages p where public.tactile_allowed(p.project_id,p.team_id,'reader')
$$;
revoke all on function public.list_tactile_packages() from public,anon;
grant execute on function public.list_tactile_packages() to authenticated;
create function public.reserve_tactile_upload(p_release jsonb) returns jsonb language plpgsql security definer set search_path=public,pg_temp as $$
declare r public.tactile_uploads;pub public.tactile_packages;team text;key text;project text;new_id uuid:=gen_random_uuid();
begin
 if jsonb_typeof(p_release) is distinct from 'object' or not (p_release ?& array['package_id','project_id','title','sha256','bytes','mission_count','module_version'])
 or exists(select 1 from jsonb_object_keys(p_release) k where k not in ('package_id','project_id','title','sha256','bytes','mission_count','module_version')) then raise exception 'invalid release fields';end if;
 key:=p_release->>'package_id';project:=p_release->>'project_id';
 if jsonb_typeof(p_release->'package_id')<>'string' or key !~ '^[A-Za-z0-9_.:-]{1,180}$'
 or jsonb_typeof(p_release->'project_id')<>'string' or project !~ '^[A-Za-z0-9_.:-]{1,180}$'
 or jsonb_typeof(p_release->'title')<>'string' or length(trim(p_release->>'title')) not between 1 and 160
 or jsonb_typeof(p_release->'sha256')<>'string' or (p_release->>'sha256') !~ '^[a-f0-9]{64}$'
 or jsonb_typeof(p_release->'bytes')<>'number' or (p_release->>'bytes') !~ '^[0-9]+$' or (p_release->>'bytes')::numeric not between 1 and 52428800
 or jsonb_typeof(p_release->'mission_count')<>'number' or (p_release->>'mission_count') !~ '^[0-9]+$' or (p_release->>'mission_count')::numeric not between 1 and 1000
 or p_release->'module_version' <> '2'::jsonb then raise exception 'invalid release metadata';end if;
 -- Protocol has no team input. Select a single active publisher team server-side; ambiguous membership is denied.
 select min(a.team_id) into team from public.tactile_repository_allowlist a join auth.users u
 on (a.user_id=u.id or a.email=lower(u.email)) where u.id=auth.uid() and u.email_confirmed_at is not null
 and a.active and a.project_id=project and a.role='publisher'
 having count(distinct a.team_id)=1;
 if team is null then raise exception 'publisher denied or ambiguous team' using errcode='42501';end if;
 perform pg_advisory_xact_lock(hashtextextended(key,0));
 select * into pub from public.tactile_packages where package_id=key;
 if found then
  if pub.project_id<>project or pub.team_id<>team or pub.sha256<>p_release->>'sha256' or pub.bytes<>(p_release->>'bytes')::bigint
   or pub.title<>p_release->>'title' or pub.mission_count<>(p_release->>'mission_count')::int then raise exception 'package conflict' using errcode='PT409';end if;
  return jsonb_build_object('status','already_published','package_id',pub.package_id,'sha256',pub.sha256,'bytes',pub.bytes);
 end if;
 -- Any prior identity with different metadata conflicts, even after expiry/abandonment.
 if exists(select 1 from public.tactile_uploads u where u.package_id=key and
 (u.project_id<>project or u.team_id<>team or u.sha256<>p_release->>'sha256' or u.bytes<>(p_release->>'bytes')::bigint or u.title<>p_release->>'title' or u.mission_count<>(p_release->>'mission_count')::int))
 then raise exception 'package conflict' using errcode='PT409';end if;
 if exists(select 1 from public.tactile_uploads where package_id=key and owner_id<>auth.uid() and state='reserved' and expires_at>now()) then raise exception 'package reserved by another publisher' using errcode='PT409';end if;
 select * into r from public.tactile_uploads where package_id=key and owner_id=auth.uid() and state='reserved' and expires_at>now() order by created_at desc limit 1;
 if not found then
  insert into public.tactile_uploads(upload_id,package_id,project_id,team_id,title,sha256,bytes,mission_count,owner_id,object_path)
  values(new_id,key,project,team,p_release->>'title',p_release->>'sha256',(p_release->>'bytes')::bigint,(p_release->>'mission_count')::int,auth.uid(),'packages/'||new_id::text||'/'||gen_random_uuid()::text||'.zip') returning * into r;
 end if;
 return jsonb_build_object('status','reserved','upload_id',r.upload_id,'bucket','tactile-missions-private','object_path',r.object_path,'package_id',r.package_id,'project_id',r.project_id,'title',r.title,'sha256',r.sha256,'bytes',r.bytes,'mission_count',r.mission_count,'module_version',r.module_version,'expires_at',r.expires_at);
end $$;
revoke all on function public.reserve_tactile_upload(jsonb) from public,anon;
grant execute on function public.reserve_tactile_upload(jsonb) to authenticated;
create function public.finalize_tactile_upload(p_upload_id uuid) returns jsonb language plpgsql security definer set search_path=public,pg_temp as $$
declare r public.tactile_uploads;pub public.tactile_packages;meta jsonb;begin
 select * into r from public.tactile_uploads where upload_id=p_upload_id;
 if not found or r.owner_id<>auth.uid() or not public.tactile_allowed(r.project_id,r.team_id,'publisher') then raise exception 'finalize denied' using errcode='42501';end if;
 perform pg_advisory_xact_lock(hashtextextended(r.package_id,0));
 select * into r from public.tactile_uploads where upload_id=p_upload_id for update;
 if r.state='finalized' then return jsonb_build_object('status','finalized','package_id',r.package_id,'sha256',r.sha256,'bytes',r.bytes);end if;
 if r.state<>'reserved' or r.expires_at<=now() then raise exception 'reservation expired or abandoned';end if;
 select metadata into meta from storage.objects where bucket_id='tactile-missions-private' and name=r.object_path;
 if not found or (meta->>'size')::bigint is distinct from r.bytes or lower(meta->>'mimetype') is distinct from 'application/zip' then raise exception 'object missing or size/mime mismatch';end if;
 select * into pub from public.tactile_packages where package_id=r.package_id;
 if found then
  if pub.sha256<>r.sha256 or pub.bytes<>r.bytes or pub.project_id<>r.project_id or pub.team_id<>r.team_id or pub.title<>r.title or pub.mission_count<>r.mission_count then raise exception 'package conflict' using errcode='PT409';end if;
 else
  insert into public.tactile_packages(package_id,project_id,team_id,title,sha256,bytes,mission_count,module_version,object_path,upload_id)
  values(r.package_id,r.project_id,r.team_id,r.title,r.sha256,r.bytes,r.mission_count,2,r.object_path,r.upload_id);
 end if;
 update public.tactile_uploads set state='finalized' where upload_id=r.upload_id;
 return jsonb_build_object('status','finalized','package_id',r.package_id,'sha256',r.sha256,'bytes',r.bytes);
end $$;
revoke all on function public.finalize_tactile_upload(uuid) from public,anon;
grant execute on function public.finalize_tactile_upload(uuid) to authenticated;
create function public.abandon_tactile_upload(p_upload_id uuid) returns jsonb language plpgsql security definer set search_path=public,pg_temp as $$
declare r public.tactile_uploads;begin
 select * into r from public.tactile_uploads where upload_id=p_upload_id for update;
 if not found or r.owner_id<>auth.uid() or not public.tactile_allowed(r.project_id,r.team_id,'publisher') then raise exception 'abandon denied' using errcode='42501';end if;
 if r.state<>'finalized' then update public.tactile_uploads set state='abandoned' where upload_id=r.upload_id;end if;
 return jsonb_build_object('status',case when r.state='finalized' then 'finalized' else 'abandoned' end,'upload_id',r.upload_id);
end $$;
revoke all on function public.abandon_tactile_upload(uuid) from public,anon;
grant execute on function public.abandon_tactile_upload(uuid) to authenticated;
commit;

