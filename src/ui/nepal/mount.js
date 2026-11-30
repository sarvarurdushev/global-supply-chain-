/**
 * Where the Nepal case attaches to the running application.
 *
 * The investigation is a SECOND FULL-SCREEN INTERFACE over the same globe, not
 * another panel in the workspace dock. That is a deliberate call and it has a
 * reason: the workspace already owns the right-hand column, and the case panel
 * is also a right-hand column. Two of them side by side leaves the map a strip
 * in the middle, and the one thing this product cannot afford is a small map.
 * So while the case is open the workspace chrome steps aside (`body.ndi-open`,
 * handled in CSS) and steps back when it closes. Nothing is destroyed.
 *
 * IT IS LAZY. Opening the case is what constructs the experience, the loader
 * and the Cesium collections. A visitor who never opens Case 001 pays nothing
 * for it — no artefact fetches, no primitive collections, no listeners beyond
 * the single `hashchange` below.
 *
 * THE URL IS THE STATE. `#/case/npl-2015-eq/scene/…` opens the case at that
 * scene, and every later move writes itself back, so any view a person reaches
 * can be sent to somebody else. Removing the hash closes the case. The echo
 * guard matters: writing the hash fires `hashchange`, and without the guard the
 * case would re-apply its own deep link on every scene change and fight the
 * user for the camera.
 *
 * THE CASE IS THE FRONT DOOR. With `entry` set — which is how the application
 * mounts it — the case opens on load at `/`, with no hash and no click. Until
 * this was true the case was reachable only from a chip or a deep link, the
 * bare address showed the inherited workspace and its first-launch chooser,
 * and every browser check of the case had quietly started from the chip. The
 * inherited workspace is still in the build and still works; it is reached by
 * naming it, `#/workspace`, and by nothing else.
 */

import { h } from '../../workspace/components.js';
import { createNepalExperience } from './experience.js';
import { createNepalPresentation } from './present.js';
import { MODE } from '../../nepal/story/investigation.js';

export const CASE_HASH_PREFIX = '#/case/npl-2015-eq';

/** Does this address ask for the case? */
export function isCaseHash(hash) {
  return String(hash ?? '').startsWith(CASE_HASH_PREFIX);
}

/** The inherited workspace's one address. */
export const WORKSPACE_HASH = '#/workspace';

/** Does this address ask for the inherited workspace, by name? */
export function isWorkspaceHash(hash) {
  const value = String(hash ?? '');
  return (
    value === WORKSPACE_HASH ||
    value.startsWith(`${WORKSPACE_HASH}?`) ||
    value.startsWith(`${WORKSPACE_HASH}/`)
  );
}

export const ENTRY = Object.freeze({ CASE: 'case', WORKSPACE: 'workspace' });

/** Which interface a page load opens on. Everything but `#/workspace` is the case. */
export function resolveEntry(hash) {
  return isWorkspaceHash(hash) ? ENTRY.WORKSPACE : ENTRY.CASE;
}

/**
 * Decide the entry from the address the visitor arrived at, and clean that
 * address BEFORE the application reads it. Call once, before startup.
 *
 * The inherited shell writes its camera into the hash on every visit
 * (`#v=2&lat=…&layers=…`), so a tab restored from any earlier visit carries
 * one, and the shell treats it as an instruction: restore that camera over
 * Austin, restore those live layers. Left in place, a returning visitor would
 * get the old application's state under the case. On the case entry any hash
 * that is not the case's own is therefore dropped, with `replaceState` so no
 * history entry is made and no `hashchange` fires.
 */
export function claimEntryAddress({ win = globalThis.window } = {}) {
  const hash = win?.location?.hash ?? '';
  const entry = resolveEntry(hash);
  if (entry === ENTRY.CASE && hash && !isCaseHash(hash)) {
    const { pathname, search } = win.location;
    win.history?.replaceState?.(win.history.state, '', `${pathname}${search}`);
  }
  return entry;
}

/**
 * @param {object} input
 * @param {HTMLElement} [input.container] where the host element is appended
 * @param {() => object} [input.createLayers] built on first open; stubbed in tests
 * @param {typeof fetch} [input.fetchImpl]
 * @param {object} [input.win] window-like, for hash routing
 * @param {object} [input.doc] document-like, for the body class
 * @param {boolean} [input.entry] the case is the application's front door:
 *   it opens on load unless the address names the workspace
 */
