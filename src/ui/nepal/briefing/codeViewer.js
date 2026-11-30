/**
 * THE CODE — the Python behind a layer, opened at the function that computed
 * what is on screen.
 *
 * Left: the layer's files and, for the open file, an outline of its
 * functions. Right: the source with line numbers and syntax colouring; the
 * function in focus is marked and scrolled into view. Built from DOM nodes
 * (never innerHTML), so source text is always shown as text.
 */

import { tokenisePython } from './pythonTokens.js';

function el(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined && text !== null) node.textContent = text;
  return node;
}

/** The lines a `def`/`class` spans: from its line to the last line indented under it. */
export function functionRange(lines, name) {
  const pattern = new RegExp(`^(\\s*)(def|class) ${name}\\b`);
  const start = lines.findIndex((line) => pattern.test(line));
  if (start < 0) return null;
  const indent = lines[start].match(pattern)[1].length;
  let end = start;
  for (let i = start + 1; i < lines.length; i += 1) {
    const line = lines[i];
    if (!line.trim()) continue;
    const lead = line.length - line.trimStart().length;
    if (lead <= indent) break;
    end = i;
  }
  return { start, end };
}

/** Every top-level and nested `def`/`class` in a file, for the outline. */
export function outlineOf(lines) {
  const out = [];
  lines.forEach((line, i) => {
    const match = line.match(/^(\s*)(def|class)\s+([A-Za-z_][A-Za-z0-9_]*)/);
    if (match)
      out.push({
        name: match[3],
        kind: match[2],
        line: i,
        depth: match[1].length / 4,
      });
  });
  return out;
}

export function createCodeViewer({
  container,
  loadSource,
  onClose = () => {},
}) {
  const root = el('div', 'brf-code');
  root.hidden = true;
  root.setAttribute('role', 'dialog');
  root.setAttribute('aria-label', 'The Python code');
  const head = el('div', 'brf-code__head');
  const title = el('div', 'brf-code__title', 'THE CODE');
  const sub = el('div', 'brf-code__sub', '');
  const close = el('button', 'brf-code__close', '✕ CLOSE');
  close.type = 'button';
  close.title = 'Close the code (Esc or C)';
  close.addEventListener('click', () => hide());
  head.append(title, sub, close);
  const body = el('div', 'brf-code__body');
  const side = el('div', 'brf-code__side');
  const fileList = el('div', 'brf-code__files');
  const outline = el('div', 'brf-code__outline');
  side.append(
    el('div', 'brf-code__label', 'FILES'),
    fileList,
    el('div', 'brf-code__label', 'FUNCTIONS'),
    outline,
  );
  const pane = el('div', 'brf-code__pane');
  const path = el('div', 'brf-code__path', '');
  const pre = el('pre', 'brf-code__source');
  pane.append(path, pre);
  body.append(side, pane);
  root.append(head, body);
  container.append(root);

  let files = [];
  let token = 0;

  async function show(file, fn = null) {
    const mine = ++token;
    for (const button of fileList.children)
      button.classList.toggle('is-active', button.dataset.file === file);
    path.textContent = file;
    pre.replaceChildren(el('span', 'brf-code__loading', 'Loading…'));
    outline.replaceChildren();
    const text = await loadSource(file);
    if (mine !== token) return;
    if (text === null || text === undefined) {
      pre.replaceChildren(
        el(
          'span',
          'brf-code__loading',
          `This build does not bundle ${file}. It is in the repository at that path.`,
        ),
      );
      return;
    }
    const lines = text.replace(/\r\n/g, '\n').split('\n');
    const range = fn ? functionRange(lines, fn) : null;
    const tokens = tokenisePython(lines);
    const rows = lines.map((line, i) => {
      const row = el('span', 'brf-code__line');
      if (range && i >= range.start && i <= range.end)
        row.classList.add('is-focus');
      row.append(el('span', 'brf-code__no', String(i + 1)));
      const code = el('span', 'brf-code__text');
      for (const part of tokens[i])
        code.append(
          part.kind
            ? el('span', `py-${part.kind}`, part.text)
            : document.createTextNode(part.text),
        );
      row.append(code, document.createTextNode('\n'));
      return row;
    });
    pre.replaceChildren(...rows);
    for (const item of outlineOf(lines)) {
      const entry = el(
        'button',
        'brf-code__fn',
        `${item.kind === 'class' ? 'class ' : ''}${item.name}`,
      );
      entry.type = 'button';
      entry.style.paddingLeft = `${8 + item.depth * 12}px`;
      if (item.name === fn) entry.classList.add('is-active');
      entry.addEventListener('click', () => show(file, item.name));
      outline.append(entry);
    }
    const target = range ? rows[range.start] : rows[0];
    target?.scrollIntoView?.({ block: range ? 'start' : 'nearest' });
  }

  function open({ heading, files: list, file = null, fn = null }) {
    files = list;
    title.textContent = heading ?? 'THE CODE';
    sub.textContent = fn ? `opened at ${fn}()` : 'professor_code/';
    fileList.replaceChildren(
      ...files.map((entry) => {
        const button = el('button', 'brf-code__file');
        button.type = 'button';
        button.dataset.file = entry.file;
        button.append(
          el('span', 'brf-code__file-name', entry.file.split('/').slice(-1)[0]),
          el(
            'span',
            'brf-code__file-about',
            entry.about || entry.file.split('/').slice(-2, -1)[0],
          ),
        );
        button.addEventListener('click', () => {
          sub.textContent = 'professor_code/';
          void show(entry.file, null);
        });
        return button;
      }),
    );
    root.hidden = false;
    void show(file ?? files[0]?.file, fn);
  }

  function hide() {
    if (root.hidden) return;
    root.hidden = true;
    onClose();
  }

  return Object.freeze({
    element: root,
    open,
    close: hide,
    get isOpen() {
      return !root.hidden;
    },
    destroy: () => root.remove(),
  });
}
