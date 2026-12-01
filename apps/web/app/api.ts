import type { components } from "../../../packages/shared-types/api";

type Schemas = components["schemas"];
export type Result = Schemas["SearchResult"];
export type Product = Schemas["Product"];
export type Offer = Schemas["Offer"];
export type Provider = Schemas["ProviderStatus"];
export type History = Schemas["HistoryPoint"];
export type PriceAnalysis = Schemas["PriceAnalysis"];
export type Watch = Schemas["Watch"];
export type Alert = Schemas["Alert"];
export type Session = Schemas["AccountSession"];
export type Advice = Schemas["AssistantResult"];
export type Basket = Schemas["BasketResult"];
export type Pricing = Schemas["DiscountResult"];
export type Currency = Offer["currency"];

const api = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

export async function request<T>(path: string, options: RequestInit = {}, token?: string): Promise<T> {
  const response = await fetch(api + path, {
    ...options,
    headers: {
      ...(options.body ? { "Content-Type": "application/json" } : {}),
      ...(token ? { Authorization: "Bearer " + token } : {}),
      ...options.headers,
    },
  });
  if (!response.ok) {
    const body = await response.json().catch(() => null);
    throw new Error(typeof body?.detail === "string" ? body.detail : "Check your input and try again.");
  }
  return response.status === 204 ? undefined as T : response.json();
}

export async function search(
  parameters: URLSearchParams, signal: AbortSignal, update: (result: Result) => void,
) {
  const response = await fetch(api + "/search/stream?" + parameters, { signal });
  if (!response.ok || !response.body) throw new Error("Search is unavailable. Try again.");
  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  try {
    for (;;) {
      const { value, done } = await reader.read();
      buffer += decoder.decode(value, { stream: !done });
      const lines = buffer.split("\n");
      buffer = lines.pop() ?? "";
      for (const line of lines) if (line) update(JSON.parse(line) as Result);
      if (done) break;
    }
    if (buffer.trim()) update(JSON.parse(buffer) as Result);
  } finally {
    await reader.cancel().catch(() => undefined);
    reader.releaseLock();
  }
}

export function money(value: number | null | undefined, currency: Currency) {
  if (value == null) return "Total unavailable";
  return new Intl.NumberFormat(currency === "INR" ? "en-IN" : "en-US", {
    style: "currency", currency,
    minimumFractionDigits: value % 100 === 0 ? 0 : 2,
  }).format(value / 100);
}

export function minor(value: string) {
  if (!value.trim()) return null;
  const [whole, fraction = ""] = value.split(".");
  if (!/^\d+$/.test(whole) || !/^\d{0,2}$/.test(fraction) || value.split(".").length > 2) {
    throw new Error("Enter an amount with up to two decimal places.");
  }
  const amount = Number(whole) * 100 + Number(fraction.padEnd(2, "0"));
  if (!Number.isSafeInteger(amount) || amount > 100_000_000) throw new Error("Amount is too large.");
  return amount;
}

export function message(error: unknown) {
  if (error instanceof TypeError) return "The API is offline. Check the connection and try again.";
  return error instanceof Error ? error.message : "Something went wrong. Try again.";
}