export function createNepalCaseMount({
  entry = false,
  container = document.body,
  createLayers = null,
  /*
   * Builds the executive briefing over the experience (src/ui/nepal/briefing).
   * Injected, like the layers, because it needs the Cesium viewer; without it
   * the case falls back to the Stage 8 presentation runner.
   */
  createBriefing = null,
  /* Explore's map inspector (src/ui/nepal/briefing/inspector.js); injected for the same reason. */
  createInspector = null,
  createWorker = null,
  fetchImpl,
  win = globalThis.window,
  doc = globalThis.document,
} = {}) {
  const host = h('div', { class: 'ndi-host' });
  host.hidden = true;
  container.appendChild(host);

  /*
   * A chip, exactly like `.sc-launcher`. A product whose only entrance is a
   * URL somebody has to be told about does not have an entrance.
   */
  const launcher = h('button', {
    class: 'ndi-launcher',
    type: 'button',
    text: 'CASE 001 — NEPAL 2015',
    'aria-label': 'Open the Nepal 2015 earthquake case',
    onClick: () => {
      openCase();
    },
  });
  container.appendChild(launcher);

  let experience = null;
  let caseLayers = null;
  /*
   * The presentation is owned HERE and not by the experience, because it
   * drives the experience: `present.js` imports it, so the experience cannot
   * import back. The mount already watches every state change for the address
   * bar, so the mode switch is a line in the same place.
   */
  let presentation = null;
  let briefing = null;
  let inspector = null;
  /* The scene the inspector asked the briefing to open at, consumed on start. */
  let startScene = null;
  let started = null;
  let open = false;
  /* Set while this module is the one writing `location.hash`. */
  let writingHash = false;

  /**
   * The PRESENT button in the header is what starts the presentation.
   *
   * Leaving it is not a teardown: `escapeToExplore` already paused and handed
   * the camera over, so the runner is kept and P resumes from where the
   * presenter stopped. Destroying it on every mode flip would lose the place
   * in the script, which is the one thing a presenter cannot afford.
   */
  /** Which briefing run a header length names. */
  const runFor = (length) =>
    length === 'three' ? 'three' : length === 'full' ? 'full' : 'six';

  function syncPresentation(state, reason) {
    if (!open || reason !== 'mode') return;
    if (briefing) {
      if (state.mode === MODE.PRESENT) {
        const sceneId = startScene;
        startScene = null;
        const length = experience.presentLength;
        /* LAYERS opens the picker; PLAY ALL plays every layer; a scene from explore plays in its layer. */
        if (length === 'layers' && !sceneId) briefing.showLayers();
        else if (length === 'all' || length === 'layers')
          void briefing.startLayer('all', { sceneId });
        else void briefing.start(runFor(length), { sceneId });
      } else if (briefing.active) briefing.leave();
      return;
    }
    if (state.mode === MODE.PRESENT) {
      /*
       * The header chose a run. A runner for the other one is replaced, not
       * resumed: switching from the full run to the six-minute one mid-way
       * must start the six-minute argument from its first step.
       */
      /*
       * Without a briefing factory (a host with no globe, or a test) the
       * Stage 8 presentation still runs, and it has two lengths: the full
       * run, and the short one that stands in for three and six minutes.
       */
      const length =
        experience.presentLength === 'full' ||
        experience.presentLength === 'all'
          ? 'full'
          : 'short';
      if (presentation && presentation.script.length !== length) {
        presentation.destroy();
        presentation = null;
      }
      if (!presentation) {
        presentation = createNepalPresentation({
          experience,
          length,
          /*
           * The experience's own reserved zone. `.ndi__top` was the first
           * choice and it is cleared on every render, so the strip appeared
           * and vanished with the next state change.
           */
          mount: experience.presentSlot,
        });
      }
      presentation.start();
      return;
    }
    presentation?.playback.pause();
  }

  /*
   * `replace` is for the entry open. Pushing there would put the address the
   * visitor arrived at one Back press behind the case, and Back would step out
   * of the product into whatever that address was.
   */
  function syncHash(state, reason, { replace = false } = {}) {
    if (!open || reason === 'deeplink') return;
    const next = state?.deepLink;
    if (!next || !win?.location) return;
    if (win.location.hash === next) return;
    if (replace && typeof win.history?.replaceState === 'function') {
      win.history.replaceState(win.history.state, '', next);
      return;
    }
    writingHash = true;
    try {
      win.location.hash = next;
    } finally {
      writingHash = false;
    }
  }

  function build() {
    if (experience) return experience;
    caseLayers = createLayers ? createLayers() : null;
    experience = createNepalExperience({
      mount: host,
      caseLayers,
      createWorker,
      fetchImpl,
      onChange: (state, reason) => {
        syncHash(state, reason);
        syncPresentation(state, reason);
        inspector?.refresh();
      },
    });
    briefing = createBriefing
      ? createBriefing({
          host: experience.element,
          getIntelligence: async () => {
            await started;
            return experience.intelligence;
          },
          suspendMap: (on) => {
            experience.setMapSuspended(on);
            inspector?.refresh();
          },
          /* Leaving the briefing lands explore on the scene it was showing. */
          onExplore: (sceneIndex) => {
            if (Number.isInteger(sceneIndex))
              experience.investigation.goTo(sceneIndex);
            if (experience.investigation.state.mode !== MODE.EXPLORE) {
              experience.investigation.setMode(MODE.EXPLORE);
            }
          },
        })
      : null;
    inspector = createInspector
      ? createInspector({
          host: experience.element,
          fetchImpl,
          /* Nothing to inspect while the case is closed. */
          getContext: () => (open ? experience.inspectContext() : null),
          /* The full run holds every scene, so any card's scene can be played. */
          onPlayScene: briefing
            ? (sceneId) => {
                startScene = sceneId;
                experience.requestMode(MODE.PRESENT, { length: 'full' });
              }
            : null,
        })
      : null;
    return experience;
  }

  async function openCase({ hash, replace = false } = {}) {
    const first = !experience;
    build();
    open = true;
    host.hidden = false;
    launcher.hidden = true;
    doc?.body?.classList?.add('ndi-open');
    const target = hash ?? win?.location?.hash ?? '';
    /*
     * Apply the address BEFORE starting, so the opening fetch is the scene the
     * link asked for rather than scene 00 followed immediately by a second
     * scene's worth of geometry.
     */
    if (isCaseHash(target)) experience.investigation.applyDeepLink(target);
    /*
     * Claim the address on open. Without this the case runs under whatever
     * hash the host application last wrote, and it only becomes shareable
     * once you happen to change scene — so the opening view, the one most
     * likely to be sent to somebody, was the one view with no link.
     */
    syncHash(experience.investigation.state, 'open', { replace });
    /*
     * The front door opens on the briefing's BEGIN screen. A deep link to a
     * scene opens that scene in explore instead: somebody sent a view, not a
     * briefing.
     */
    if (first && briefing && entry && !isCaseHash(target)) briefing.showBegin();
    if (first) {
      started = experience.start();
      await started;
    } else experience.render();
    return experience;
  }

  function closeCase() {
    if (!open) return;
    open = false;
    host.hidden = true;
    launcher.hidden = false;
    doc?.body?.classList?.remove('ndi-open');
    /* The inspector's hospitals and ring are on the globe, not in the host. */
    inspector?.refresh();
    if (win?.location && isCaseHash(win.location.hash)) {
      writingHash = true;
      try {
        /* As the front door, an empty address would reopen the case on reload. */
        win.location.hash = entry ? WORKSPACE_HASH : '';
      } finally {
        writingHash = false;
      }
    }
  }

  function onHashChange() {
    if (writingHash) return;
    const hash = win?.location?.hash ?? '';
    if (isCaseHash(hash)) {
      if (open) experience?.investigation.applyDeepLink(hash);
      else openCase({ hash });
      return;
    }
    /* As the front door, only the workspace's own address closes the case. */
    if (entry && !isWorkspaceHash(hash)) {
      if (!open) openCase({ replace: true });
      else syncHash(experience.investigation.state, 'open', { replace: true });
      return;
    }
    closeCase();
  }

  win?.addEventListener?.('hashchange', onHashChange);

  /*
   * An address that already names the case opens it on load; as the front
   * door, so does every address that does not name the workspace.
   */
  const initialHash = win?.location?.hash ?? '';
  if (isCaseHash(initialHash)) openCase({ replace: entry });
  else if (entry && !isWorkspaceHash(initialHash)) openCase({ replace: true });

  return Object.freeze({
    get element() {
      return host;
    },
    get launcher() {
      return launcher;
    },
    get isOpen() {
      return open;
    },
    get experience() {
      return experience;
    },
    get presentation() {
      return presentation;
    },
    get briefing() {
      return briefing;
    },
    get inspector() {
      return inspector;
    },
    get caseLayers() {
      return caseLayers;
    },
    open: openCase,
    close: closeCase,

    destroy() {
      win?.removeEventListener?.('hashchange', onHashChange);
      doc?.body?.classList?.remove('ndi-open');
      presentation?.destroy();
      presentation = null;
      inspector?.destroy();
      inspector = null;
      briefing?.destroy();
      briefing = null;
      experience?.destroy();
      experience = null;
      caseLayers = null;
      launcher.remove();
      host.remove();
    },
  });
}
