// Run manually in the StockHub browser console while the Historical Data dialog is open.
// Reads only the rendered OHLCV table and its visible ticker header. No network requests.
(async () => {
  if (location.hostname !== "portal.stockhubsecurities.com") throw Error("Open StockHub first.");
  const modal = document.querySelector("#mmkt-ohlcv-modal");
  if (!modal || !modal.getClientRects().length || getComputedStyle(modal).display === "none")
    throw Error("Open Historical Data for a stock first.");
  const header = modal.querySelector(".mmkt-modal-header");
  const lines = (header?.innerText || "").split(/\n/).map(s => s.trim());
  const psxIndex = lines.indexOf("PSX");
  const symbol = psxIndex > 0 ? lines[psxIndex - 1] : "";
  if (!/^[A-Z][A-Z0-9]{1,11}$/.test(symbol)) throw Error("Cannot identify ticker from dialog.");
  const rows = Array.from(modal.querySelectorAll("#mmkt-modal-ohlcv-tbody tr")).map(tr =>
    Array.from(tr.querySelectorAll("td")).map(td => td.innerText.trim()));
  if (rows.length < 30 || rows.length > 300) throw Error("Expected 30 to 300 daily bars.");
  const seen = new Set();
  const bars = rows.map(r => {
    if (r.length < 6 || !/^\d{4}-\d{2}-\d{2}$/.test(r[0]) || seen.has(r[0]))
      throw Error("Invalid or duplicate session date.");
    seen.add(r[0]);
    const n = r.slice(1, 6).map(v => {
      if (!/^\d[\d,]*(?:\.\d+)?$/.test(v)) throw Error("Invalid number.");
      return Number(v.replaceAll(",", ""));
    });
    const [o,h,l,c,v] = n;
    if (![o,h,l,c,v].every(Number.isFinite) || Math.min(o,h,l,c) <= 0 ||
        h < Math.max(o,c,l) || l > Math.min(o,c,h) || !Number.isSafeInteger(v) || v < 0)
      throw Error("Invalid OHLCV candle.");
    return [r[0],o,h,l,c,v];
  }).sort((a,b) => a[0].localeCompare(b[0]));
  const csv = "date,open,high,low,close,volume\n" + bars.map(r => r.join(",")).join("\n") + "\n";
  const bytes = new TextEncoder().encode(csv);
  const hash = Array.from(new Uint8Array(await crypto.subtle.digest("SHA-256", bytes)),
    b => b.toString(16).padStart(2, "0")).join("");
  const payload = {symbol, source:"stockhub_manual_provisional", row_count:bars.length,
    csv_sha256:hash, csv, captured_at:new Date().toISOString()};
  const url = URL.createObjectURL(new Blob([JSON.stringify(payload)], {type:"application/json"}));
  const link = document.createElement("a");
  link.href = url; link.download = symbol + ".stockhub.json";
  document.body.appendChild(link); link.click(); link.remove(); URL.revokeObjectURL(url);
  console.info("Downloaded " + symbol + " OHLCV export (" + bars.length + " bars).");
})();
