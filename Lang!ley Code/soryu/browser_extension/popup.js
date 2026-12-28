const el = document.getElementById("status");
try {
  const ws = new WebSocket("ws://127.0.0.1:8765");
  ws.onopen = () => {
    el.textContent = "● Connected to Sor!yu";
    el.className = "pill ok";
    ws.close();
  };
  ws.onerror = () => {
    el.textContent = "● Sor!yu desktop app not running";
    el.className = "pill err";
  };
} catch (e) {
  el.textContent = "● Unable to reach Sor!yu";
  el.className = "pill err";
}
