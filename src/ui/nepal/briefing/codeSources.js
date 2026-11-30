/**
 * The Python code and its figures, bundled into the app by Vite.
 *
 * `import.meta.glob` is resolved at build time: each Python file becomes a
 * lazily loaded text chunk, each figure a static asset URL. Outside Vite (the
 * Node unit tests) the call does not exist, so both maps are empty and the
 * code viewer says the source is not bundled rather than failing.
 */

let sources = {};
let figures = {};
try {
  sources = import.meta.glob(
    [
      '/professor_code/*.py',
      '/professor_code/common/*.py',
      '/professor_code/layer*/*.py',
    ],
    { query: '?raw', import: 'default' },
  );
} catch {
  sources = {};
}
try {
  figures = import.meta.glob('/professor_code/figures/**/*.png', {
    query: '?url',
    import: 'default',
    eager: true,
  });
} catch {
  figures = {};
}

/** The text of `professor_code/...py`, or null when it is not bundled. */
export async function loadSource(file) {
  const loader = sources[`/${file}`];
  return loader ? loader() : null;
}

/** The URL of a figure under professor_code/figures/, or null. */
export function figureUrl(path) {
  return figures[`/professor_code/figures/${path}`] ?? null;
}
