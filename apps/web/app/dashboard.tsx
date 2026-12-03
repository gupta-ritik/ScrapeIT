"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import type { FormEvent } from "react";
import {
  message, minor, money, request, search,
  type Advice, type Alert, type Basket, type Currency, type History, type Offer,
  type PriceAnalysis, type Pricing, type Product, type Provider, type Result, type Session, type Watch,
} from "./api";

const categories = ["electronics", "grocery", "books", "home", "fashion", "beauty"];
const examples = ["iPhone 17", "iPhone 15", "Headphones", "Basmati rice"];
const pages = ["Compare", "Saved", "Basket", "Assistant", "Providers"] as const;
type Page = typeof pages[number];

const appleListings: Record<string, string> = {
  "iphone-17-256-black": "https://www.apple.com/in/shop/buy-iphone/iphone-17/6.3%22-display-256gb-black",
  "iphone-17-512-black": "https://www.apple.com/in/shop/buy-iphone/iphone-17/6.3%22-display-512gb-black",
};

function flipkartSearch(query: string) {
  return "https://www.flipkart.com/search?" + new URLSearchParams({ q: query });
}

function OfferRows({ offers }: { offers: Offer[] }) {
  const ceiling = Math.max(0, ...offers.map(offer => offer.total_minor ?? 0));
  return <div className="offer-list" data-visual="comparison">{offers.map(offer => (
    <div className="offer-row" key={offer.id}>
      <div><strong>{offer.seller}</strong><small>
        {offer.source === "demo" ? "Demo · " : ""}{offer.stale ? "Stale · " : ""}
        {offer.availability === "unknown" ? "Availability unknown" : offer.availability.replaceAll("_", " ")}
        {offer.source === "live" && ` · Updated ${new Date(offer.observed_at).toLocaleString()}`}
      </small></div>
      <div className="offer-end"><strong>{money(offer.total_minor, offer.currency)}</strong>
        {offer.url && <a href={offer.url} target="_blank" rel="noopener noreferrer">Visit retailer ↗</a>}
      </div>
      {ceiling > 0 && offer.total_minor != null && <div className="offer-bar" aria-hidden="true">
        <span style={{ width: (offer.total_minor / ceiling) * 100 + "%" }} />
      </div>}
    </div>
  ))}</div>;
}

