import { useEffect, useState } from "react";
import { Button, Linking, ScrollView, StyleSheet, Text, TextInput, View } from "react-native";
import { StatusBar } from "expo-status-bar";
import * as SecureStore from "expo-secure-store";
import type { components } from "../../packages/shared-types/api";

type Model = components["schemas"];
const base = process.env.EXPO_PUBLIC_API_URL ?? "http://10.0.2.2:8000";
const sessionKey = "scrapeit-session";
const formatter = new Intl.NumberFormat("en-IN", { style: "currency", currency: "INR" });

async function api<T>(path: string, options: RequestInit = {}, token?: string): Promise<T> {
  const response = await fetch(base + path, {
    ...options,
    headers: {
      ...(options.body ? { "Content-Type": "application/json" } : {}),
      ...(token ? { Authorization: "Bearer " + token } : {}),
    },
  });
  if (!response.ok) {
    const error = await response.json().catch(() => ({}));
    throw new Error(typeof error.detail === "string" ? error.detail : "Could not complete the request.");
  }
  return response.status === 204 ? undefined as T : response.json();
}

export default function App() {
  const [query, setQuery] = useState("");
  const [items, setItems] = useState<Model["Product"][]>([]);
  const [saved, setSaved] = useState<Model["Watch"][]>([]);
  const [alerts, setAlerts] = useState<Model["Alert"][]>([]);
  const [tab, setTab] = useState<"Compare" | "Saved">("Compare");
  const [status, setStatus] = useState("");
  const [busy, setBusy] = useState(false);
  const [session, setSession] = useState<Model["AccountSession"] | null>(null);
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");

  useEffect(() => {
    void SecureStore.getItemAsync(sessionKey).then(raw => {
      if (raw) {
        const stored = JSON.parse(raw) as Model["AccountSession"];
        if (Date.parse(stored.expires_at) > Date.now()) setSession(stored);
      }
    }).catch(() => setStatus("Could not restore your saved session."));
  }, []);

  async function run(action: () => Promise<void>) {
    setBusy(true);
    setStatus("");
    try { await action(); }
    catch (error) { setStatus(error instanceof Error ? error.message : "Could not reach ScrapeIT."); }
    finally { setBusy(false); }
  }

  async function loadSaved(active: Model["AccountSession"]) {
    const [watches, inbox] = await Promise.all([
      api<Model["Watch"][]>("/watchlist", {}, active.token),
      api<Model["Alert"][]>("/alerts", {}, active.token),
    ]);
    setSaved(watches);
    setAlerts(inbox);
  }

  function compare() {
    if (query.trim().length < 2) { setStatus("Enter a product name."); return; }
    void run(async () => {
      const result = await api<Model["SearchResult"]>("/search?q=" + encodeURIComponent(query.trim()));
      setItems(result.products);
      if (result.partial) setStatus("Some providers are unavailable.");
      else if (!result.products.length) setStatus("No matching products.");
    });
  }

  function authenticate(register: boolean) {
    void run(async () => {
      const active = await api<Model["AccountSession"]>(register ? "/auth/register" : "/auth/login", {
        method: "POST", body: JSON.stringify({ username, password }),
      });
      await SecureStore.setItemAsync(sessionKey, JSON.stringify(active));
      setSession(active);
      setPassword("");
      await loadSaved(active);
    });
  }

  return <ScrollView contentContainerStyle={styles.main} keyboardShouldPersistTaps="handled">
    <StatusBar style="dark" />
    <Text style={styles.title}>ScrapeIT</Text>
    <View style={styles.actions}>
      <Button title="Compare" disabled={busy} onPress={() => setTab("Compare")} />
      <Button title="Saved and alerts" disabled={busy} onPress={() => {
        setTab("Saved"); if (session) void run(() => loadSaved(session));
      }} />
    </View>
    {busy && <Text accessibilityLiveRegion="polite">Loading…</Text>}
    {!!status && <Text accessibilityLiveRegion="polite">{status}</Text>}
    {tab === "Compare" ? <>
      <Text style={styles.heading}>Compare prices</Text>
      <TextInput style={styles.field} value={query} onChangeText={setQuery} accessibilityLabel="Product name"
        placeholder="iPhone 15" maxLength={120} onSubmitEditing={compare} returnKeyType="search" />
      <Button title="Compare prices" disabled={busy} onPress={compare} />
      {items.map(product => <View style={styles.card} key={product.id}>
        <Text style={styles.heading}>{product.name}</Text>
        <Text>{product.variant}</Text>
        {product.offers.map(offer => <View key={offer.id} style={styles.offer}>
          <Text>{offer.seller} · {offer.total_minor == null ? "Total unavailable" : formatter.format(offer.total_minor / 100)}{offer.source === "demo" ? " · Demo" : ""}{offer.stale ? " · Stale" : ""}</Text>
          {offer.url && <Button title="Visit retailer" onPress={() => {
            if (offer.url?.startsWith("https://")) void Linking.openURL(offer.url).catch(() => setStatus("Could not open the retailer."));
          }} />}
        </View>)}
        {session && <Button title="Save product" disabled={busy} onPress={() => void run(async () => {
          const watchlist = await api<Model["Watch"][]>("/watchlist", {}, session.token);
          if (watchlist.some(watch => watch.product_id === product.id && watch.currency === "INR")) {
            setStatus("This product is already saved.");
            return;
          }
          await api("/watchlist/" + encodeURIComponent(product.id), {
            method: "PUT", body: JSON.stringify({ currency: "INR", alerts_enabled: false }),
          }, session.token);
          setStatus("Product saved. Set an alert target in the web app.");
        })} />}
      </View>)}
    </> : session ? <>
      <Text style={styles.heading}>Saved products</Text>
      {!saved.length && <Text>Your watchlist is empty.</Text>}
      {saved.map(watch => <View style={styles.card} key={watch.product_id + watch.currency}>
        <Text>{watch.name} · {watch.currency}</Text>
        <Button title="Remove" disabled={busy} onPress={() => void run(async () => {
          await api("/watchlist/" + encodeURIComponent(watch.product_id) + "?currency=" + watch.currency,
            { method: "DELETE" }, session.token);
          await loadSaved(session);
        })} />
      </View>)}
      <Text style={styles.heading}>Price alerts</Text>
      {!alerts.length && <Text>No alerts yet.</Text>}
      {alerts.map(alert => <Text key={alert.id}>
        {saved.find(watch => watch.product_id === alert.product_id)?.name ?? alert.product_id} · {alert.currency} {(alert.total_minor / 100).toFixed(2)}
      </Text>)}
      <Button title="Sign out" disabled={busy} onPress={() => void run(async () => {
        await api("/auth/logout", { method: "POST" }, session.token);
        await SecureStore.deleteItemAsync(sessionKey);
        setSession(null);
        setSaved([]);
        setAlerts([]);
      })} />
    </> : <>
      <Text style={styles.heading}>Sign in to save products</Text>
      <TextInput style={styles.field} autoCapitalize="none" accessibilityLabel="Username" placeholder="Username"
        value={username} onChangeText={setUsername} maxLength={48} />
      <TextInput style={styles.field} secureTextEntry accessibilityLabel="Password" placeholder="Password"
        value={password} onChangeText={setPassword} maxLength={128} />
      <View style={styles.actions}>
        <Button title="Sign in" disabled={busy} onPress={() => authenticate(false)} />
        <Button title="Create account" disabled={busy} onPress={() => authenticate(true)} />
      </View>
    </>}
  </ScrollView>;
}

const styles = StyleSheet.create({
  main: { padding: 20, paddingTop: 64, gap: 12, backgroundColor: "#f8f5ef", flexGrow: 1 },
  title: { fontSize: 34, color: "#211913", fontWeight: "700" },
  heading: { fontSize: 19, color: "#211913", fontWeight: "600" },
  field: { minHeight: 48, padding: 12, backgroundColor: "white", borderWidth: 1, borderColor: "#a59080", borderRadius: 7 },
  actions: { flexDirection: "row", gap: 10, flexWrap: "wrap" },
  card: { padding: 14, gap: 7, borderWidth: 1, borderColor: "#d8c8bb", backgroundColor: "white", borderRadius: 9 },
  offer: { paddingVertical: 5, gap: 5 },
});
