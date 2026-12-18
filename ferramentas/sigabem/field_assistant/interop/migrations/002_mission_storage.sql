-- DELIVERY ONLY. Create/configure bucket using native Storage API, not SQL:
-- POST /storage/v1/bucket {"id":"tactile-missions-private","name":"tactile-missions-private",
-- "public":false,"file_size_limit":52428800,"allowed_mime_types":["application/zip"]}
-- Administrative setup only; browser never receives a secret key. Do NOT execute here.
begin;
create policy tactile_mission_upload on storage.objects for insert to authenticated
with check(bucket_id='tactile-missions-private' and exists(select 1 from public.tactile_uploads u
 where u.object_path=name and u.owner_id=auth.uid() and u.state='reserved' and u.expires_at>now()
 and public.tactile_allowed(u.project_id,u.team_id,'publisher')));
create policy tactile_mission_read on storage.objects for select to authenticated
using(bucket_id='tactile-missions-private' and exists(select 1 from public.tactile_packages p
 where p.object_path=name and public.tactile_allowed(p.project_id,p.team_id,'reader')));
-- No UPDATE, DELETE or upsert policies. Only administrators clean orphan objects through native Storage API.
-- Before deployment review OTHER existing storage policies: permissive policies are ORed;
-- no unrelated policy may grant access to this bucket. Private signed URLs are bearer capabilities
-- lasting 120 seconds: live authorization is checked at signature issuance, not revocable mid-GET.
commit;

