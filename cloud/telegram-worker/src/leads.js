// Anfragen und Buchungen aus der Fillout-Datenbank hinter dem Website-Formular.
// Der «Driftcarts Lead-Assistent» (Claude-Routine, täglich 7:00) schreibt Antwortentwürfe in Gmail und setzt
// status_of_offer. Hier wird daraus abgeleitet, was Thomas noch tun muss.

const ABGESCHLOSSEN = new Set(["abgesagt", "declined", "abgelaufen", "done", "spam", "test"]);
const GEBUCHT = new Set(["gebucht", "bestätigt", "accepted"]);

const ZU_TUN = {
  "": "Neu. Der Lead-Assistent schreibt den Antwortentwurf beim nächsten Lauf (7:00).",
  just_came_in: "Neu. Der Lead-Assistent schreibt den Antwortentwurf beim nächsten Lauf (7:00).",
  draft_erstellt: "Antwortentwurf liegt in Gmail: prüfen und senden.",
  follow_up_gesendet: "Nachfass-Entwurf liegt in Gmail: prüfen und senden.",
  in_verhandlung: null, // Text steht in status_note
};

function istSpam(f) {
  const name = String(f.Name || "");
  const text = Object.values(f).map(String).join(" ");
  return name.length > 60 || /https?:\/\/|telegra\.ph|\$\d|cashout|withdrawal|payout/i.test(name) || text.includes("telegra.ph")
    || /notifications?'? via|no-?reply|mailer-daemon/i.test(name);
}

export async function ladeLeads(env) {
  const r = await fetch(`https://tables.fillout.com/api/v1/bases/${env.FILLOUT_BASE}/tables/${env.FILLOUT_TABLE}/records/list`, {
    method: "POST",
    headers: { authorization: `Bearer ${env.FILLOUT_API_KEY}`, "content-type": "application/json" },
    body: JSON.stringify({ limit: 200 }),
  });
  if (!r.ok) throw new Error(`Fillout ${r.status}`);
  const { records = [] } = await r.json();
  return records.filter((x) => !istSpam(x.fields || {})).map((x) => {
    const f = x.fields || {};
    const b = f["Was möchtest du buchen?"];
    return {
      id: x.id, erstellt: (x.createdTime || "").slice(0, 10), name: f.Name || "?", email: f.Email || "",
      telefon: f["Telefon Nummer (Handy)"] || "", datum: (f["Geplantes Datum des Events"] || "").slice(0, 10),
      personen: f["Geplante Anzahl an Teilnehmern"] || "", ort: f.Location || "",
      angebot: Array.isArray(b) ? b.join(", ") : b || "", status: f.status_of_offer || "", notiz: f.Status || "",
      umsatz: f.umsatz_chf || null, archiviert: !!f.Archived,
    };
  });
}

const heute = () => new Date().toLocaleDateString("sv-SE", { timeZone: "Europe/Zurich" });
const tage = (iso) => Math.round((Date.parse(iso) - Date.parse(heute())) / 86400000);
const kurz = (iso) => (iso ? iso.split("-").reverse().join(".") : "Datum offen");

function ortKurz(ort) {
  if (!ort) return "";
  if (/maag/i.test(ort)) return "Maag-Halle";
  if (/bei (uns|mir)|vor ort|zu uns/i.test(ort)) return "bei der Kundschaft vor Ort";
  return ort.length > 40 ? ort.slice(0, 38) + "…" : ort;
}

function zeile(l) {
  const teile = [kurz(l.datum), l.angebot, l.personen && `${l.personen} Pers.`, ortKurz(l.ort)].filter(Boolean);
  return `${l.name}: ${teile.join(", ")}`;
}

export function offene(leads) {
  return leads.filter((l) => !l.archiviert && !ABGESCHLOSSEN.has(l.status) && !GEBUCHT.has(l.status)
    && !(l.datum && l.datum < heute()));
}

