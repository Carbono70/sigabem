const assert=require('node:assert/strict');
const fs=require('node:fs');
const vm=require('node:vm');
const script=fs.readFileSync(require('node:path').join(__dirname,'../web/app.js'),'utf8');
const code=script.match(/^function formValues\(\).*$/m)[0];
const fields=[
  {name:'hit',type:'radio',value:'building',checked:false},
  {name:'hit',type:'radio',value:'chosen-point',checked:true},
  {name:'hit',type:'radio',value:'last-label',checked:false},
  {name:'confirm',type:'checkbox',checked:false},
  {name:'name',type:'text',value:'Nome com acento'},
];
const ctx=vm.createContext({$:()=>({querySelectorAll:()=>fields})});
vm.runInContext(code,ctx);
const values=JSON.parse(JSON.stringify(vm.runInContext('formValues()',ctx)));
assert.deepEqual(values,{hit:'chosen-point',confirm:false,name:'Nome com acento'});
console.log('Formulários: escolha marcada preservada entre objetos sobrepostos.');
