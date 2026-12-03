// buechli Telegram-Worker (Cloudflare Workers, gratis Stufe reicht).
//
// Telegram schickt jede Nachricht per Webhook hierher. Der Worker
//   - legt Fotos und PDFs sofort in eingang/belege/ des Buchhaltungs-Repos (GitHub)
//   - beantwortet /start, /id und /eingang selbst
//   - gibt alles andere (Fragen, /offen, /fehlt, /saldo) an eine Claude-Code-Routine weiter,
//     die im Repo mit buechli nachschaut und per Telegram antwortet.
//
// Secrets (wrangler secret put …): TELEGRAM_TOKEN, WEBHOOK_SECRET, GITHUB_TOKEN, ROUTINE_URL, ROUTINE_TOKEN
// Variablen (wrangler.toml [vars]): GITHUB_REPO, ERLAUBT (Chat-IDs, kommagetrennt)

import { ladeLeads, textLeads, textMorgen, textTermine } from "./leads.js";

const TG = "https://api.telegram.org";
const HILFE =
  "Schick mir Fotos oder PDFs von Quittungen und Rechnungen, ich lege sie in den Eingang. " +
  "Ein Satz dazu (Bildtext) hilft beim Zuordnen, z.B. «Schrauben für die Carts».\n\n" +
  "/offen – offene Rechnungen\n/fehlt – Buchungen ohne Beleg\n/saldo – Bank und Karte\n" +
  "/eingang – Belege, die noch nicht zugeordnet sind\n" +
  "/leads – offene Anfragen und was zu tun ist\n/termine – was wann wo gebucht ist\n\nAndere Fragen beantworte ich auch, das dauert etwa eine Minute.";

export default {
  async fetch(req, env, ctx) {
    const url = new URL(req.url);
    // Meldungen anderer Routinen (z.B. Mail-Entwürfe) an die erlaubten Chats weiterleiten
    if (req.method === "POST" && url.pathname === "/melden") {
      if (!env.MELDEN_SECRET || req.headers.get("authorization") !== `Bearer ${env.MELDEN_SECRET}`) {
        return new Response("nicht erlaubt", { status: 401 });
      }
      const { titel = "", text = "" } = await req.json().catch(() => ({}));
      if (!text.trim()) return new Response("text fehlt", { status: 400 });
      const nachricht = (titel ? `${titel}\n\n` : "") + text;
      for (const chat of (env.ERLAUBT || "").split(",").map((x) => x.trim()).filter(Boolean)) {
        await senden(env, chat, nachricht);
      }
      return new Response("ok");
    }
    if (req.method !== "POST" || url.pathname !== "/telegram") {
      return new Response("buechli telegram worker", { status: 200 });
    }
    if (req.headers.get("X-Telegram-Bot-Api-Secret-Token") !== env.WEBHOOK_SECRET) {
      return new Response("nicht erlaubt", { status: 401 });
    }
    const update = await req.json();
    // Telegram sofort bestätigen, die Arbeit läuft im Hintergrund weiter
    ctx.waitUntil(verarbeite(update, env).catch((e) => console.error("Fehler:", e.stack || e)));
    return new Response("ok");
  },

  // Jeden Morgen (Cron in wrangler.toml): Zu tun, gebuchte Termine, überfällige Rechnungen
  async scheduled(event, env, ctx) {
    ctx.waitUntil((async () => {
      const leads = await ladeLeads(env);
      const s = await stand(env).catch(() => null);
      const text = textMorgen(leads, s);
      for (const chat of (env.ERLAUBT || "").split(",").map((x) => x.trim()).filter(Boolean)) {
        await senden(env, chat, text);
      }
    })().catch((e) => console.error("Morgen-Nachricht:", e.stack || e)));
  },
};

async function tg(env, methode, werte) {
  const r = await fetch(`${TG}/bot${env.TELEGRAM_TOKEN}/${methode}`, {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify(werte),
  });
  const d = await r.json();
  if (!d.ok) throw new Error(`Telegram ${methode}: ${d.description}`);
  return d.result;
}

const senden = (env, chat, text) => tg(env, "sendMessage", { chat_id: chat, text: text.slice(0, 4000) });

function erlaubt(env, chat) {
  return (env.ERLAUBT || "").split(",").map((s) => s.trim()).filter(Boolean).includes(String(chat));
}

async function github(env, pfad, init = {}) {
  const r = await fetch(`https://api.github.com/repos/${env.GITHUB_REPO}/contents/${pfad}`, {
    ...init,
    headers: {
      authorization: `Bearer ${env.GITHUB_TOKEN}`,
      accept: "application/vnd.github+json",
      "user-agent": "buechli-telegram-worker",
      ...(init.headers || {}),
    },
  });
  if (!r.ok && r.status !== 404) throw new Error(`GitHub ${r.status}: ${await r.text()}`);
  return r.status === 404 ? null : r.json();
}

