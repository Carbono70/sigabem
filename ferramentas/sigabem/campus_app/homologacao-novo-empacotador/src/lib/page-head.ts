import { HOMOLOGATION_TITLE } from "./homologation";

export function pageHead(title: string, description: string) {
  const pageTitle = title === "Início" ? HOMOLOGATION_TITLE : `${title} — ${HOMOLOGATION_TITLE}`;
  return { meta: [
    { title: pageTitle }, { name: "description", content: description },
    { property: "og:title", content: pageTitle }, { property: "og:description", content: description },
    { property: "og:type", content: "website" }, { name: "twitter:card", content: "summary" },
  ] };
}
