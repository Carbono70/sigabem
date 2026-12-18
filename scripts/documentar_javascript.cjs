// Analisa fontes locais com o compilador TypeScript existente, sem executar módulos.
const fs = require('node:fs');
const path = require('node:path');
const [inventory, compiler, root] = process.argv.slice(2);
const ts = require(compiler);
const rows = JSON.parse(fs.readFileSync(inventory, 'utf8'));
for (const row of rows) {
  if (!['js','ts','tsx','jsx','mjs','cjs'].includes(row.language)) continue;
  const source = fs.readFileSync(path.join(root, row.path), 'utf8');
  const kind = row.language === 'tsx' ? ts.ScriptKind.TSX : row.language === 'jsx' ? ts.ScriptKind.JSX : row.language === 'ts' ? ts.ScriptKind.TS : ts.ScriptKind.JS;
  const tree = ts.createSourceFile(row.path, source, ts.ScriptTarget.Latest, true, kind);
  row.symbols = []; row.imports = []; row.routes = [];
  const line = n => tree.getLineAndCharacterOfPosition(n.getStart(tree)).line + 1;
  const end = n => tree.getLineAndCharacterOfPosition(n.getEnd()).line + 1;
  const visit = (node, parent = '') => {
    if (ts.isImportDeclaration(node) || ts.isExportDeclaration(node) && node.moduleSpecifier) row.imports.push({line:line(node), text:node.getText(tree)});
    const named = ts.isFunctionDeclaration(node) || ts.isMethodDeclaration(node) || ts.isClassDeclaration(node) || ts.isInterfaceDeclaration(node) || ts.isTypeAliasDeclaration(node) || ts.isEnumDeclaration(node);
    const variable = ts.isVariableDeclaration(node) && node.initializer && (ts.isArrowFunction(node.initializer) || ts.isFunctionExpression(node.initializer));
    if ((named || variable) && node.name) {
      const name = parent + node.name.getText(tree);
      const fn = variable ? node.initializer : node;
      const body = fn.body;
      const headerEnd = body ? body.getStart(tree) : ts.isClassDeclaration(node) || ts.isInterfaceDeclaration(node) ? source.indexOf('{',node.getStart(tree)) : node.getEnd();
      const header = source.slice(node.getStart(tree),headerEnd);
      const symbol = {name,kind:ts.isClassDeclaration(node)?'class':'function',line:line(node),end:end(node),signature:header.trim(),doc:(node.jsDoc || []).map(d=>d.getText(tree)).join('\n'),calls:[],returns:[],raises:[],guards:[]};
      if (body && !ts.isClassDeclaration(node)) {
        const inspect = n => {
          if (n !== body && (ts.isFunctionDeclaration(n) || ts.isArrowFunction(n) || ts.isFunctionExpression(n) || ts.isClassDeclaration(n))) return;
          if (ts.isCallExpression(n)) symbol.calls.push(n.expression.getText(tree));
          if (ts.isReturnStatement(n)) symbol.returns.push(n.expression ? n.expression.getText(tree) : 'undefined');
          if (ts.isThrowStatement(n)) symbol.raises.push(n.expression.getText(tree));
          if (ts.isIfStatement(n) || ts.isWhileStatement(n)) symbol.guards.push({line:line(n),text:n.expression.getText(tree)});
          ts.forEachChild(n, inspect);
        };
        inspect(body);
      }
      for (const key of ['calls','returns','raises']) symbol[key]=[...new Set(symbol[key])].sort();
      row.symbols.push(symbol);
      ts.forEachChild(node, child=>visit(child, name+'.'));
    } else ts.forEachChild(node, child=>visit(child,parent));
  };
  visit(tree);
  if (tree.parseDiagnostics.length) row.parse_error = tree.parseDiagnostics.map(d=>ts.flattenDiagnosticMessageText(d.messageText,' ')).join('; ');
}
fs.writeFileSync(inventory,JSON.stringify(rows,null,2)+'\n','utf8');
