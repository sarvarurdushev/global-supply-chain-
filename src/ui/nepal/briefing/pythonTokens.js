/**
 * A small Python tokeniser for the code viewer's colouring: comments,
 * strings (including triple-quoted docstrings across lines), keywords,
 * builtins, numbers, decorators and the names a `def`/`class` introduces.
 * Display only — it never needs to be a full parser.
 */

const KEYWORDS = new Set(
  'and as assert async await break class continue def del elif else except False finally for from global if import in is lambda None nonlocal not or pass raise return True try while with yield'.split(
    ' ',
  ),
);
const BUILTINS = new Set(
  'abs all any bool dict enumerate float int isinstance len list map max min next open print range reversed round set sorted str sum tuple zip'.split(
    ' ',
  ),
);

/**
 * @param {string[]} lines
 * @returns {{text:string, kind:string|null}[][]} one list of parts per line
 */
export function tokenisePython(lines) {
  let open = null; // the delimiter of a triple-quoted string still open from an earlier line
  return lines.map((line) => {
    const parts = [];
    const push = (text, kind = null) => {
      if (!text) return;
      const last = parts[parts.length - 1];
      if (last && last.kind === kind) last.text += text;
      else parts.push({ text, kind });
    };
    let i = 0;
    if (open) {
      const end = line.indexOf(open);
      if (end < 0) {
        push(line, 'string');
        return parts;
      }
      push(line.slice(0, end + 3), 'string');
      i = end + 3;
      open = null;
    }
    let expectName = false;
    while (i < line.length) {
      const rest = line.slice(i);
      const ch = line[i];
      if (ch === '#') {
        push(rest, 'comment');
        break;
      }
      const triple = rest.match(/^[rRbBfFuU]{0,2}("""|''')/);
      if (triple) {
        const quote = triple[1];
        const from = triple[0].length;
        const end = rest.indexOf(quote, from);
        if (end < 0) {
          push(rest, 'string');
          open = quote;
          break;
        }
        push(rest.slice(0, end + 3), 'string');
        i += end + 3;
        continue;
      }
      const single = rest.match(/^[rRbBfFuU]{0,2}("|')/);
      if (single) {
        const quote = single[1];
        let j = single[0].length;
        while (j < rest.length && rest[j] !== quote)
          j += rest[j] === '\\' ? 2 : 1;
        push(rest.slice(0, j + 1), 'string');
        i += j + 1;
        continue;
      }
      const word = rest.match(/^[A-Za-z_][A-Za-z0-9_]*/);
      if (word) {
        const w = word[0];
        if (expectName) {
          push(w, 'name');
          expectName = false;
        } else if (KEYWORDS.has(w)) {
          push(w, 'keyword');
          expectName = w === 'def' || w === 'class';
        } else if (BUILTINS.has(w)) push(w, 'builtin');
        else push(w);
        i += w.length;
        continue;
      }
      const number = rest.match(/^\d[\d_]*(\.\d+)?([eE][-+]?\d+)?/);
      if (number) {
        push(number[0], 'number');
        i += number[0].length;
        continue;
      }
      if (ch === '@' && !line.slice(0, i).trim()) {
        const deco = rest.match(/^@[\w.]+/)?.[0] ?? '@';
        push(deco, 'decorator');
        i += deco.length;
        continue;
      }
      push(ch);
      i += 1;
    }
    return parts;
  });
}
