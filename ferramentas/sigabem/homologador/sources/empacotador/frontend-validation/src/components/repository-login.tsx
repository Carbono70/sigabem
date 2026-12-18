import { useState, type FormEvent } from "react";
import { LogIn, UserPlus } from "lucide-react";
import { Button } from "./ui/button";
import { Input } from "./ui/input";
import { supabase } from "@/integrations/supabase/client";
export function RepositoryLogin() {
  const [email, setEmail] = useState(""); const [password, setPassword] = useState("");
  const [signup, setSignup] = useState(false); const [busy, setBusy] = useState(false); const [message, setMessage] = useState("");
  async function submit(e: FormEvent) {
    e.preventDefault(); setBusy(true); setMessage("");
    try {
      const { error } = signup ? await supabase.auth.signUp({ email, password, options: { emailRedirectTo: window.location.origin } }) : await supabase.auth.signInWithPassword({ email, password });
      setPassword("");
      setMessage(error ? "Não foi possível entrar ou cadastrar. Confira seus dados e a conexão." : signup ? "Confira seu e-mail para confirmar o cadastro. O acesso aos mapas depende de aprovação." : "Entrada concluída. Conferindo autorização…");
    } catch { setMessage("Sem conexão. Seu mapa offline continua disponível."); }
    finally { setBusy(false); }
  }
  return <form className="space-y-3" onSubmit={e => void submit(e)}>
    <p>Repositório privado para validadores aprovados. O cadastro não concede acesso aos mapas.</p>
    <label className="block">E-mail<Input type="email" autoComplete="email" required value={email} onChange={e => setEmail(e.target.value)} /></label>
    <label className="block">Senha<Input type="password" autoComplete={signup ? "new-password" : "current-password"} required minLength={8} value={password} onChange={e => setPassword(e.target.value)} /></label>
    <Button type="submit" className="w-full" disabled={busy}><LogIn aria-hidden />{busy ? "Aguarde…" : signup ? "Criar cadastro" : "Entrar no repositório"}</Button>
    <Button type="button" variant="outline" className="w-full" disabled={busy} onClick={() => { setSignup(!signup); setMessage(""); }}><UserPlus aria-hidden />{signup ? "Já tenho cadastro" : "Ainda não tenho cadastro"}</Button>
    {message && <p role="status">{message}</p>}
  </form>;
}