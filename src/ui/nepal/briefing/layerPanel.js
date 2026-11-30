/**
 * The LAYER screens of the briefing: the picker that replaces the 3 / 6 /
 * FULL choice, the card a layer opens with, and the card it ends on.
 *
 *   picker      ten layers, each a card (number, name, question, team,
 *               scenes and length); PLAY ALL LAYERS; EXPLORE.
 *   layer card  WHAT IT MEANS · HOW IT WORKS (with the figures the layer's
 *               Python draws) · THE CODE — then ▶ PLAY or ⟨/⟩ CODE.
 *   end card    after a layer plays: SHOW THE CODE · NEXT LAYER · ALL LAYERS.
 *
 * Presentation only: every number on these cards is a count of scenes or a
 * length the timeline estimates, or text the Python wrote (the verification
 * line), filled in by the caller.
 */

function el(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined && text !== null) node.textContent = text;
  return node;
}

function button(label, title, onClick, className = 'brf-layers__button') {
  const node = el('button', className, label);
  node.type = 'button';
  node.title = title;
  node.addEventListener('click', onClick);
  return node;
}

const minutes = (ms) => `${Math.max(1, Math.round(ms / 60000))} MIN`;

export function createLayerPanel({
  layers,
  stats,
  figureUrl = () => null,
  filesOf,
  onPlay,
  onCode,
  onExplore,
}) {
  const root = el('div', 'brf-layers');

  /* ------------------------------------------------------------ picker */
  const picker = el('div', 'brf-layers__picker');
  const grid = el('div', 'brf-layers__grid');
  for (const layer of layers) {
    const s = stats(layer.id);
    const tile = el('button', 'brf-layers__tile');
    tile.type = 'button';
    tile.dataset.layer = layer.id;
    tile.title = `Layer ${layer.number}: ${layer.name}. ${layer.question}`;
    tile.append(
      el('span', 'brf-layers__number', String(layer.number)),
      el('span', 'brf-layers__name', layer.name.toUpperCase()),
      el('span', 'brf-layers__question', layer.question),
      el(
        'span',
        'brf-layers__meta',
        `${s.scenes} SCENES · ${minutes(s.totalMs)}${layer.team.length ? ` · ${layer.team.join(', ').toUpperCase()}` : ''}`,
      ),
    );
    tile.addEventListener('click', () => showCard(layer.id));
    grid.append(tile);
  }
  const all = stats(null);
  const verification = el('div', 'brf-layers__verify', '');
  const pickerActions = el('div', 'brf-layers__actions');
  pickerActions.append(
    button(
      `▶ PLAY ALL LAYERS · ${minutes(all.totalMs)}`,
      'Play every layer in order',
      () => onPlay(null),
      'brf-layers__button brf-layers__button--go',
    ),
    button('EXPLORE', 'Explore the case yourself', () => onExplore()),
  );
  picker.append(
    el('div', 'brf-layers__heading', 'CHOOSE A LAYER OF THE ANALYSIS'),
    grid,
    pickerActions,
    verification,
  );

  /* ------------------------------------------------------------ layer card */
  const card = el('div', 'brf-layers__card');
  card.hidden = true;

  function section(label, children) {
    const node = el('div', 'brf-layers__section');
    node.append(el('div', 'brf-layers__label', label), ...children);
    return node;
  }

  function showCard(layerId) {
    const layer = layers.find((item) => item.id === layerId);
    const s = stats(layer.id);
    const figures = layer.figures
      .map((path) => ({ path, url: figureUrl(path) }))
      .filter((figure) => figure.url);
    const steps = el('ol', 'brf-layers__steps');
    for (const step of layer.how) steps.append(el('li', null, step));
    const strip = el('div', 'brf-layers__figures');
    for (const figure of figures) {
      const img = el('img', 'brf-layers__figure');
      img.src = figure.url;
      img.alt = `Figure drawn by the layer's Python: ${figure.path}`;
      img.loading = 'lazy';
      img.title = `professor_code/figures/${figure.path} — click to enlarge`;
      img.addEventListener('click', () => img.classList.toggle('is-large'));
      strip.append(img);
    }
    const code = el('ul', 'brf-layers__files');
    for (const entry of filesOf(layer)) {
      const item = el('li');
      const link = button(
        entry.file.replace(/^professor_code\//, ''),
        `Open ${entry.file}`,
        () => onCode(layer.id, entry.file),
        'brf-layers__file',
      );
      item.append(link, el('span', 'brf-layers__about', entry.about));
      code.append(item);
    }
    card.replaceChildren(
      el(
        'div',
        'brf-layers__kicker',
        `LAYER ${layer.number} · ${s.scenes} SCENES · ${minutes(s.totalMs)}`,
      ),
      el('div', 'brf-layers__title', layer.name.toUpperCase()),
      el('div', 'brf-layers__ask', layer.question),
      ...(layer.team.length
        ? [
            el(
              'div',
              'brf-layers__team',
              `TEAM WORK · ${layer.team.join(' · ').toUpperCase()}`,
            ),
          ]
        : []),
      el('div', 'brf-layers__columns'),
    );
    const columns = card.lastChild;
    columns.append(
      section(
        '1 · WHAT IT MEANS',
        layer.meaning.map((text) => el('p', null, text)),
      ),
      section('2 · HOW IT WORKS', [steps, ...(figures.length ? [strip] : [])]),
      section('3 · THE CODE', [code]),
    );
    const actions = el('div', 'brf-layers__actions');
    actions.append(
      button(
        '▶ PLAY THIS LAYER',
        `Play layer ${layer.number}`,
        () => onPlay(layer.id),
        'brf-layers__button brf-layers__button--go',
      ),
      button('⟨/⟩ OPEN THE CODE', 'Open the Python for this layer', () =>
        onCode(layer.id, null),
      ),
      button('← ALL LAYERS', 'Back to the layer list', () => showPicker()),
    );
    card.append(actions);
    picker.hidden = true;
    endCard.hidden = true;
    card.hidden = false;
    root.dataset.view = `card:${layer.id}`;
  }

  /* ------------------------------------------------------------ end card */
  const endCard = el('div', 'brf-layers__card brf-layers__card--end');
  endCard.hidden = true;

  function showEnd(layerId) {
    const index = layers.findIndex((item) => item.id === layerId);
    const layer = layers[index];
    const next = layerId ? layers[index + 1] : null;
    const actions = el('div', 'brf-layers__actions');
    if (layer)
      actions.append(
        button(
          '⟨/⟩ SHOW THE CODE',
          'Open the Python behind this layer',
          () => onCode(layer.id, null),
          'brf-layers__button brf-layers__button--go',
        ),
      );
    if (next)
      actions.append(
        button(
          `NEXT · LAYER ${next.number} ${next.name.toUpperCase()} →`,
          'Open the next layer',
          () => showCard(next.id),
        ),
      );
    actions.append(
      button('← ALL LAYERS', 'Back to the layer list', () => showPicker()),
    );
    endCard.replaceChildren(
      el(
        'div',
        'brf-layers__kicker',
        layer ? `END OF LAYER ${layer.number}` : 'END OF THE ANALYSIS',
      ),
      el(
        'div',
        'brf-layers__title',
        layer ? layer.name.toUpperCase() : 'ALL TEN LAYERS',
      ),
      el(
        'div',
        'brf-layers__ask',
        layer ? layer.question : 'Every layer, from the data to the synthesis.',
      ),
      actions,
    );
    picker.hidden = true;
    card.hidden = true;
    endCard.hidden = false;
    root.dataset.view = `end:${layerId ?? 'all'}`;
  }

  function showPicker() {
    picker.hidden = false;
    card.hidden = true;
    endCard.hidden = true;
    root.dataset.view = 'picker';
  }

  root.append(picker, card, endCard);
  showPicker();

  return Object.freeze({
    element: root,
    showPicker,
    showCard,
    showEnd,
    /** The verification line under the picker: text the Python wrote, filled by the caller. */
    setVerification: (text) => {
      verification.textContent = text ?? '';
    },
    get view() {
      return root.dataset.view;
    },
  });
}
