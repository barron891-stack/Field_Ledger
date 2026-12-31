(function () {
  const KEY = "pfmap-state-v1";

  function empty() {
    return { training: {}, map: { time: "", level: "99", layers: null } };
  }

  function load() {
    try {
      const saved = JSON.parse(localStorage.getItem(KEY) || "null");
      if (!saved || typeof saved !== "object") return empty();
      return {
        training: saved.training && typeof saved.training === "object" ? saved.training : {},
        map: saved.map && typeof saved.map === "object" ? saved.map : empty().map,
      };
    } catch (err) {
      return empty();
    }
  }

  function save(state) {
    localStorage.setItem(KEY, JSON.stringify(state));
  }

  function exportState() {
    const blob = new Blob([JSON.stringify(load(), null, 2)], { type: "application/json" });
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = "pfmap-state.json";
    link.click();
    URL.revokeObjectURL(url);
  }

  function importState(file) {
    return file.text().then((text) => {
      const parsed = JSON.parse(text);
      if (!parsed || typeof parsed !== "object") throw new Error("That file is not a PF Map save.");
      save({
        training: parsed.training && typeof parsed.training === "object" ? parsed.training : {},
        map: parsed.map && typeof parsed.map === "object" ? parsed.map : empty().map,
      });
    });
  }

  window.PfmapState = { load, save, exportState, importState };
})();
