const form = document.querySelector("form");
const status = document.querySelector("#status");
const results = document.querySelector("#results");
const button = document.querySelector("button");
const price = new Intl.NumberFormat("en-IN", { style: "currency", currency: "INR" });

form.addEventListener("submit", async event => {
  event.preventDefault();
  const query = String(new FormData(form).get("product")).trim();
  if (query.length < 2) {
    status.textContent = "Enter at least two characters.";
    return;
  }
  button.disabled = true;
  results.replaceChildren();
  status.textContent = "Comparing offers…";
  try {
    const response = await fetch("http://localhost:8000/search?" + new URLSearchParams({ q: query }), {
      signal: AbortSignal.timeout(7000),
    });
    if (!response.ok) throw new Error("Search failed");
    const result = await response.json();
    status.textContent = result.products.length
      ? result.partial ? "Some providers are unavailable." : result.products.length + " matching variants"
      : "No matching products.";
    for (const product of result.products.slice(0, 8)) {
      const item = document.createElement("li");
      const title = document.createElement("strong");
      title.textContent = product.name + " · " + product.variant;
      item.append(title);
      for (const offer of product.offers) {
        const row = document.createElement("div");
        const total = offer.total_minor == null ? "Total unavailable" : price.format(offer.total_minor / 100);
        row.textContent = offer.seller + " · " + total + (offer.source === "demo" ? " · Demo" : "")
          + (offer.stale ? " · Stale" : "");
        if (offer.url && new URL(offer.url).protocol === "https:") {
          const link = document.createElement("a");
          link.textContent = " Visit retailer ↗";
          link.href = offer.url;
          link.target = "_blank";
          link.rel = "noopener noreferrer";
          row.append(link);
        }
        item.append(row);
      }
      results.append(item);
    }
  } catch {
    status.textContent = "ScrapeIT is unavailable. Check that the local API is running.";
  } finally {
    button.disabled = false;
  }
});
