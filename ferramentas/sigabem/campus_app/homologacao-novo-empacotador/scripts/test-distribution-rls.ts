/** Administrative DB isolation test; synthetic identities only, everything rolled back. */
import postgres from "postgres";
const connection = process.env['SUPABASE_DB_URL'];
if (!connection) throw new Error("Managed database environment required.");
const sql = postgres(connection, { max: 1 });
const uid = "00000000-0000-4000-8000-000000000123";
const other = "00000000-0000-4000-8000-000000000124";
const email = "rls-fixture@example.test";
const rollback = new Error("ROLLBACK_TEST_ONLY");
function check(value: unknown, expected: unknown, label: string) { if (value !== expected) throw new Error(`RLS assertion failed: ${label}`); console.log(`PASS ${label}`); }
try {
  await sql.begin(async tx => {
    await tx`insert into public.distribution_validators(user_id,email,active) values (${uid},${email},true)`;
    const match = async (id: string, e: string | null, confirmed: boolean) => (await tx`select public.distribution_validator_matches(${id}::uuid,${e},${confirmed}) as allowed`)[0]?.allowed;
    check(await match(other,email,false),false,"email requires confirmation");
    check(await match(other,email,true),true,"confirmed allowlisted email");
    check(await match(uid,null,false),true,"explicit user ID");
    check(await match(other,"other@example.test",true),false,"different identity denied");
    await tx`select set_config('request.jwt.claims',${JSON.stringify({ sub: uid, role: "authenticated" })},true)`;
    await tx.unsafe("SET LOCAL ROLE authenticated");
    check((await tx`select public.can_read_distribution() as allowed`)[0]?.allowed,true,"authenticated explicit-ID approval under real DB role");
    check(Number((await tx`select count(*) as n from public.distribution_releases`)[0]?.n) > 0,true,"approved reads registered release");
    const objects = await tx`select bucket_id,name from storage.objects`;
    check(objects.some(o => o.bucket_id === "map-distributions-private" && String(o.name).startsWith("packages/")),true,"approved reads registered object");
    check(objects.some(o => String(o.name).startsWith("catalog/")),false,"private catalog artifacts denied");
    check(objects.some(o => o.bucket_id !== "map-distributions-private"),false,"other bucket denied");
    check(Number((await tx`select count(*) as n from storage.objects where name='packages/unregistered.zip'`)[0]?.n),0,"unregistered path denied");
    await tx.unsafe("RESET ROLE");
    await tx`update public.distribution_validators set active=false where user_id=${uid}::uuid and email=${email}`;
    await tx.unsafe("SET LOCAL ROLE authenticated");
    check((await tx`select public.can_read_distribution() as allowed`)[0]?.allowed,false,"revoked approval denied");
    check(Number((await tx`select count(*) as n from public.distribution_releases`)[0]?.n),0,"revoked catalog denied");
    check(Number((await tx`select count(*) as n from storage.objects`)[0]?.n),0,"revoked storage denied");
    await tx.unsafe("RESET ROLE");
    await tx`select set_config('request.jwt.claims',${JSON.stringify({ sub: other, role: "authenticated", email, email_verified: true })},true)`;
    await tx.unsafe("SET LOCAL ROLE authenticated");
    check((await tx`select public.can_read_distribution() as allowed`)[0]?.allowed,false,"unlisted role and forged metadata do not authorize");
    check((await tx`select has_table_privilege('authenticated','public.distribution_releases','INSERT') as allowed`)[0]?.allowed,false,"authenticated metadata write denied");
    check((await tx`select has_table_privilege('authenticated','public.distribution_validators','SELECT') as allowed`)[0]?.allowed,false,"allowlist hidden");
    await tx.unsafe("RESET ROLE"); await tx.unsafe("SET LOCAL ROLE anon");
    check((await tx`select has_table_privilege('anon','public.distribution_releases','SELECT') as allowed`)[0]?.allowed,false,"anon catalog grant denied");
    check(Number((await tx`select count(*) as n from storage.objects`)[0]?.n),0,"anon objects denied");
    throw rollback;
  });
} catch (e) { if (e !== rollback) throw e; console.log("All synthetic changes rolled back; no Auth accounts created."); }
finally { await sql.end(); }
