(function () {
  const pending = [];

  function ready() {
    return window.pywebview && window.pywebview.api;
  }

  async function call(method, payload) {
    if (ready()) {
      const api = window.pywebview.api;
      if (method === "get_status" || method === "get_settings" || method === "list_log_filters") {
        return api[method]();
      }
      if (["get_item", "get_skill", "get_craft", "get_pokemon", "get_move", "get_ability", "get_shunt"].includes(method)) {
        return api[method](payload && payload.name ? payload.name : "");
      }
      if (method === "search_all") {
        return api.search_all(payload && payload.query ? payload.query : "");
      }
      return api[method](payload || {});
    }
    const response = await fetch("/api/" + method, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload || {}),
    });
    const data = await response.json();
    if (!response.ok) {
      throw new Error(data.error || "Request failed");
    }
    return data;
  }

  window.GrabberApi = {
    call,
    onReady(callback) {
      if (ready() || location.protocol.startsWith("http")) {
        callback();
        return;
      }
      window.addEventListener("pywebviewready", callback, { once: true });
    },
  };
})();
