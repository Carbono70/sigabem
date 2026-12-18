"use strict";
const docElement=id=>document.getElementById(id);
let documentationCatalogue=null,currentDocument=null,requestedDocument=null,documentSequence=0;
const normalized=value=>value.normalize("NFD").replace(/[\u0300-\u036f]/g,"").toLowerCase();
function docsNode(tag,text,parent){const element=document.createElement(tag);if(text!==undefined)element.textContent=text;if(parent)parent.append(element);return element}
async function documentationApi(path){const response=await fetch(path,{cache:"no-store"});const value=await response.json();if(!response.ok)throw Error(value.error||"Não foi possível consultar a documentação local");return value}
function renderDocumentationList(){
 const list=docElement("documentationList");list.replaceChildren();if(!documentationCatalogue)return;
 const query=normalized(docElement("documentationSearch").value.trim()),group=docElement("documentationGroup").value;
 const rows=documentationCatalogue.documents.filter(row=>(!group||row.group===group)&&(!query||normalized(`${row.title} ${row.description} ${row.filename}`).includes(query)));
 docElement("documentationCount").textContent=`${rows.length} de ${documentationCatalogue.documents.length} documento(s).`;
 for(const [id,title] of Object.entries(documentationCatalogue.groups)){
  const entries=rows.filter(row=>row.group===id);if(!entries.length)continue;
  docsNode("h3",title,list);const items=docsNode("ul",undefined,list);items.className="docs-index";
  for(const row of entries){const item=docsNode("li",undefined,items);const link=docsNode("a",row.title,item);link.href="/documentacao?document="+encodeURIComponent(row.id);
   if(row.id===requestedDocument)link.setAttribute("aria-current","page");
   if(!row.available){link.removeAttribute("href");link.setAttribute("aria-disabled","true");docsNode("p","Documento local indisponível.",item).className="help"}
   else link.onclick=event=>{event.preventDefault();void showDocument(row.id,true)};
   docsNode("p",row.description,item).className="help";
  }
 }
 if(!rows.length)docsNode("p","Nenhum documento corresponde à busca. Altere o assunto ou a categoria.",list);
}
async function showDocument(id,focus=false){
 const entry=documentationCatalogue?.documents.find(row=>row.id===id);if(!entry?.available)return;
 const sequence=++documentSequence;requestedDocument=id;currentDocument=null;
 docElement("downloadDocument").disabled=true;docElement("documentContent").textContent="";docElement("documentMetadata").textContent="";
 docElement("documentTitle").textContent=entry.title;docElement("documentDescription").textContent=entry.description;
 docElement("documentState").textContent="Lendo o documento local…";docElement("documentReader").setAttribute("aria-busy","true");renderDocumentationList();
 history.replaceState(null,"","/documentacao?document="+encodeURIComponent(id));
 try{const value=await documentationApi("/api/documentation/"+encodeURIComponent(id));if(sequence!==documentSequence)return;
  if(value.id!==id)throw Error("Resposta pertence a outro documento");currentDocument=value;
  docElement("documentContent").textContent=value.text;
  docElement("documentMetadata").textContent=JSON.stringify({filename:value.filename,bytes:value.bytes,sha256:value.sha256,read_only:value.read_only},null,2);
  docElement("documentState").textContent=`${documentationCatalogue.groups[value.group]} · ${value.filename}. ${value.group==="history"?"Registro histórico; consulte o guia para o estado atual.":"Documento da cópia local; confira o escopo informado."}`;
  docElement("downloadDocument").disabled=false;
  if(focus)docElement("documentReader").focus();
 }catch(error){if(sequence===documentSequence)docElement("documentState").textContent=error.message}
 finally{if(sequence===documentSequence)docElement("documentReader").setAttribute("aria-busy","false")}
}
docElement("documentationSearch").oninput=renderDocumentationList;
docElement("documentationGroup").onchange=renderDocumentationList;
docElement("downloadDocument").onclick=async()=>{
 const value=currentDocument;if(!value)return;
 try{const bytes=new TextEncoder().encode(value.text);const checksum=[...new Uint8Array(await crypto.subtle.digest("SHA-256",bytes))].map(n=>n.toString(16).padStart(2,"0")).join("");
  if(currentDocument!==value)return;
  if(checksum!==value.sha256||bytes.length!==value.bytes)throw Error("Conteúdo difere dos bytes informados; recarregue o documento");
  const url=URL.createObjectURL(new Blob([bytes],{type:value.content_type}));const link=document.createElement("a");link.href=url;link.download=value.filename;document.body.append(link);link.click();link.remove();setTimeout(()=>URL.revokeObjectURL(url),1000);
 }catch(error){docElement("documentState").textContent=error.message}
};
(async()=>{try{
 documentationCatalogue=await documentationApi("/api/documentation");
 for(const [id,title] of Object.entries(documentationCatalogue.groups)){const option=docsNode("option",title,docElement("documentationGroup"));option.value=id}
 docElement("documentationStatus").textContent=`Empacotador ${documentationCatalogue.packager_version} · ${documentationCatalogue.documents.length} documentos no catálogo.${documentationCatalogue.issues.length?" Há documentos locais indisponíveis; confira a lista.":" Catálogo local conferido."}`;
 renderDocumentationList();const selected=new URL(location.href).searchParams.get("document");
 if(selected&&!documentationCatalogue.documents.some(row=>row.id===selected))docElement("documentationStatus").textContent+=" Documento solicitado fora do catálogo; exibindo o guia atual.";
 await showDocument(documentationCatalogue.documents.some(row=>row.id===selected)?selected:documentationCatalogue.default_document);
 }catch(error){docElement("documentationStatus").textContent=error.message;docElement("documentState").textContent="A documentação não pôde ser carregada.";docElement("documentReader").setAttribute("aria-busy","false")}
})();
