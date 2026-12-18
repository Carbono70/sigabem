import { z } from "zod";
import { hashBlob, parsePackage, readJson, type Parsed } from "./contract";
export const BUCKET = "tactile-missions-private";
export const REPOSITORY_LIMIT = 50 * 1024 * 1024;
export const repositoryConfig = {
  enabled: false,
  origin: "",
  publishableKey: "",
  projectId: "",
  teamId: "",
};
export type Config = typeof repositoryConfig;
const uuid = z.string().uuid();
const releaseSchema = z
  .object({
    package_id: z.string().min(1).max(180),
    project_id: z.string().min(1).max(180),
    title: z.string().min(1).max(160),
    sha256: z.string().regex(/^[a-f0-9]{64}$/),
    bytes: z.number().int().min(1).max(REPOSITORY_LIMIT),
    mission_count: z.number().int().min(1).max(1000),
    bucket: z.literal(BUCKET),
    object_path: z.string().regex(/^packages\/[0-9a-f-]{36}\/[0-9a-f-]{36}\.zip$/),
    created_at: z.string().optional(),
    release_sequence: z.number().optional(),
  })
  .passthrough();
export type Release = z.infer<typeof releaseSchema>;
export type Session = {
  access_token: string;
  expires_at: number;
  user: { id: string; email_confirmed_at?: string | null };
};
export type Declaration = {
  package_id: string;
  project_id: string;
  title: string;
  sha256: string;
  bytes: number;
  mission_count: number;
  module_version: 2;
};
const receiptSchema = z.object({
  status: z.enum(["already_published", "finalized"]),
  package_id: z.string(),
  sha256: z.string(),
  bytes: z.number().int(),
});
export function trustedOrigin(origin: string) {
  const u = new URL(origin);
  if (
    u.protocol !== "https:" ||
    !/^[a-z0-9-]+\.supabase\.co$/.test(u.hostname) ||
    u.port ||
    u.username ||
    u.password ||
    u.pathname !== "/" ||
    u.search ||
    u.hash
  )
    throw Error("Origem HTTPS do serviço inválida");
  return u.origin;
}
export async function downloadRelease(
  release: Release,
  signedUrl: string,
  origin: string,
  signal: AbortSignal,
  progress: (n: number, total: number) => void,
  fetcher: typeof fetch = fetch,
): Promise<Parsed> {
  release = releaseSchema.parse(release);
  const trusted = trustedOrigin(origin),
    url = new URL(signedUrl);
  if (
    url.origin !== trusted ||
    url.pathname !== `/storage/v1/object/sign/${BUCKET}/${release.object_path}` ||
    url.username ||
    url.password ||
    url.hash
  )
    throw Error("URL assinada não confiável");
  const response = await fetcher(url, {
    method: "GET",
    credentials: "omit",
    redirect: "error",
    signal,
  });
  if (!response.ok || !response.body) throw Error("Download não disponível");
  const length = response.headers.get("content-length");
  if (length && Number(length) !== release.bytes) throw Error("Tamanho declarado divergente");
  const reader = response.body.getReader(),
    parts: Blob[] = [];
  let loaded = 0;
  const abort = () => {
    void reader.cancel().catch(() => {});
  };
  signal.addEventListener("abort", abort, { once: true });
  try {
    for (;;) {
      signal.throwIfAborted();
      const { done, value } = await reader.read();
      signal.throwIfAborted();
      if (done) break;
      loaded += value.byteLength;
      if (loaded > release.bytes || loaded > REPOSITORY_LIMIT)
        throw Error("Download ultrapassou tamanho autorizado");
      parts.push(new Blob([value as BlobPart]));
      progress(loaded, release.bytes);
    }
  } catch (e) {
    await reader.cancel().catch(() => {});
    throw e;
  } finally {
    signal.removeEventListener("abort", abort);
  }
  if (loaded !== release.bytes) throw Error("Download incompleto");
  const blob = new Blob(parts);
  if ((await hashBlob(blob, signal)) !== release.sha256)
    throw Error("Hash real do download divergente");
  const parsed = await parsePackage(new Uint8Array(await blob.arrayBuffer()), signal),
    bundle = readJson(parsed.files["bundle.json"] ?? new Uint8Array()) as { title?: unknown };
  if (
    parsed.manifest.module_version !== 2 ||
    parsed.manifest.project_id !== release.project_id ||
    parsed.manifest.package_id !== release.package_id ||
    bundle.title !== release.title ||
    parsed.missions.length !== release.mission_count
  )
    throw Error("Identidade/projeto/título/contagem divergente do catálogo");
  return parsed;
}
export class Repository {
  session: Session | null = null;
  constructor(
    public config: Config = repositoryConfig,
    private fetcher: typeof fetch = fetch,
  ) {}
  private check() {
    if (!this.config.enabled)
      throw Error("Repositório indisponível: infraestrutura e configuração ainda não instaladas");
    trustedOrigin(this.config.origin);
    if (this.config.publishableKey.startsWith("sb_secret_"))
      throw Error("Somente chave publicável/anon");
    if (this.config.publishableKey.split(".").length === 3) {
      try {
        const raw = this.config.publishableKey.split(".")[1] ?? "",
          payload = JSON.parse(atob(raw.replace(/-/g, "+").replace(/_/g, "/")));
        if (payload.role !== "anon") throw Error("Chave não publicável");
      } catch {
        throw Error("Somente chave publicável/anon");
      }
    }
  }
  private authenticated() {
    this.check();
    if (!this.session || this.session.expires_at * 1000 <= Date.now()) {
      this.session = null;
      throw Error("Sessão expirada; entre novamente");
    }
  }
  private headers() {
    return {
      apikey: this.config.publishableKey,
      "Content-Type": "application/json",
      ...(this.session ? { Authorization: `Bearer ${this.session.access_token}` } : {}),
    };
  }
  async restore() {
    this.session = null;
  }
  async signIn(email: string, password: string) {
    this.check();
    this.session = null;
    const r = await this.fetcher(`${this.config.origin}/auth/v1/token?grant_type=password`, {
      method: "POST",
      headers: this.headers(),
      body: JSON.stringify({ email, password }),
      redirect: "error",
    });
    if (!r.ok) throw Error("Não foi possível entrar no repositório");
    const s = await r.json();
    if (!s.user?.email_confirmed_at || typeof s.access_token !== "string")
      throw Error("Confirme o e-mail para acessar missões");
    const expires_at = s.expires_at ?? Math.floor(Date.now() / 1000) + s.expires_in;
    if (!Number.isFinite(expires_at)) throw Error("Sessão inválida");
    this.session = { access_token: s.access_token, expires_at, user: s.user };
  }
  private async rpc(name: string, args: unknown) {
    this.authenticated();
    const r = await this.fetcher(`${this.config.origin}/rest/v1/rpc/${name}`, {
      method: "POST",
      headers: this.headers(),
      body: JSON.stringify(args),
      redirect: "error",
    });
    if (r.status === 401) this.session = null;
    if (!r.ok)
      throw Error(
        r.status === 409
          ? "Conflito de identidade do pacote"
          : "Operação não autorizada ou infraestrutura indisponível",
      );
    return r.json();
  }
  async list() {
    return z
      .array(releaseSchema)
      .max(5000)
      .parse(await this.rpc("list_tactile_packages", {}));
  }
  async download(
    release: Release,
    signal: AbortSignal,
    progress: (n: number, total: number) => void,
  ) {
    this.authenticated();
    release = releaseSchema.parse(release);
    const r = await this.fetcher(
      `${this.config.origin}/storage/v1/object/sign/${BUCKET}/${release.object_path}`,
      {
        method: "POST",
        headers: this.headers(),
        body: JSON.stringify({ expiresIn: 120 }),
        signal,
        redirect: "error",
      },
    );
    if (!r.ok) throw Error("Não foi possível autorizar download");
    const { signedURL } = await r.json();
    if (
      typeof signedURL !== "string" ||
      !signedURL.startsWith(`/object/sign/${BUCKET}/${release.object_path}?`)
    )
      throw Error("URL assinada não confiável");
    return downloadRelease(
      release,
      `${this.config.origin}/storage/v1${signedURL}`,
      this.config.origin,
      signal,
      progress,
      this.fetcher,
    );
  }
  private confirmation(raw: unknown, d: Pick<Declaration, "package_id" | "sha256" | "bytes">) {
    const result = receiptSchema.parse(raw);
    if (
      result.package_id !== d.package_id ||
      result.sha256 !== d.sha256 ||
      result.bytes !== d.bytes
    )
      throw Error("Confirmação divergente");
    return result;
  }
  async finalize(uploadId: string, declaration: Declaration) {
    uuid.parse(uploadId);
    return this.confirmation(
      await this.rpc("finalize_tactile_upload", { p_upload_id: uploadId }),
      declaration,
    );
  }
  async abandon(uploadId: string) {
    uuid.parse(uploadId);
    return z
      .object({ status: z.string() })
      .passthrough()
      .parse(await this.rpc("abandon_tactile_upload", { p_upload_id: uploadId }));
  }
  async publishMissions(blob: Blob, signal?: AbortSignal) {
    this.authenticated();
    if (blob.size < 1 || blob.size > REPOSITORY_LIMIT)
      throw Error("Missões do repositório limitadas a 50 MiB");
    const p = await parsePackage(new Uint8Array(await blob.arrayBuffer()), signal);
    if (p.manifest.module_version !== 2) throw Error("Repositório exige módulo 2");
    const b = readJson(p.files["bundle.json"] ?? new Uint8Array()) as { title: string };
    const d: Declaration = {
      package_id: p.manifest.package_id,
      project_id: p.manifest.project_id,
      title: b.title,
      sha256: await hashBlob(blob, signal),
      bytes: blob.size,
      mission_count: p.missions.length,
      module_version: 2,
    };
    const raw = await this.rpc("reserve_tactile_upload", { p_release: d });
    if (raw.status === "already_published") return this.confirmation(raw, d);
    const reserved = z
      .object({
        status: z.literal("reserved"),
        upload_id: uuid,
        expires_at: z.string(),
        module_version: z.literal(2),
      })
      .and(releaseSchema)
      .parse(raw);
    for (const [k, v] of Object.entries(d))
      if (reserved[k as keyof typeof reserved] !== v) throw Error("Reserva divergente do pedido");
    if (
      Date.parse(reserved.expires_at) <= Date.now() ||
      !Number.isFinite(Date.parse(reserved.expires_at))
    )
      throw Error("Reserva expirada");
    const uploadId = reserved.upload_id;
    try {
      const r = await this.fetcher(
        `${this.config.origin}/storage/v1/object/${BUCKET}/${reserved.object_path}`,
        {
          method: "POST",
          headers: { ...this.headers(), "Content-Type": "application/zip", "x-upsert": "false" },
          body: blob,
          ...(signal ? { signal } : {}),
          redirect: "error",
        },
      );
      if (!r.ok && r.status !== 409) throw Error("Upload não concluído");
      signal?.throwIfAborted();
    } catch (e) {
      await this.abandon(uploadId).catch(() => {});
      throw e;
    }
    // Do not abandon after uncertain finalize: publication may have committed. Retry same upload ID.
    try {
      return await this.finalize(uploadId, d);
    } catch {
      try {
        return await this.finalize(uploadId, d);
      } catch {
        throw new PublicationPending(uploadId, d);
      }
    }
  }
  async logout() {
    try {
      if (this.session && this.config.enabled)
        await this.fetcher(`${this.config.origin}/auth/v1/logout`, {
          method: "POST",
          headers: this.headers(),
          redirect: "error",
        });
    } catch {
    } finally {
      this.session = null;
    }
  }
}
export class PublicationPending extends Error {
  constructor(
    public uploadId: string,
    public declaration: Declaration,
  ) {
    super(
      "Confirmação pendente: tente finalizar a mesma reserva novamente; não houve confirmação de publicação",
    );
  }
}

