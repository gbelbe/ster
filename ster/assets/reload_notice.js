// The notice every ster web page shows when ster reloaded the ontology after another program changed a file.
// ster's own edits send the same "updated" event with no file names: they show nothing, the person made them.
(function () {
  'use strict';
  const cfg = globalThis.__STER_RELOAD__ || {};
  // A page inside another (the agent chat embeds map, graph and timeline) leaves the notice to the page around it:
  // every page that listens holds one connection, and a browser gives a server only a few.
  if (!cfg.token || !globalThis.EventSource || globalThis.self !== globalThis.top) return;

  function remove() {
    document.getElementById('ster-reload-notice')?.remove();
  }

  function button(label, onclick) {
    const b = document.createElement('button');
    b.type = 'button';
    b.textContent = label;
    b.style.cssText = 'margin-left:10px;padding:2px 8px;border-radius:5px;border:1px solid #9ca3af;background:transparent;color:inherit;font:inherit;cursor:pointer';
    b.addEventListener('click', onclick);
    return b;
  }

  function show(files) {
    remove();
    const box = document.createElement('div');
    box.id = 'ster-reload-notice';
    box.setAttribute('role', 'status');
    box.style.cssText = 'position:fixed;right:16px;bottom:16px;z-index:2147483000;max-width:380px;padding:10px 14px;border-radius:8px;background:#1f2937;color:#fff;font:13px/1.4 system-ui,sans-serif;box-shadow:0 4px 16px rgba(0,0,0,.3)';
    const text = document.createElement('span');
    const what = 'Ontology reloaded: ' + files.join(', ') + ' changed.';
    text.textContent = what + (cfg.live ? ' This view is up to date.' : ' This view still shows the old data.');
    box.appendChild(text);
    if (!cfg.live) box.appendChild(button('Reload view', function () { globalThis.location.reload(); }));
    box.appendChild(button('Close', remove));
    document.body.appendChild(box);
    if (cfg.live) setTimeout(remove, 8000);
  }

  function parse(text) {
    try {
      return JSON.parse(text);
    } catch (error) {
      console.debug('ster: an event that is not JSON was ignored', error);
      return null;
    }
  }

  const source = new EventSource('/api/events?token=' + encodeURIComponent(cfg.token));
  source.onmessage = function (event) {
    const data = parse(event.data);
    if (data?.type === 'updated' && data.changed?.length) show(data.changed);
  };
})();
