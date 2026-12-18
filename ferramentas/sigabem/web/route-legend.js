/* Local map conventions. Does not infer accessibility from measured inclination. */
(function(root){
  const fields=['caminho','acessivel','piso_tatil','rampa','escada','rua','rua_terra','rua_pavimentada','faixa_pedestre','slope_grade','piso'];
  function apply(d,old){
    if(d.type!=='route')return d;
    if(old&&!fields.some(k=>d[k]!==old[k]))return d;
    const on=k=>!!d[k]&&(!old||!old[k]);
    if(on('escada')){d.acessivel=false;d.piso_tatil=false;d.rampa=false;d.rua=false;d.faixa_pedestre=false}
    else if(on('rua')){d.faixa_pedestre=false;d.escada=false;d.rampa=false;d.piso_tatil=false;d.acessivel=false}
    else if(on('faixa_pedestre')){d.rua=false;d.escada=false;d.rampa=false}
    else if(on('rampa')||on('piso_tatil')||on('acessivel')){d.escada=false;d.rua=false;if(on('rampa'))d.faixa_pedestre=false}
    if(old?.acessivel&&!d.acessivel){d.piso_tatil=false;d.rampa=false}
    if(d.faixa_pedestre){d.rua=false;d.rampa=false;d.escada=false;d.caminho=true}
    else if(d.rua){
      d.caminho=false;d.acessivel=false;d.piso_tatil=false;d.rampa=false;d.escada=false;
      d.rua_terra=!!d.rua_terra;d.rua_pavimentada=!d.rua_terra;
      d.piso=d.rua_terra?'Solo natural':d.piso==='Bloco intertravado'?'Bloco intertravado':'Pedra';
    }else{
      d.caminho=true;
      if(d.escada){d.acessivel=false;d.piso_tatil=false;d.rampa=false}
      else{
        if(d.piso_tatil||d.rampa)d.acessivel=true;
        if(d.rampa)d.slope_grade='alto';
      }
    }
    if(!d.rua){d.rua_terra=false;d.rua_pavimentada=false}
    for(const key of ['direcional','alerta','interrupcoes'])if(!d.piso_tatil)d['tatil_'+key]=false;
    if(d.piso_tatil&&!['direcional','alerta','interrupcoes'].some(k=>d['tatil_'+k]))d.tatil_direcional=true;
    const color=d.faixa_pedestre?'#2275b6':d.rua?'#FFD400':d.escada?'#374955':d.piso_tatil?'#168b75':d.acessivel?'#a75e9d':'#374955';
    d.style={...d.style,color,dashed:!!(d.faixa_pedestre||(d.rua?d.rua_terra:d.escada||d.rampa))};
    return d;
  }
  const help=`<h3>Legenda automática dos segmentos</h3><p>Convenções deste mapa: os atributos definem a cor e o traço. Aplicadas na criação e ao alterar classificação, piso ou aclive. Traçados, medidas e estilos antigos não são alterados apenas por abrir ou mover um objeto.</p><ul><li><b>Verde:</b> caminho acessível com piso tátil.</li><li><b>Roxo:</b> caminho acessível sem piso tátil.</li><li><b>Grafite contínuo:</b> caminho não acessível, sem piso tátil.</li><li><b>Grafite pontilhado:</b> escada, sem acessibilidade e sem piso tátil.</li><li><b>Verde ou roxo pontilhado:</b> rampa acessível, respectivamente com ou sem piso tátil. Aclive alto automático.</li><li><b>Azul pontilhado:</b> faixa de pedestre.</li><li><b>Amarelo pontilhado:</b> rua de terra, piso Solo natural.</li><li><b>Amarelo contínuo:</b> rua pavimentada, piso Pedra por padrão; Bloco intertravado também é válido.</li></ul><h3>Conexões e alertas táteis</h3><p>Os pequenos círculos roxos indicam nós compartilhados: extremos vinculados que se movem juntos. Aparecem apenas nos segmentos selecionados durante a edição de vértices, movimento, rotação, curvatura ou divisão. Não representam piso tátil.</p><p>Os pontos de alerta tátil usam um quadrado com L, T, A (ângulo), + ou • (início/fim), na cor definida para o ponto. Eles aparecem sobre os segmentos e podem ser ocultados nas subcamadas de Caminho tátil → Alerta. O símbolo indica a classificação registrada; a confirmação em campo continua necessária.</p><h3>Aclive e direção</h3><p>Leve: um plano inclinado. Moderado: dois. Alto/rampa: três. Cada símbolo é um triângulo retângulo cuja lateral alta fica no sentido da subida. Confirme a direção A → B ou B → A. Caminhos não acessíveis podem ter aclive alto, com linha grafite contínua, sem serem rampas. O aclive sozinho não atesta acessibilidade nem transforma um caminho em rampa.</p><p>Marcar Escada desmarca Acessível, Piso tátil e Rampa. Marcar Piso tátil ou Rampa implica acessibilidade. Desmarcar Acessível remove Piso tátil e Rampa, preservando o aclive. Rua, faixa e escada têm classificações distintas. Os trapézios de rampa são pontos e não seguem estas regras de segmentos. As cores temporárias de Ajustes continuam prevalecendo na exibição.</p>`;
  root.RouteLegend={apply,help};if(typeof module!=='undefined')module.exports=root.RouteLegend;
})(typeof window==='undefined'?globalThis:window);
