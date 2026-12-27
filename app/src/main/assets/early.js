// Runs in <head>, before anything is painted. What cannot be read here is left to the rest of the app.
(() => {
  const root = document.documentElement;
  try {
    // the phone's text size for English, within what the screens are tested at
    const scale = Number(globalThis.Phone.textScale()) || 1;
    root.style.fontSize = `${Math.round(Math.min(Math.max(scale, 1), 1.3) * 100)}%`;
  } catch {
    // 100%
  }
  try {
    if (JSON.parse(globalThis.Phone.load('state')).paper === 'cream') root.dataset.paper = 'cream';
  } catch {
    // white
  }
})();
