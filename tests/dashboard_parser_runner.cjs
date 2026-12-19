/* Execute arch_ops_dashboard_v0.3.html's real loadJsonPayload()/renderQA()
 * inside a minimal fake DOM and report what the dashboard shows.
 * Usage: node dashboard_parser_runner.cjs <dashboard.html> <payload.json>
 */
const fs = require('fs');
const vm = require('vm');

const htmlPath = process.argv[2];
const payloadPath = process.argv[3];
if (!htmlPath || !payloadPath) {
  console.error('usage: node dashboard_parser_runner.cjs <dashboard.html> <payload.json>');
  process.exit(2);
}

const source = fs.readFileSync(htmlPath, 'utf8');

function extractFunction(text, name) {
  const signature = 'function ' + name + '(';
  const start = text.indexOf(signature);
  if (start < 0) throw new Error('function not found: ' + name);
  const brace = text.indexOf('{', start);
  let depth = 0;
  let quote = null;
  let escaped = false;
  for (let i = brace; i < text.length; i += 1) {
    const ch = text[i];
    if (quote) {
      if (escaped) { escaped = false; continue; }
      if (ch === '\\') { escaped = true; continue; }
      if (ch === quote) quote = null;
      continue;
    }
    if (ch === '"' || ch === "'" || ch === '`') { quote = ch; continue; }
    if (ch === '{') depth += 1;
    if (ch === '}') {
      depth -= 1;
      if (depth === 0) return text.slice(start, i + 1);
    }
  }
  throw new Error('unterminated function: ' + name);
}

class FakeElement {
  constructor() {
    this.textContent = '';
    this.innerHTML = '';
    this.className = '';
    this.classList = { add() {}, remove() {} };
  }
}

const elements = {};
const toasts = [];
const document = {
  getElementById(id) {
    if (!elements[id]) elements[id] = new FakeElement();
    return elements[id];
  },
};
const sandbox = {
  document,
  console,
  showToast(message) { toasts.push(String(message)); },
  activeIssues: [],
  activeBundleName: '',
  currentScenario: 'clean',
  currentSeverity: 'ALL',
};
vm.createContext(sandbox);
vm.runInContext(extractFunction(source, 'loadJsonPayload'), sandbox);
vm.runInContext(extractFunction(source, 'renderQA'), sandbox);

const payload = JSON.parse(fs.readFileSync(payloadPath, 'utf8'));
sandbox.loadJsonPayload(payload, 'payload.json');
sandbox.renderQA();

const issueFields = sandbox.activeIssues.map((issue) => ({
  severity: issue.severity,
  category: issue.category,
  code: issue.code,
  target: issue.target,
  message: issue.message,
}));
const errCnt = issueFields.filter((issue) => issue.severity === 'ERROR').length;
const warnCnt = issueFields.filter((issue) => issue.severity === 'WARNING').length;
const output = {
  kpiBench: elements['kpi-bench'] ? elements['kpi-bench'].textContent : null,
  sourceLabel: elements['loaded-source-label'] ? elements['loaded-source-label'].textContent : null,
  badge: elements['qa-status-badge'] ? elements['qa-status-badge'].textContent : null,
  resultsHtml: elements['qa-results-container'] ? elements['qa-results-container'].innerHTML : null,
  toasts,
  activeBundleName: sandbox.activeBundleName,
  currentScenario: sandbox.currentScenario,
  issues: issueFields,
  errorCount: errCnt,
  warningCount: warnCnt,
};
process.stdout.write(JSON.stringify(output, null, 2));
