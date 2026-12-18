/** Administrative process only. Never imported in browser/server routes. */
import { createClient } from "@supabase/supabase-js";
const [action, kind, identity] = process.argv.slice(2);
const base = process.env['SUPABASE_URL']; const key = process.env['SUPABASE_SERVICE_ROLE_KEY'];
if (!base || !key) throw new Error("Execute somente no ambiente administrativo gerenciado.");
if (!["approve", "revoke", "list"].includes(action ?? "")) throw new Error("Use approve|revoke email|user_id valor, ou list.");
const client = createClient(base, key, { auth: { persistSession: false, autoRefreshToken: false } });
if (action === "list") {
  const { data, error } = await client.from("distribution_validators").select("id,user_id,email,active");
  if (error) throw new Error("Consulta administrativa falhou."); console.log(JSON.stringify(data));
} else {
  if (!identity || !["email", "user_id"].includes(kind ?? "")) throw new Error("Identidade obrigatória.");
  const value = kind === "email" ? identity.trim().toLowerCase() : identity;
  if (kind === "email" ? !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(value) : !/^[0-9a-f-]{36}$/i.test(value)) throw new Error("Identidade inválida.");
  const { data, error } = await client.from("distribution_validators").select("id").eq(kind ?? "", value);
  if (error) throw new Error("Consulta administrativa falhou.");
  const active = action === "approve";
  const result = data?.length ? await client.from("distribution_validators").update({ active }).eq(kind ?? "", value) : active ? await client.from("distribution_validators").insert({ [kind ?? ""]: value, active }) : { error: null };
  if (result.error) throw new Error("Alteração administrativa falhou.");
  console.log(active ? "Autorização registrada. Nenhuma conta ou convite criado." : "Autorização revogada. Arquivos offline não são apagados.");
}
