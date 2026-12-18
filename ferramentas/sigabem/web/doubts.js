/* Cartographic review notes, deliberately stored as labels rather than POIs. */
(function(root){
 const isLayer=e=>e?.data?.purpose==='review_doubts';
 const isNote=d=>d?.annotation_kind==='doubt';
 function defaults(coordinate,text,presentation='question'){return {type:'label',annotation_kind:'doubt',presentation:presentation==='text'?'text':'question',text:String(text).trim(),note_status:'pendente',geometry:{type:'Point',coordinates:[...coordinate]},color:'#dc2626',fontSize:14,visible:true};}
 function view(d,black=false){const question=d.presentation!=='text';return {text:question?'?':d.text||'',font:question?'bold 30px "Segoe UI",sans-serif':`${d.italic?'italic ':''}${d.fontSize||14}px "Segoe UI",sans-serif`,color:black?'#111111':question?'#dc2626':d.color||'#dc2626',box:!question};}
 const help='<h3>Observações e notas → Dúvidas</h3><p>Selecione Dúvidas e use a interrogação para marcar uma dúvida ou a ferramenta de texto para inserir uma caixa. Escreva a questão no diálogo. Ao selecionar a anotação, você pode editar o texto, alternar a apresentação e marcar como pendente ou resolvida. As anotações podem ser movidas, ocultadas e desfeitas; não são destinos e não alteram conexões ou atributos dos caminhos.</p>';
 root.Doubts={isLayer,isNote,defaults,view,help};if(typeof module!=='undefined')module.exports=root.Doubts;
})(typeof window==='undefined'?globalThis:window);
