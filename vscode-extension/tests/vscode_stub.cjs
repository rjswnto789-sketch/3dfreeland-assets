'use strict';
/* Minimal fake `vscode` module used by tests/test_extension.mjs (no VS Code needed). */
const path = require('path');

class FakeUri {
  constructor(fsPath) { this.fsPath = fsPath; this.scheme = 'file'; }
  toString() { return 'file://' + String(this.fsPath).replace(/\\/g, '/'); }
  static file(p) { return new FakeUri(p); }
  static parse(s) { return new FakeUri(String(s)); }
  static joinPath(base, ...parts) { return new FakeUri(path.join(base.fsPath, ...parts)); }
}

class FakeWebview {
  constructor(extensionRoot) {
    this.extensionRoot = extensionRoot;
    this.messages = [];
    this.html = '';
    this.options = {};
    this.cspSource = 'https://webview.test';
    this._listeners = [];
    this._disposeCb = null;
    this.posted = [];
  }
  postMessage(m) { this.messages.push(m); return Promise.resolve(true); }
  onDidReceiveMessage(cb) { this._listeners.push(cb); return { dispose() {} }; }
  onDidDispose(cb) { this._disposeCb = cb; return { dispose() {} }; }
  dispose() { if (this._disposeCb) this._disposeCb(); }
  asWebviewUri(uri) {
    const rel = path.relative(this.extensionRoot, uri.fsPath).split(path.sep).join('/');
    return { toString: () => 'https://webview.test/' + encodeURI(rel), fsPath: uri.fsPath };
  }
}

const state = {
  extensionRoot: '',
  commands: {},
  viewProviders: {},
  panels: [],
  messages: { info: [], error: [] },
  opened: [],
  executedCommands: [],
  config: {},
  inputBoxResult: undefined,
  quickPickResult: undefined,
  lastQuickPickItems: null,
  activeTextEditor: undefined,
  workspaceFolders: [],
  openedDocs: [],
  shownDocs: []
};

function reset(extensionRoot) {
  state.extensionRoot = extensionRoot || '';
  state.commands = {};
  state.viewProviders = {};
  state.panels = [];
  state.messages = { info: [], error: [] };
  state.opened = [];
  state.executedCommands = [];
  state.config = {};
  state.inputBoxResult = undefined;
  state.quickPickResult = undefined;
  state.lastQuickPickItems = null;
  state.activeTextEditor = undefined;
  state.workspaceFolders = [];
  state.openedDocs = [];
  state.shownDocs = [];
}

const vscode = {
  Uri: FakeUri,
  ViewColumn: { Beside: 2 },
  env: {
    openExternal: async (uri) => { state.opened.push(uri.toString()); return true; }
  },
  window: {
    get activeTextEditor() { return state.activeTextEditor; },
    registerWebviewViewProvider(id, provider) { state.viewProviders[id] = provider; return { dispose() {} }; },
    createWebviewPanel(type, title, column, options) {
      const webview = new FakeWebview(state.extensionRoot);
      webview.options = options;
      const panel = {
        type, title, webview, revealed: 0, disposed: false,
        reveal() { this.revealed += 1; },
        onDidDispose(cb) { this._disposeCb = cb; return { dispose() {} }; },
        dispose() { this.disposed = true; if (this._disposeCb) this._disposeCb(); }
      };
      state.panels.push(panel);
      return panel;
    },
    async showInputBox(opts) { state.lastInputBox = opts; return state.inputBoxResult; },
    async showQuickPick(items, opts) { state.lastQuickPickItems = items; state.lastQuickPickOpts = opts; return state.quickPickResult; },
    showInformationMessage(msg) { state.messages.info.push(msg); return Promise.resolve(undefined); },
    showErrorMessage(msg) { state.messages.error.push(msg); return Promise.resolve(undefined); },
    setStatusBarMessage(msg) { state.lastStatusBar = msg; return { dispose() {} }; },
    async showTextDocument(doc) { state.shownDocs.push(doc); return { document: doc }; }
  },
  workspace: {
    get workspaceFolders() { return state.workspaceFolders; },
    getConfiguration(section) {
      return { get(key) { return state.config[section + '.' + key]; } };
    },
    async openTextDocument(opts) { state.openedDocs.push(opts); return { uri: { fsPath: 'untitled:Untitled-1' }, content: opts.content, languageId: opts.language }; }
  },
  commands: {
    registerCommand(id, cb) { state.commands[id] = cb; return { dispose() {} }; },
    async executeCommand(cmd, ...args) { state.executedCommands.push([cmd, ...args]); return undefined; }
  }
};

module.exports = { vscode, state, FakeUri, FakeWebview, reset };