function base64(bytes) {
  let s = "";
  const u = new Uint8Array(bytes);
  for (let i = 0; i < u.length; i += 0x8000) s += String.fromCharCode(...u.subarray(i, i + 0x8000));
  return btoa(s);
}

function zeitstempel(unix) {
  // Ortszeit Zürich für den Dateinamen, z.B. 2026-12-02_140500
  const teile = Object.fromEntries(
    new Intl.DateTimeFormat("de-CH", {
      timeZone: "Europe/Zurich", year: "numeric", month: "2-digit", day: "2-digit",
      hour: "2-digit", minute: "2-digit", second: "2-digit", hour12: false,
    }).formatToParts(new Date(unix * 1000)).map((p) => [p.type, p.value]),
  );
  return {
    datei: `${teile.year}-${teile.month}-${teile.day}_${teile.hour}${teile.minute}${teile.second}`,
    lesbar: `${teile.day}.${teile.month}.${teile.year} ${teile.hour}:${teile.minute}`,
  };
}

const sauber = (s) => s.replace(/[^A-Za-z0-9._-]+/g, "-").replace(/^-+|-+$/g, "") || "beleg";

async function belegAblegen(env, n) {
  const chat = n.chat.id;
  const datei = n.photo
    ? { id: n.photo[n.photo.length - 1].file_id, name: `foto-${n.message_id}.jpg` }
    : { id: n.document.file_id, name: n.document.file_name || `datei-${n.message_id}` };
  const info = await tg(env, "getFile", { file_id: datei.id });
  const roh = await fetch(`${TG}/file/bot${env.TELEGRAM_TOKEN}/${info.file_path}`);
  if (!roh.ok) throw new Error(`Download ${roh.status}`);
  const bytes = await roh.arrayBuffer();
  const von = sauber(n.from?.first_name || "unbekannt");
  const z = zeitstempel(n.date);
  let name = `${z.datei}_${von}_${sauber(datei.name)}`;
  if (!/\.[A-Za-z0-9]+$/.test(name) && /\.[A-Za-z0-9]+$/.test(info.file_path)) name += info.file_path.match(/\.[A-Za-z0-9]+$/)[0];
  const pfad = `eingang/belege/${name}`;
  const notiz = n.caption || "";
  // Zuerst die Notiz, dann den Beleg: der Push des Belegs startet das Zuordnen, die Notiz ist dann schon da
  await github(env, `${pfad}.txt`, {
    method: "PUT",
    body: JSON.stringify({
      message: `Notiz zum Beleg ${name}`,
      content: btoa(unescape(encodeURIComponent(`von: ${n.from?.first_name || ""}\nam: ${z.lesbar}\nnotiz: ${notiz}\n`))),
    }),
  });
  await github(env, pfad, {
    method: "PUT",
    body: JSON.stringify({ message: `Beleg per Telegram von ${n.from?.first_name || "?"}`, content: base64(bytes) }),
  });
  await senden(env, chat, `Beleg abgelegt (${Math.round(bytes.byteLength / 1024)} KB). Ich ordne ihn jetzt zu, ` +
    "das dauert etwa eine Minute." + (notiz ? "" : " Tipp: ein Satz dazu, wofür es war, hilft beim Zuordnen."));
}

async function eingang(env) {
  const liste = (await github(env, "eingang/belege")) || [];
  const belege = liste.filter((d) => d.type === "file" && !d.name.endsWith(".txt") && !d.name.startsWith("."));
  if (!belege.length) return "Der Eingang ist leer.";
  return `${belege.length} Belege warten auf Zuordnung:\n` + belege.slice(-15).map((d) => d.name).join("\n");
}

// --- Stand aus stand.json (wird bei jedem Push von einer GitHub Action mit buechli berechnet) ---

const chf = (x) => {
  const [g, r] = Math.abs(x).toFixed(2).split(".");
  return `${x < 0 ? "-" : ""}${g.replace(/\B(?=(\d{3})+(?!\d))/g, "'")}.${r}`;
};
const datum = (iso) => iso.split("-").reverse().join(".");

async function stand(env) {
  const d = await github(env, "stand.json");
  if (!d) throw new Error("stand.json fehlt noch im Repo");
  return JSON.parse(decodeURIComponent(escape(atob(d.content.replace(/\n/g, "")))));
}

const GESELLSCHAFTER = new Set(["2090", "2091", "1140", "2160"]);