export function aufgaben(leads) {
  return offene(leads).map((l) => {
    let was = l.status in ZU_TUN ? (ZU_TUN[l.status] ?? l.notiz) : null;
    const dringend = l.datum && tage(l.datum) <= 7;
    if (!was && dringend) {
      const t = tage(l.datum);
      was = `Event ${t === 0 ? "heute" : t === 1 ? "morgen" : `in ${t} Tagen`}, aber noch nicht bestätigt: anrufen oder absagen.`;
    }
    return { l, was, dringend };
  }).filter((a) => a.was).sort((a, b) => (b.dringend - a.dringend) || (a.l.datum || "9").localeCompare(b.l.datum || "9"));
}

export function textLeads(leads) {
  const off = offene(leads);
  if (!off.length) return "Keine offenen Anfragen.";
  const zuTun = aufgaben(leads);
  const warten = off.filter((l) => !zuTun.some((a) => a.l.id === l.id));
  const t = [];
  if (zuTun.length) {
    t.push(`Zu tun (${zuTun.length}):`);
    for (const a of zuTun) {
      t.push(`${a.dringend ? "‼️ " : "• "}${zeile(a.l)}\n   → ${a.was}${a.l.telefon ? `\n   ☎ ${a.l.telefon}` : ""}`);
    }
  }
  if (warten.length) {
    t.push(`\nWarten auf Antwort (${warten.length}):`);
    for (const l of warten) t.push(`• ${zeile(l)}${l.notiz ? ` (${l.notiz})` : ""}`);
  }
  return t.join("\n");
}

export function textTermine(leads, tageVoraus = 120) {
  const kommend = leads.filter((l) => !l.archiviert && l.datum && l.datum >= heute() && tage(l.datum) <= tageVoraus
    && !ABGESCHLOSSEN.has(l.status)).sort((a, b) => a.datum.localeCompare(b.datum));
  if (!kommend.length) return "Keine Termine in den nächsten Monaten.";
  return kommend.map((l) => {
    const art = GEBUCHT.has(l.status) ? "✅ gebucht" : "⏳ angefragt";
    const umsatz = l.umsatz ? `, CHF ${l.umsatz}` : "";
    return `${art} ${zeile(l)}${umsatz}`;
  }).join("\n") + "\n\n✅ = bestätigt, ⏳ = Anfrage offen";
}

// Erinnerung genau 7 Tage vorher und am Vortag. Sonst nichts (keine tägliche Nachricht).
export function erinnerungen(leads) {
  const relevant = leads.filter((l) => !l.archiviert && l.datum && !ABGESCHLOSSEN.has(l.status)
    && (tage(l.datum) === 7 || tage(l.datum) === 1));
  if (!relevant.length) return "";
  const t = relevant.sort((a, b) => a.datum.localeCompare(b.datum)).map((l) => {
    const wann = tage(l.datum) === 1 ? "Morgen" : "In einer Woche";
    const status = GEBUCHT.has(l.status) ? "✅ gebucht" : "⚠️ noch nicht bestätigt";
    return `📅 ${wann}: ${zeile(l)}\n   ${status}${l.telefon ? `, ☎ ${l.telefon}` : ""}`;
  });
  return "Erinnerung Driftcarts\n\n" + t.join("\n\n");
}

export function textMorgen(leads, stand) {
  const t = ["Guten Morgen! Driftcarts heute:"];
  const zuTun = aufgaben(leads);
  t.push(zuTun.length ? `\nZu tun (${zuTun.length}):\n` + zuTun.map((a) => `${a.dringend ? "‼️" : "•"} ${zeile(a.l)}\n   → ${a.was}`).join("\n")
    : "\nKeine Anfragen, die auf dich warten.");
  const bald = leads.filter((l) => !l.archiviert && l.datum && tage(l.datum) >= 0 && tage(l.datum) <= 14
    && GEBUCHT.has(l.status)).sort((a, b) => a.datum.localeCompare(b.datum));
  if (bald.length) t.push(`\nGebucht in den nächsten 14 Tagen:\n` + bald.map((l) => `✅ ${zeile(l)}`).join("\n"));
  if (stand) {
    const ueberfaellig = (stand.offen || []).filter((o) => o.faellig < heute());
    if (ueberfaellig.length) t.push(`\nÜberfällige Rechnungen: ${ueberfaellig.map((o) => `${o.nummer} ${o.kunde}`).join(", ")}`);
  }
  return t.join("\n");
}
