(() => {
  if (location.pathname !== "/e84397db-53dc-4636-8b6d-2806358dba72") return;
  const localOrigins = new Set(["http://localhost:8766", "http://127.0.0.1:8766"]);
  const parentOrigin = location.ancestorOrigins?.[0] || (document.referrer ? new URL(document.referrer).origin : "");
  if (window.parent === window || !localOrigins.has(parentOrigin)) return;

  let lastScene;
  function reportScene() {
    const active = document.querySelector("button.panoramas-list-a--active:disabled .panoramas-list-text");
    const scene = active?.textContent.trim();
    if (!scene || !/^1F-(?:[1-9]|1[0-4])$/.test(scene) || scene === lastScene) return;
    lastScene = scene;
    window.parent.postMessage({type: "qu:current-view", scene}, parentOrigin);
  }

  new MutationObserver(reportScene).observe(document.body, {
    subtree: true,
    childList: true,
    attributes: true,
    attributeFilter: ["class", "disabled"]
  });
  reportScene();
})();