function textSaldo(s) {
  const zeilen = [];
  for (const k of s.saldo) {
    if (!GESELLSCHAFTER.has(k.konto)) {
      zeilen.push(`${k.name}: CHF ${chf(k.betrag)}`);
    } else if (Math.abs(k.betrag) >= 0.005) {
      const wer = k.name.replace(/^Kred\.\s*/, "");
      zeilen.push(k.betrag > 0 ? `${wer} schuldet der Firma CHF ${chf(k.betrag)}`
                               : `Die Firma schuldet ${wer} CHF ${chf(-k.betrag)}`);
    }
  }
  return zeilen.join("\n") + `\n\nStand Buchhaltung, letzte Buchung ${datum(s.letzte_buchung)}`;
}

function textOffen(s) {
  if (!s.offen.length) return "Keine offenen Rechnungen.";
  const heute = new Date().toISOString().slice(0, 10);
  const zeilen = s.offen.map((o) => `${o.nummer} ${o.kunde}: CHF ${chf(o.offen)}, ` +
    (o.faellig < heute ? `überfällig seit ${datum(o.faellig)}` : `fällig ${datum(o.faellig)}`) +
    (o.mahnstufe ? `, ${o.mahnstufe}. Mahnung` : ""));
  const total = s.offen.reduce((a, o) => a + o.offen, 0);
  return zeilen.join("\n") + `\nTotal CHF ${chf(total)}`;
}

function textFehlt(s) {
  const o = s.ohne_beleg;
  if (!o.anzahl) return `${o.jahr}: Alle Buchungen haben einen Beleg.`;
  return `${o.jahr}: ${o.anzahl} Buchungen ohne Beleg. Die grössten:\n` +
    o.groesste.map((t) => `${datum(t.datum).slice(0, 6)} CHF ${chf(t.betrag)}  ${t.text}`).join("\n") +
    "\n\nSchick mir die Quittung als Foto, dann ordne ich sie zu.";
}

async function anRoutine(env, n, text) {
  const r = await fetch(env.ROUTINE_URL, {
    method: "POST",
    headers: {
      authorization: `Bearer ${env.ROUTINE_TOKEN}`,
      "anthropic-version": "2023-06-01",
      "anthropic-beta": "experimental-cc-routine-2026-04-01",
      "content-type": "application/json",
    },
    body: JSON.stringify({ text: JSON.stringify({ chat_id: n.chat.id, von: n.from?.first_name || "", frage: text }) }),
  });
  if (!r.ok) throw new Error(`Routine ${r.status}: ${await r.text()}`);
}

async function verarbeite(update, env) {
  const n = update.message;
  if (!n) return;
  const chat = n.chat.id;
  const text = (n.text || "").trim();
  const befehl = text.startsWith("/") ? text.split(/\s/)[0].split("@")[0].toLowerCase() : "";

  if (!erlaubt(env, chat)) {
    console.log(`Nicht freigeschalteter Chat ${chat} (${n.from?.first_name || "?"})`);
    if (befehl === "/start" || befehl === "/id") {
      await senden(env, chat, `Dieser Chat ist noch nicht freigeschaltet. Chat-ID: ${chat}`);
    }
    return;
  }
  try {
    if (n.photo || n.document) return await belegAblegen(env, n);
    if (befehl === "/start" || befehl === "/hilfe" || befehl === "/help") return await senden(env, chat, HILFE);
    if (befehl === "/id") return await senden(env, chat, `Chat-ID: ${chat}`);
    if (befehl === "/eingang") return await senden(env, chat, await eingang(env));
    if (befehl === "/saldo") return await senden(env, chat, textSaldo(await stand(env)));
    if (befehl === "/offen") return await senden(env, chat, textOffen(await stand(env)));
    if (befehl === "/fehlt") return await senden(env, chat, textFehlt(await stand(env)));
    if (befehl === "/leads") return await senden(env, chat, textLeads(await ladeLeads(env)));
    if (befehl === "/termine") return await senden(env, chat, textTermine(await ladeLeads(env)));
    if (befehl === "/morgen") return await senden(env, chat, textMorgen(await ladeLeads(env), await stand(env).catch(() => null)));
    if (!text) return;
    if (!env.ROUTINE_URL || !env.ROUTINE_TOKEN) {
      return await senden(env, chat, "Fragen in normaler Sprache kann ich noch nicht beantworten, " +
        "die Claude-Routine dafür ist noch nicht eingerichtet. Was schon geht: Belege schicken, " +
        "/saldo, /offen, /fehlt, /eingang, /leads, /termine.");
    }
    await senden(env, chat, "Moment, ich schaue in der Buchhaltung nach …");
    await anRoutine(env, n, text);
  } catch (e) {
    console.error(e.stack || e);
    await senden(env, chat, `Das hat nicht geklappt: ${String(e.message || e).slice(0, 200)}`);
  }
}