export default function Dashboard() {
  const [page, setPage] = useState<Page>("Compare");
  const [query, setQuery] = useState("");
  const [selected, setSelected] = useState<Product | null>(null);
  const [currency, setCurrency] = useState<Currency>("INR");
  const [searchedCurrency, setSearchedCurrency] = useState<Currency>("INR");
  const [category, setCategory] = useState("");
  const [sort, setSort] = useState("relevance");
  const [postal, setPostal] = useState("");
  const [limit, setLimit] = useState("");
  const [inStock, setInStock] = useState(false);
  const [appliedSearch, setAppliedSearch] = useState("q=Browse+all");
  const [result, setResult] = useState<Result | null>(null);
  const [busy, setBusy] = useState(true);
  const [searchError, setSearchError] = useState("");
  const [refreshError, setRefreshError] = useState("");
  const [session, setSession] = useState<Session | null>(null);
  const [accountOpen, setAccountOpen] = useState(false);
  const [watches, setWatches] = useState<Watch[]>([]);
  const [alerts, setAlerts] = useState<Alert[]>([]);
  const [providerList, setProviderList] = useState<Provider[]>([]);
  const [providerFilter, setProviderFilter] = useState("");
  const [history, setHistory] = useState<History[]>([]);
  const [analysis, setAnalysis] = useState<Record<string, PriceAnalysis>>({});
  const [historyNote, setHistoryNote] = useState("");
  const [feedback, setFeedback] = useState("");
  const [basketItems, setBasketItems] = useState<{ product: Product; currency: Currency; quantity: number }[]>([]);
  const [basketResult, setBasketResult] = useState<Basket | null>(null);
  const [advice, setAdvice] = useState<Advice | null>(null);
  const [pricing, setPricing] = useState<Pricing | null>(null);
  const controller = useRef<AbortController | null>(null);
  const detailsController = useRef<AbortController | null>(null);
  const closeDetail = useRef<HTMLDialogElement>(null);
  const accountDialog = useRef<HTMLDialogElement>(null);
  const canRefreshLive = result?.providers.some(provider => provider.state === "verified") ?? false;

  const runSearch = useCallback(async (term: string, params = new URLSearchParams()) => {
    controller.current?.abort();
    const current = new AbortController();
    controller.current = current;
    params.set("q", term.trim() || "Browse all");
    setAppliedSearch(params.toString());
    setBusy(true);
    setSearchError("");
    setRefreshError("");
    setResult(null);
    try {
      await search(params, current.signal, setResult);
    } catch (error) {
      if (!current.signal.aborted) setSearchError(message(error));
    } finally {
      if (!current.signal.aborted) setBusy(false);
    }
  }, []);

  useEffect(() => {
    if (busy || !canRefreshLive || page !== "Compare") return;
    let refresh: AbortController | undefined;
    const timer = window.setInterval(() => {
      if (refresh || document.visibilityState !== "visible") return;
      const current = new AbortController();
      refresh = current;
      let latest: Result | undefined;
      void search(new URLSearchParams(appliedSearch), current.signal, snapshot => { latest = snapshot; })
        .then(() => {
          if (current.signal.aborted) return;
          if (latest && !latest.partial) {
            setResult(latest);
            setRefreshError("");
          } else {
            setRefreshError("A retailer feed did not refresh. Showing the previous results.");
          }
        })
        .catch(() => {
          if (!current.signal.aborted) setRefreshError("Could not refresh the retailer feeds. Showing the previous results.");
        })
        .finally(() => { refresh = undefined; });
    }, 30_000);
    return () => { window.clearInterval(timer); refresh?.abort(); };
  }, [appliedSearch, busy, canRefreshLive, page]);

  useEffect(() => {
    const initial = new AbortController();
    controller.current = initial;
    void search(new URLSearchParams({ q: "Browse all" }), initial.signal, setResult)
      .catch(error => { if (!initial.signal.aborted) setSearchError(message(error)); })
      .finally(() => { if (!initial.signal.aborted) setBusy(false); });
    return () => {
      controller.current?.abort();
      detailsController.current?.abort();
    };
  }, []);

  function submitSearch(term = query) {
    setPage("Compare");
    try {
      const params = new URLSearchParams({ currency, sort, in_stock: String(inStock) });
      if (category) params.set("category", category);
      if (postal) params.set("postal_code", postal);
      const max = minor(limit);
      if (max !== null) params.set("max_price", String(max));
      setSearchedCurrency(currency);
      void runSearch(term, params);
    } catch (error) {
      setSearchError(message(error));
    }
  }

  async function refreshSaved(active: Session) {
    const [saved, inbox] = await Promise.all([
      request<Watch[]>("/watchlist", {}, active.token),
      request<Alert[]>("/alerts", {}, active.token),
    ]);
    setWatches(saved);
    setAlerts(inbox);
  }

  async function action(work: () => Promise<void>) {
    setFeedback("");
    try { await work(); } catch (error) { setFeedback(message(error)); }
  }

  function navigate(next: Page) {
    setPage(next);
    setFeedback("");
    if (next === "Saved" && session) void action(() => refreshSaved(session));
    if (next === "Providers") void action(async () => setProviderList(await request<Provider[]>("/providers")));
  }

  function accountModal() {
    setFeedback("");
    setAccountOpen(true);
    accountDialog.current?.showModal();
  }

  async function signIn(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const values = new FormData(event.currentTarget);
    const register = (event.nativeEvent as SubmitEvent).submitter?.getAttribute("value") === "register";
    await action(async () => {
      const active = await request<Session>("/auth/" + (register ? "register" : "login"), {
        method: "POST", body: JSON.stringify(Object.fromEntries(values)),
      });
      await refreshSaved(active);
      setSession(active);
      accountDialog.current?.close();
      setFeedback(register ? "Account created." : "Signed in.");
    });
  }

  async function endSession(remove: boolean) {
    if (!session || (remove && !window.confirm("Delete your account, saved products and alerts?"))) return;
    await action(async () => {
      await request(remove ? "/auth/account" : "/auth/logout", { method: remove ? "DELETE" : "POST" }, session.token);
      setSession(null);
      setWatches([]);
      setAlerts([]);
      accountDialog.current?.close();
      setFeedback(remove ? "Account deleted." : "Signed out.");
    });
  }

  function detail(product: Product) {
    detailsController.current?.abort();
    const current = new AbortController();
    detailsController.current = current;
    setSelected(product);
    setHistory([]);
    setAnalysis({});
    setHistoryNote("Loading history…");
    setFeedback("");
    closeDetail.current?.showModal();
    const path = "/products/" + encodeURIComponent(product.id);
    const currency = product.offers[0].currency;
    void request<History[]>(path + "/history?currency=" + currency, { signal: current.signal }).then(points => {
      setHistory(points);
      setHistoryNote(points.length ? "" : "No observations recorded yet.");
    }).catch(error => { if (!current.signal.aborted) setHistoryNote(message(error)); });
    const providers = new Set(product.offers.filter(offer => offer.source === "live").map(offer => offer.provider));
    for (const provider of providers) {
      const params = new URLSearchParams({ provider, currency });
      void request<PriceAnalysis>(path + "/analysis?" + params, { signal: current.signal }).then(report => {
        setAnalysis(reports => ({ ...reports, [provider]: report }));
      }).catch(error => { if (!current.signal.aborted) setFeedback(message(error)); });
    }
  }

  async function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!session || !selected) return;
    const fields = new FormData(event.currentTarget);
    await action(async () => {
      await request("/watchlist/" + encodeURIComponent(selected.id), {
        method: "PUT",
        body: JSON.stringify({
          currency: selected.offers[0].currency, target_minor: minor(String(fields.get("target"))),
          alerts_enabled: fields.has("alerts"),
        }),
      }, session.token);
      await refreshSaved(session);
      setFeedback("Product saved.");
    });
  }

  function add(product: Product) {
    const offerCurrency = product.offers[0].currency;
    if (basketItems.length && basketItems[0].currency !== offerCurrency) {
      setFeedback("Remove your existing basket items before switching currency.");
      return;
    }
    if (basketItems.some(item => item.product.id === product.id)) {
      setFeedback("This product is already in your basket.");
      return;
    }
    setBasketItems(items => {
      const sameCurrency = items.filter(item => item.currency === offerCurrency);
      if (sameCurrency.some(item => item.product.id === product.id)) return sameCurrency;
      return [...sameCurrency, { product, currency: offerCurrency, quantity: 1 }];
    });
    setBasketResult(null);
    setFeedback("Product added to your basket. The basket uses one currency.");
  }

  async function compareBasket() {
    await action(async () => setBasketResult(await request<Basket>("/basket", {
      method: "POST", body: JSON.stringify({
        items: basketItems.map(item => ({ product_id: item.product.id, quantity: item.quantity })),
        currency: basketItems[0].currency,
      }),
    })));
  }

  async function ask(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    await action(async () => setAdvice(await request<Advice>("/assistant", {
      method: "POST", body: JSON.stringify({
        query: data.get("query"), budget_minor: minor(String(data.get("budget"))), currency,
      }),
    })));
  }

  async function calculate(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const fields = new FormData(event.currentTarget);
    const value = (name: string) => minor(String(fields.get(name)));
    await action(async () => setPricing(await request<Pricing>("/pricing", {
      method: "POST", body: JSON.stringify({
        item_minor: value("item"), shipping_minor: value("shipping"), tax_minor: value("tax"),
        coupon_minor: value("coupon") ?? 0, coupon_minimum_minor: value("couponMin") ?? 0,
        card_cashback_minor: value("cashback") ?? 0, card_minimum_minor: value("cardMin") ?? 0,
        card_eligible: fields.has("eligible"), currency,
      }),
    })));
  }

  const currentWatch = session && selected && watches.find(
    watch => watch.product_id === selected.id && watch.currency === selected.offers[0]?.currency,
  );
  const providerIssues = result?.providers.filter(provider => ["error", "timeout"].includes(provider.state)) ?? [];

  return <>
    <a className="skip" href="#main">Skip to content</a>
    <header className="site-header">
      <div className="wrap nav">
        <button className="brand" onClick={() => navigate("Compare")}><i aria-hidden="true">S</i> ScrapeIT</button>
        <nav aria-label="Main navigation">{pages.map(item => <button
          key={item} aria-current={item === page ? "page" : undefined} onClick={() => navigate(item)}
        >{item}{item === "Basket" && basketItems.length > 0 ? " (" + basketItems.length + ")" : ""}</button>)}</nav>
        <button className="outline" onClick={accountModal}>{session?.username || "Sign in"}</button>
      </div>
    </header>
    <main id="main" className="wrap">
      {page === "Compare" && <>
        <section className="hero" aria-labelledby="title" data-enter>
          <div className="hero-content">
            <h1 id="title">Price comparison<br />for Indian shoppers.</h1>
            <p>Compare retailer offers for the same product variant, including shipping and taxes when available.</p>
            <label className="search-label" htmlFor="search">Search products</label>
            <form className="search" onSubmit={event => { event.preventDefault(); submitSearch(); }}>
              <input id="search" value={query} onChange={event => setQuery(event.target.value)}
                minLength={2} maxLength={120} placeholder="Try iPhone 17 or headphones" />
              <button className="primary">Compare prices <span aria-hidden="true">↗</span></button>
            </form>
            <div className="result-status" role="status">
              {searchError || refreshError || (busy ? "Finding offers…" : result ?
                result.products.length + (result.products.length === 1 ? " matching variant" : " matching variants") : "")}
            </div>
            {result && !busy && <a href="#results">View search results ↓</a>}
          </div>
          <aside className="preview" aria-label="Comparison preview">
            <div className="preview-top"><span className="indicator" /> Comparison preview
              {result?.products[0]?.offers.every(offer => offer.source === "demo") && <span className="demo">Demo</span>}
            </div>
            {result?.products[0] ? <>
              <div className="preview-product"><span>Same product variant</span><strong>{result.products[0].name}</strong>
                <small>{result.products[0].variant}</small></div>
              <OfferRows offers={result.products[0].offers.slice(0, 3)} />
            </> : <div className="preview-product"><strong>{busy ? "Finding offers…" : "Compare prices by variant"}</strong>
              <small>Search for a product to see its offer breakdown.</small></div>}
          </aside>
        </section>
        <section className="workspace" aria-labelledby="results">
          <div className="workspace-heading"><h2 id="results">{result && result.query !== "Browse all" ? `Results for ${result.query}` : "Compare products"}</h2>
            <p>{result?.products.some(product => product.offers.some(offer => offer.source === "live")) ?
              "Retailer feeds refresh every 30 seconds while this page is open. Offers show the retailer’s last observation." :
              "No live retailer offers loaded for this search. Demo results are labeled."}</p></div>
          <div className="examples" aria-label="Example searches">{examples.map(example => <button className="outline" key={example}
            onClick={() => { setQuery(example); submitSearch(example); }}>{example}</button>)}</div>
          <form className="filters" onSubmit={event => { event.preventDefault(); submitSearch(); }}>
            <label>Category<select value={category} onChange={event => setCategory(event.target.value)}>
              <option value="">All categories</option>{categories.map(item => <option key={item}>{item}</option>)}
            </select></label>
            <label>Currency<select value={currency} onChange={event => setCurrency(event.target.value as Currency)}>
              <option value="INR">INR · India</option><option value="USD">USD · US</option>
            </select></label>
            <label>Postal code<input value={postal} onChange={event => setPostal(event.target.value)}
              pattern="[0-9]{5,6}" inputMode="numeric" maxLength={6} placeholder={currency === "INR" ? "110001" : "10001"} /></label>
            <label>Max total<input value={limit} onChange={event => setLimit(event.target.value)} inputMode="decimal" placeholder="Any amount" /></label>
            <label>Sort by<select value={sort} onChange={event => setSort(event.target.value)}>
              <option value="relevance">Relevance</option><option value="price_asc">Lowest total</option>
              <option value="price_desc">Highest total</option>
            </select></label>
            <label className="check"><input type="checkbox" checked={inStock} onChange={event => setInStock(event.target.checked)} /> In stock</label>
            <button className="outline">Apply filters</button>
          </form>
          {providerIssues.length > 0 && <p className="result-status">Some providers are unavailable. <button className="text-button" onClick={() => navigate("Providers")}>View providers</button></p>}
          {result && !result.products.length && !busy && <div className="panel empty-results">
            <p>No catalog match. Try a shorter search or clear a filter.</p>
            {searchedCurrency === "INR" && result.query !== "Browse all" && <div className="inline retailer-search">
              <a href={"https://www.amazon.in/s?" + new URLSearchParams({ k: result.query })} target="_blank" rel="noopener noreferrer">Search Amazon India ↗</a>
              <a href={flipkartSearch(result.query)} target="_blank" rel="noopener noreferrer">Search Flipkart ↗</a>
            </div>}
          </div>}
          <div className="products">{result?.products.map(product => <article className="product" key={product.id}>
            <div className="product-heading"><span className="category">{product.category}</span>
              <h3>{product.name}</h3><p>{product.variant}</p></div>
            <OfferRows offers={product.offers} />
            {appleListings[product.id] && <div className="inline retailer-search">
              <a href={appleListings[product.id]} target="_blank" rel="noopener noreferrer">Check price and stock at Apple India ↗</a>
              <a href={flipkartSearch(product.name + " " + product.variant.replace(" · ", " "))}
                target="_blank" rel="noopener noreferrer">Find this variant on Flipkart ↗</a>
            </div>}
            <button className="outline" onClick={() => detail(product)}>View comparison <span aria-hidden="true">↗</span></button>
          </article>)}</div>
        </section>
      </>}
      {page !== "Compare" && <section className="subpage">
        <h1>{page === "Saved" ? "Saved products" : page === "Basket" ? "Shopping basket" : page === "Assistant" ? "Shopping assistant" : "Provider status"}</h1>
        {page === "Saved" && (!session ? <div className="panel"><p>Sign in to save products and set price alerts.</p><button className="primary" onClick={accountModal}>Sign in</button></div> :
          <><div className="panel">
            {!watches.length && <p>Your watchlist is empty.</p>}
            {watches.map(watch => <div className="offer-row" key={watch.product_id + watch.currency}>
              <div><strong>{watch.name}</strong><small>{watch.currency} · {watch.alerts_enabled && watch.target_minor != null ? "Alert at " + money(watch.target_minor, watch.currency) : "Alerts off"}</small></div>
              <div className="inline">
                {watch.alerts_enabled && <button className="outline" onClick={() => void action(async () => {
                  await request("/watchlist/" + encodeURIComponent(watch.product_id), {
                    method: "PUT", body: JSON.stringify({ currency: watch.currency, target_minor: watch.target_minor, alerts_enabled: false }),
                  }, session.token);
                  await refreshSaved(session);
                })}>Disable alerts</button>}
                <button className="outline" onClick={() => void action(async () => {
                  await request("/watchlist/" + encodeURIComponent(watch.product_id) + "?currency=" + watch.currency,
                    { method: "DELETE" }, session.token); await refreshSaved(session);
                })}>Remove</button>
              </div>
            </div>)}
          </div><h2>Price alerts</h2><div className="panel">
            {!alerts.length && <p>No price alerts yet. Alerts use current live offers.</p>}
            {alerts.map(alert => <div className="offer-row" key={alert.id}><div>
              <strong>{watches.find(w => w.product_id === alert.product_id)?.name || alert.product_id}</strong>
              <small>{money(alert.total_minor, alert.currency)} · {new Date(alert.created_at).toLocaleString()}</small>
            </div>{!alert.read && <button className="outline" onClick={() => void action(async () => {
              await request("/alerts/" + alert.id + "/read", { method: "POST" }, session.token); await refreshSaved(session);
            })}>Mark read</button>}</div>)}
          </div></>)}
        {page === "Basket" && <><div className="panel">
          {!basketItems.length && <p>Open a product comparison to add it to your basket.</p>}
          {basketItems.map(item => <div className="offer-row" key={item.product.id}>
            <div><strong>{item.product.name}</strong><small>{item.product.variant}</small></div>
            <div className="inline"><label>Quantity<input className="quantity" type="number" min="1" max="20"
              value={item.quantity} onChange={event => {
                const quantity = event.target.valueAsNumber;
                if (quantity < 1 || quantity > 20 || !Number.isInteger(quantity)) return;
                setBasketItems(items => items.map(row => row === item ? { ...row, quantity } : row)); setBasketResult(null);
              }} /></label><button className="outline" onClick={() => {
                setBasketItems(items => items.filter(row => row !== item)); setBasketResult(null);
              }}>Remove</button></div>
          </div>)}
          {basketItems.length > 0 && <button className="primary" onClick={() => void compareBasket()}>Compare basket</button>}
          {basketResult && <div className="answer"><strong>{money(basketResult.total_minor, basketResult.currency)}</strong>
            <p>Based on listed unit totals. Retailer bundle and order-level shipping rules may differ.</p>
            {basketResult.unavailable.length > 0 && <p>Some items have no eligible offer.</p>}
            <OfferRows offers={Object.values(basketResult.offers)} /></div>}
        </div><h2>Price calculator</h2>
        <form className="panel calculator" onSubmit={event => void calculate(event)}>
          {[
            ["item", "Item price"], ["shipping", "Shipping"], ["tax", "Additional tax"],
            ["coupon", "Coupon amount"], ["couponMin", "Coupon minimum"],
            ["cashback", "Card cashback"], ["cardMin", "Card minimum"],
          ].map(([name, label]) => <label key={name}>{label}<input name={name} required={name === "item"} inputMode="decimal" /></label>)}
          <label className="check"><input type="checkbox" name="eligible" /> Eligible card</label>
          <button className="primary">Calculate in {currency}</button>
          {pricing && <p className="answer">Payable {money(pricing.payable_minor, pricing.currency)} · Effective {money(pricing.effective_minor, pricing.currency)}</p>}
        </form></>}
        {page === "Assistant" && <div className="panel">
          <p>Find the lowest eligible offer in the catalog with links to the evidence used.</p>
          <form className="stack" onSubmit={event => void ask(event)}>
            <label>Product search<input name="query" required minLength={2} maxLength={120} placeholder="Sony headphones" /></label>
            <label>Maximum budget ({currency})<input name="budget" inputMode="decimal" /></label>
            <button className="primary">Find an offer</button>
          </form>
          {advice && <div className="answer"><p>{advice.answer}</p><OfferRows offers={advice.evidence} /></div>}
        </div>}
        {page === "Providers" && <div className="panel">
          <label>Filter providers<input value={providerFilter} onChange={event => setProviderFilter(event.target.value)} placeholder="Retailer name" /></label>
          {(providerList.length || providerIssues.length) ? (providerList.length ? providerList : providerIssues)
            .filter(provider => provider.name.toLowerCase().includes(providerFilter.toLowerCase()))
            .map(provider => <div className="offer-row" key={provider.id}>
              <div><strong>{provider.name}</strong><small>{provider.category}</small></div>
              <span className="category">{providerIssues.find(issue => issue.id === provider.id)?.state || provider.state}</span>
            </div>) : <p>Loading provider status…</p>}
        </div>}
      </section>}
      {feedback && !selected && !accountOpen && <p role="status" className="notice">{feedback}</p>}
    </main>
    <footer className="wrap footer"><span>ScrapeIT</span><a href="https://github.com/gupta-ritik/ScrapeIT">GitHub ↗</a></footer>
    <dialog ref={closeDetail} onClose={() => { detailsController.current?.abort(); setSelected(null); setFeedback(""); }} aria-labelledby="detail-title">
      {selected && <>
        <div className="dialog-title"><h2 id="detail-title">{selected.name}</h2><form method="dialog"><button className="outline" aria-label="Close comparison">×</button></form></div>
        <p>{selected.variant}</p>
        <div className="breakdowns">{selected.offers.map(offer => <article key={offer.id}>
          <h3>{offer.seller} {offer.source === "demo" && <span className="demo">Demo</span>}</h3>
          <dl>{([["Item", offer.item_minor], ["Shipping", offer.shipping_minor], ["Tax", offer.tax_minor], ["Total", offer.total_minor]] as const)
            .map(([label, amount]) => <div key={label}><dt>{label}</dt><dd>{amount == null ? "Unknown" : money(amount, offer.currency)}</dd></div>)}</dl>
          <small>{offer.stale ? "Stale · " : ""}Observed {new Date(offer.observed_at).toLocaleDateString()}</small>
          {offer.url && <p><a href={offer.url} target="_blank" rel="noopener noreferrer">Visit retailer ↗</a></p>}
        </article>)}</div>
        <h3>Price history</h3>
        {historyNote && <p role="status">{historyNote}</p>}
        {history.length > 0 && <ul className="history">{history.map((point, index) => <li key={point.provider + point.observed_at + index}>
          {new Date(point.observed_at).toLocaleDateString()} · {point.provider} · {money(point.total_minor, point.currency)} {point.source === "demo" && "· Demo"}
        </li>)}</ul>}
        {Object.entries(analysis).map(([provider, report]) => <div className="offer-row" key={provider}>
          <strong>{selected.offers.find(offer => offer.provider === provider)?.seller}</strong>
          {report.historical_median_minor == null ? <small>Fewer than five recent observation days.</small> :
            <small>30-day median {money(report.historical_median_minor, selected.offers[0].currency)} over {report.sample_days} days.
              {report.difference_minor != null && report.difference_minor !== 0 && " Today's total is "
                + money(Math.abs(report.difference_minor), selected.offers[0].currency)
                + (report.difference_minor > 0 ? " below the median." : " above the median.")}
              {report.next_day_estimate_minor != null && " Estimated " + money(report.next_day_estimate_minor, selected.offers[0].currency)
                + " for " + report.forecast_for + ". Backtest average error " + money(report.backtest_mae_minor, selected.offers[0].currency) + "."}
            </small>}
        </div>)}
        <button className="outline" onClick={() => add(selected)}>Add to basket</button>
        {session ? <form key={selected.id} className="watch-form" onSubmit={event => void save(event)}>
          <label>Alert target ({selected.offers[0].currency})<input name="target" inputMode="decimal"
            defaultValue={currentWatch && currentWatch.target_minor != null ? currentWatch.target_minor / 100 : ""} /></label>
          <label className="check"><input type="checkbox" name="alerts" defaultChecked={currentWatch ? currentWatch.alerts_enabled : true} /> Enable alerts</label>
          <button className="primary">Save product</button>
        </form> : <p>Sign in from the header to save products and set alerts.</p>}
        {feedback && <p role="status">{feedback}</p>}
      </>}
    </dialog>
    <dialog ref={accountDialog} onClose={() => setAccountOpen(false)} aria-labelledby="account-title">
      <div className="dialog-title"><h2 id="account-title">{session ? "Account settings" : "Sign in"}</h2>
        <form method="dialog"><button className="outline" aria-label="Close account">×</button></form></div>
      {session ? <><p>Signed in as {session.username}.</p><div className="inline">
        <button className="outline" onClick={() => void endSession(false)}>Sign out</button>
        <button className="outline danger" onClick={() => void endSession(true)}>Delete account</button>
      </div></> : <form className="stack" onSubmit={event => void signIn(event)}>
        <label>Username<input name="username" required minLength={3} maxLength={48} autoComplete="username" /></label>
        <label>Password<input name="password" type="password" required minLength={12} maxLength={128} autoComplete="current-password" /></label>
        <div className="inline"><button className="primary" value="login">Sign in</button>
          <button className="outline" value="register">Create account</button></div>
      </form>}
      {feedback && <p role="status">{feedback}</p>}
    </dialog>
  </>;
}
