#!/usr/bin/env node
// What `unnoticed` asks about JavaScript and TypeScript, answered by the repository's own compiler.
//
//   stdin   {"from": <folder to resolve typescript from>, "items": [{"name", "source", "statements"}]}
//   stdout  [{"parses", "print", "defines", "statements": [[first line, last line, "if" | "call"]]}], or null
//           when the repository has no typescript with a JavaScript API
//
// `print` is the compiled code without what no unit test is expected to notice: types, comments,
// imports, sentences, styles and log lines. Two sources with the same print behave the same.
// `defines` says the source holds nothing but functions, classes and types.
import { createRequire } from 'node:module'
import { readFileSync } from 'node:fs'
import { join } from 'node:path'

const { from, items } = JSON.parse(readFileSync(0, 'utf8'))

function load() {
  try {
    const ts = createRequire(join(from, 'package.json'))('typescript')
    return ts.transpileModule ? ts : null
  } catch {
    return null
  }
}

const ts = load()
if (!ts) {
  process.stdout.write('null')
  process.exit(0)
}

const LOG = /^(console|log|logger)$/
const LEVEL = /^(debug|info|warn|error|fatal|log|trace)$/
const CLASSES = /^(className|class)$/
const SHOWN = /^(style|title|alt|placeholder|aria-.*)$/
const WORDS = /\p{L}{2,}[^\p{L}\d\s]*\s+[^\p{L}\d\s]*\p{L}{2,}/u
const QUERY =
  /\\|\b(select\b.*\bfrom|insert\s+into|update\b.*\bset|delete\s+from|where|(order|group)\s+by|(create|alter|drop|truncate)\s+(\w+\s+)?(table|index|view|type|schema|database))\b/is
const READ_BY_CODE = /^(RegExp|exec|execSync|execa|spawn|spawnSync|match|split|\$executeRawUnsafe|\$queryRawUnsafe)$/
const isText = (text) => WORDS.test(text) && !QUERY.test(text)

function isLog(node) {
  const call = ts.isAwaitExpression(node) ? node.expression : node
  if (!ts.isCallExpression(call)) return false
  const names = []
  let target = call.expression
  while (ts.isPropertyAccessExpression(target) || ts.isCallExpression(target)) {
    if (ts.isPropertyAccessExpression(target)) names.push(target.name.text)
    target = target.expression
  }
  if (ts.isIdentifier(target)) names.push(target.text)
  if (!names.some((name) => LOG.test(name))) return false
  return names.length === 1 || names.includes('console') || LEVEL.test(names[0])
}

function isReadByCode(node) {
  if (!ts.isCallExpression(node) && !ts.isNewExpression(node)) return false
  const target = node.expression
  const name = ts.isPropertyAccessExpression(target) ? target.name : target
  return ts.isIdentifier(name) && READ_BY_CODE.test(name.text)
}

function isLook(node) {
  if (!ts.isJsxAttribute(node)) return false
  const name = node.name.getText?.() ?? ''
  if (CLASSES.test(name)) return true
  const value = node.initializer && ts.isJsxExpression(node.initializer) ? node.initializer.expression : node.initializer
  return SHOWN.test(name) && (!value || ts.isStringLiteralLike(value))
}

function stripper(context) {
  const { factory } = context
  const visit = (node) => {
    if (ts.isImportDeclaration(node) && node.importClause) return undefined
    if (ts.isExportDeclaration(node) && node.moduleSpecifier) return undefined
    if (ts.isExpressionStatement(node) && isLog(node.expression)) return undefined
    if (isLook(node)) return undefined
    if (ts.isTaggedTemplateExpression(node) || isReadByCode(node)) return node
    if (ts.isJsxText(node)) return factory.createJsxText('')
    if (ts.isStringLiteral(node) && isText(node.text)) return factory.createStringLiteral('')
    if (ts.isNoSubstitutionTemplateLiteral(node) && isText(node.text)) return factory.createStringLiteral('')
    if (ts.isTemplateHead(node) && isText(node.text)) return factory.createTemplateHead('')
    if (ts.isTemplateMiddle(node) && isText(node.text)) return factory.createTemplateMiddle('')
    if (ts.isTemplateTail(node) && isText(node.text)) return factory.createTemplateTail('')
    return ts.visitEachChild(node, visit, context)
  }
  return (file) => ts.visitNode(file, visit)
}

function isDefinition(node) {
  if (ts.isVariableStatement(node)) {
    return node.declarationList.declarations.every((d) => d.initializer && (ts.isArrowFunction(d.initializer) || ts.isFunctionExpression(d.initializer)))
  }
  const named = ts.isFunctionDeclaration(node) || ts.isClassDeclaration(node)
  return ts.isEmptyStatement(node) || (named && !(ts.canHaveDecorators(node) && ts.getDecorators(node)?.length))
}

function compiled(name, source) {
  const out = ts.transpileModule(source, {
    fileName: name,
    reportDiagnostics: true,
    compilerOptions: {
      target: ts.ScriptTarget.ESNext,
      module: ts.ModuleKind.ESNext,
      jsx: ts.JsxEmit.Preserve,
      removeComments: true,
      allowJs: true,
    },
  })
  if (out.diagnostics.some((d) => d.category === ts.DiagnosticCategory.Error)) return { parses: false, print: '', defines: false }
  const file = ts.createSourceFile('out.jsx', out.outputText, ts.ScriptTarget.ESNext, true, ts.ScriptKind.JSX)
  const { transformed } = ts.transform(file, [stripper])
  return { parses: true, print: ts.createPrinter({ removeComments: true }).printFile(transformed[0]), defines: file.statements.every(isDefinition) }
}

function statementsOf(name, source) {
  const file = ts.createSourceFile(name, source, ts.ScriptTarget.ESNext, true)
  const lines = source.split('\n')
  const found = []
  const add = (node, kind) => {
    const a = file.getLineAndCharacterOfPosition(node.getStart(file))
    const b = file.getLineAndCharacterOfPosition(node.getEnd())
    const before = lines[a.line].slice(0, a.character).trim()
    const after = lines[b.line].slice(b.character).replace(/^\s*;?\s*(\/\/.*)?$/, '')
    if (!before && !after) found.push([a.line + 1, b.line + 1, kind])
  }
  const walk = (node) => {
    const alone = ts.isBlock(node.parent ?? file) || ts.isSourceFile(node.parent ?? file)
    if (alone && ts.isIfStatement(node) && !node.elseStatement) add(node, 'if')
    if (alone && ts.isExpressionStatement(node)) {
      const inner = ts.isAwaitExpression(node.expression) ? node.expression.expression : node.expression
      if (ts.isCallExpression(inner) && inner.expression.kind !== ts.SyntaxKind.SuperKeyword) add(node, 'call')
    }
    ts.forEachChild(node, walk)
  }
  ts.forEachChild(file, walk)
  return found
}

process.stdout.write(
  JSON.stringify(
    items.map(({ name, source, statements }) => ({
      ...compiled(name, source),
      statements: statements ? statementsOf(name, source) : [],
    })),
  ),
)
