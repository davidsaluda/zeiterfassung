// Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
package de.zeiterfassung.app;

import android.app.Activity;
import android.content.ActivityNotFoundException;
import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;
import android.content.res.Configuration;
import android.content.res.TypedArray;
import android.content.res.AssetManager;
import android.database.Cursor;
import android.net.Uri;
import android.os.Bundle;
import android.os.LocaleList;
import android.os.SystemClock;
import android.provider.DocumentsContract;
import android.util.Log;
import android.Manifest;
import android.content.pm.PackageInfo;
import android.content.pm.PackageManager;
import android.webkit.CookieManager;
import android.webkit.PermissionRequest;
import android.webkit.RenderProcessGoneDetail;
import android.webkit.URLUtil;
import android.webkit.ValueCallback;
import android.webkit.WebBackForwardList;
import android.webkit.WebChromeClient;
import android.webkit.WebResourceRequest;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.view.Gravity;
import android.view.ViewGroup;
import android.widget.Button;
import android.widget.LinearLayout;
import android.widget.TextView;
import android.widget.Toast;

import com.chaquo.python.PyObject;
import com.chaquo.python.Python;
import com.chaquo.python.android.AndroidPlatform;

import java.io.File;
import java.io.FileNotFoundException;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import java.security.SecureRandom;
import java.util.concurrent.Callable;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.TimeUnit;
import java.util.Locale;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

/**
 * Hülle der Zeiterfassung: startet die Python-App als Dienst im eigenen Gerät (nur 127.0.0.1) und zeigt ihre Oberfläche in einem WebView.
 * Die Hülle öffnet keine Verbindung nach außen. Fremde Adressen lädt der WebView nicht.
 */
public class MainActivity extends Activity {
    private static final String TAG = "Zeiterfassung";
    /** Fremde Adressen nur zum Öffnen im Browser, nie im WebView: der Wiki-Link und „Issue auf GitHub melden“ der Hilfe (je gleich oder mit „/“ dahinter), „Quelltext auf GitHub“ und, bei zu alter WebView, deren Play-Store-Seite. */
    static final String WIKI = "https://github.com/davidsaluda/zeiterfassung-app/wiki";
    static final String ISSUES = "https://github.com/davidsaluda/zeiterfassung-app/issues";
    /** Öffentlicher Quelltext (Link „Quelltext auf GitHub“ unter „Über diese App“); nur genau diese Adresse, sie ist Präfix der anderen. */
    static final String QUELLTEXT = "https://github.com/davidsaluda/zeiterfassung";
    /** „Jetzt aktualisieren“ (Zu tun, Entscheidung des Entwicklers 06.12.2026): genau die APK des neuesten Release (update.DOWNLOAD); Download und Installation macht der Browser bzw. Android. */
    static final String APK = "https://github.com/davidsaluda/zeiterfassung-app/releases/latest/download/Zeiterfassung-Android.apk";
    /** Eine Sperre für den ganzen Prozess (nicht je Activity): Selbsttest und Start des Dienstes laufen nie gleichzeitig. */
    static final Object START_SPERRE = new Object();
    /** Älteste Hauptversion der WebView (Chromium), die Sprache und Stile der Oberfläche kann (round() ab 125, color-mix ab 111; gleiche Zahl wie CHROME_MIN in browserpruefung.js). */
    static final int WEBVIEW_MIN = 125;
    /** Paket der Android System WebView für den Play-Store-Link, wenn das Gerät seinen Anbieter nicht nennt (bis Android 7). */
    private static final String WEBVIEW_PAKET = "com.google.android.webview";
    private static final Pattern CHROME_VERSION = Pattern.compile("Chrome/(\\d+)");
    private static final int DATEI_WAEHLEN = 1, DATEI_SPEICHERN = 2, ORDNER_WAEHLEN = 3, KAMERA = 4, MELDUNGEN = 5, LOKALES_NETZ_ANFRAGE = 6;
    /** Recht für das eigene Netz (Gruppe „Geräte in der Nähe“): ab Android 17 nötig, sobald die App auf Stufe 37 zielt; darunter gibt es das Recht
     *  nicht, und Android erlaubt das eigene Netz mit INTERNET (developer.android.com, „Local network permission“). */
    static final String LOKALES_NETZ = "android.permission.ACCESS_LOCAL_NETWORK";
    static final int LOKALES_NETZ_AB = 37;
    private PermissionRequest kameraAnfrage;
    static final String EINSTELLUNGEN = "huelle", ORDNER = "ordner";
    /** Zuletzt von der Seite gemeldetes Thema (true = dunkel), damit Ladeseite und Fenstergrund beim nächsten Start nicht nach dem Gerät aufblitzen. */
    static final String THEMA_DUNKEL = "thema_dunkel";
    /** Merker: eine erste Ordnerwahl, die Python noch nicht bekommen hat. Übersteht ein Prozess-Ende während der Auswahl; dann bekäme starten
     *  den Ordner direkt, und ziel_setzen sähe keine neue Wahl (die Automatik bliebe aus). */
    static final String ORDNER_NEU = "ordner_neu";
    /** Kurzbefehle am App-Symbol (res/xml/shortcuts.xml), Knöpfe von Widget und Benachrichtigung: Action und die einzigen Werte des Extras „kurzbefehl“. */
    static final String KURZBEFEHL = "de.zeiterfassung.app.KURZBEFEHL", KURZBEFEHL_EXTRA = "kurzbefehl";
    static final String[] KURZBEFEHLE = {"kommen_ho", "kommen_dst", "gehen", "pause", "weiter"};
    /** Nicht exportierter Alias (Manifest) als einziges Ziel der Kurzbefehle und Widget-Knöpfe (Fund 1, 08.12.2026): Die Activity selbst ist für den Launcher
     *  exportiert, jede App könnte sie starten; ein Kurzbefehl zählt darum nur, wenn der Intent über diesen Alias kam. */
    static final String KURZBEFEHL_ZIEL = "de.zeiterfassung.app.Kurzbefehl";
    /** Schlüssel im gesicherten Zustand: Adresse der Datei, deren Speicherort gerade gewählt wird (Fund 7). */
    private static final String ZU_SPEICHERN = "zu_speichern", KURZBEFEHL_OFFEN = "kurzbefehl_offen", KURZBEFEHL_ZEIT = "kurzbefehl_zeit";
    /** Ein wartender Kurzbefehl gilt so lange nach dem Tipp (ms). Später bucht er nicht mehr: Er buchte sonst die Zeit der Rückkehr. */
    private static final long KURZBEFEHL_FRIST_MS = 120_000;
    private static final String SPEICHER_NAME = "Zeiterfassung";     // Name im Speichern-Dialog, wenn die Seite keinen vorschlägt
    /** So lange wartet ein Speichern nach Neuaufbau oder Prozesstod auf den Start des Dienstes (Sekunden); danach „nicht gespeichert“. */
    private static final long SPEICHERN_WARTEN_S = 60;
    /** Textzoom des WebView in Prozent: fontScale 1,0 entspricht 100. */
    private static final int PROZENT = 100;

    private WebView web;
    private String eigeneAdresse = "";
    private volatile String geladeneAdresse = "";      // Hauptseite des WebView (onPageStarted); die Brücke läuft in einem eigenen Faden, getUrl() ginge nur im UI-Faden
    private ValueCallback<Uri[]> dateiwahl;
    private String zuSpeichern;
    private String zugang = "";                        // Geheimnis dieses Starts: ohne es antwortet der Dienst nicht (Schutz vor anderen Apps im Gerät)
    private final CountDownLatch dienstBereit = new CountDownLatch(1);   // offen, bis zugang gesetzt ist (Speichern nach einem Neuaufbau wartet darauf)
    private volatile PyObject start;                    // erst gesetzt, wenn der Dienst läuft; bis dahin übernimmt der Start-Faden die Ordnerwahl
    private String kurzbefehlOffen;                     // wartet auf die geladene Seite; immer eine Konstante aus KURZBEFEHLE
    private long kurzbefehlZeit;                        // Zeitpunkt des Tipps (Wanduhr, übersteht Prozessende und Neustart)
    private boolean seiteGeladen;
    private boolean seiteGemeldet;                     // „Seite geladen“ steht nur einmal im Log
    private boolean verlaufGeleert;                    // die Ladeseite fällt einmal aus dem Verlauf, beim ersten Eintrag der eigenen Seite
    /** Zwei Abstürze des Renderers binnen dieser Zeit gelten als Schleife: dann Meldung statt erneutem Neuaufbau (ms). */
    static final long RENDERER_SCHLEIFE_MS = 60_000;
    private static long letzterRendererAbsturz = -RENDERER_SCHLEIFE_MS;   // statisch: recreate() baut eine neue Activity
    private static boolean meldungGefragt;             // höchstens einmal je Prozess fragen (auch eine zweite Activity, etwa aus einem Kurzbefehl, fragt nicht noch einmal)
    private Boolean seitenDunkel;                      // Thema der Seite (themaMelden), null bis zur ersten Meldung
    /** Grundfarbe der Seite hell und dunkel, wie fenster_grund (values, values-night) und GRUND_HELL/GRUND_DUNKEL in darstellung.js. */
    static final int GRUND_HELL = 0xFFF2F3F7, GRUND_DUNKEL = 0xFF050608;
    private volatile int randOben, randUnten;          // Ränder der Leisten in CSS-Pixeln (ab Android 15), für jede neu geladene Seite; die Brücke liest sie in ihrem Faden
    private int fensterNacht;                          // Nachtmaske (uiMode), für die die Fensterwerte zuletzt galten
    private Object zurueck;                            // ab Android 13: OnBackInvokedCallback, nur angemeldet, solange der WebView zurück kann (sonst null)
    /** Feste Ladeseite bis zur Bereitschaft des Dienstes; das erste %s ist das Farbschema (farbschema), das zweite nur der Text aus strings.xml. */
    private static final String LADESEITE = "<!doctype html><meta name=\"color-scheme\" content=\"%s\">"
            + "<meta name=\"viewport\" content=\"width=device-width\"><body style=\"font:16px sans-serif;display:grid;place-items:center;height:90vh\">%s";

    /** Baut den WebView und zeigt sofort die Ladeseite. Der Start-Faden packt die Oberfläche aus (nur nach einer Installation), startet Python
     *  (Dienst nur auf 127.0.0.1) und lädt die Seite erst, wenn das Zugangs-Cookie gesetzt ist.
     *  Das Geheimnis ist je Start zufällig (32 Byte); das Cookie ist HttpOnly und SameSite=Strict. Mit dem Extra „selbsttest“ läuft auch der Selbsttest, aber nur, solange der Dienst noch nicht läuft, und nie gleichzeitig mit einem Start (START_SPERRE).
     *  Ein Kurzbefehl zählt nur beim ersten Aufbau: Neuaufbau (zustand gesetzt) und Start aus den Letzten Apps brächten denselben Intent noch einmal. */
    @Override
    protected void onCreate(Bundle zustand) {
        super.onCreate(zustand);
        if (zustand != null) {
            zuSpeichern = zustand.getString(ZU_SPEICHERN);      // der Speichern-Dialog war offen, als Android die Activity neu aufbaute
            kurzbefehlOffen = festerKurzbefehl(zustand.getString(KURZBEFEHL_OFFEN));    // ein noch wartender Kurzbefehl (etwa nach „Erneut versuchen“) geht nicht verloren
            kurzbefehlZeit = zustand.getLong(KURZBEFEHL_ZEIT);
        }
        fensterNacht = getResources().getConfiguration().uiMode & Configuration.UI_MODE_NIGHT_MASK;
        deutschEinstellen();
        if (webViewZuAlt()) {                              // die Oberfläche liefe dort nicht (leere Seite): Meldung statt Start des Dienstes
            webViewMeldung();
            return;
        }
        try {
            web = new WebView(this);
        } catch (RuntimeException keineWebView) {          // WebView deaktiviert oder gerade in Aktualisierung: Meldung statt Absturz
            webViewMeldung();
            return;
        }
        setContentView(mitRand(web));
        einrichten();
        Update.anzeigen(this);
        Boolean gemerkt = gemerktesThema();
        if (gemerkt != null) {                             // die Wahl in der App gilt schon vor der ersten Meldung der Seite
            seitenDunkel = gemerkt;
            leistenNachThema(gemerkt);
        }
        web.loadDataWithBaseURL(null, String.format(LADESEITE, farbschema(gemerkt), getString(R.string.startet)), "text/html", "UTF-8", null);
        if (zustand == null) {
            kurzbefehlMerken(getIntent());
        }
        final boolean selbsttest = selbsttestGewuenscht(getIntent());
        // Ab Android 12 beendet das Update die App sofort: nicht, wenn ein Kurzbefehl wartet (Kommen, Gehen gingen verloren), nicht beim Neuaufbau, nicht im Selbsttest
        final boolean updateJetzt = zustand == null && kurzbefehlOffen == null && !selbsttest;
        new Thread(() -> {
            try {
                File web_ordner = new File(getFilesDir(), "web");
                SharedPreferences einstellungen = getSharedPreferences(EINSTELLUNGEN, MODE_PRIVATE);
                String ordner = einstellungen.getString(ORDNER, "");
                final Context app = getApplicationContext();
                byte[] zufall = new byte[32];
                new SecureRandom().nextBytes(zufall);
                StringBuilder neu = new StringBuilder();
                for (byte b : zufall) {
                    neu.append(String.format("%02x", b));
                }
                int port;
                final PyObject modul;
                // Der Selbsttest setzt die Regeln im Speicher am Ende auf die eingebauten zurück: nie neben einem laufenden Dienst und nie, während
                // eine zweite Activity (MULTIPLE_TASK, Neuaufbau) den Dienst startet; sonst gingen die eigenen Regeln beim nächsten Speichern verloren
                synchronized (START_SPERRE) {
                    long t0 = SystemClock.elapsedRealtime();
                    oberflaecheBereitstellen(web_ordner);
                    long t1 = SystemClock.elapsedRealtime();
                    if (!Python.isStarted()) {
                        Python.start(new AndroidPlatform(app));
                    }
                    if (BuildConfig.DEBUG) {   // Messwert nur für die Entwicklung, nicht im Log der Release-App
                        Log.i(TAG, "Start: Oberfläche " + (t1 - t0) + " ms, Python " + (SystemClock.elapsedRealtime() - t1) + " ms");
                    }
                    modul = Python.getInstance().getModule("handy_start");
                    // Der Aufruf lebt so lange wie der Prozess: Er hält nur den Anwendungskontext und das Modul fest, nie die Activity.
                    Callable<Boolean> uebertragen = () -> Wolke.uebertragen(app, modul.callAttr("geraet").toString());
                    if (selbsttest && modul.callAttr("zugang").toString().isEmpty()) {
                        Log.i(TAG, "Selbsttest: " + modul.callAttr("selbsttest").toString());
                    } else if (selbsttest) {
                        Log.i(TAG, "Selbsttest übersprungen: App läuft schon");
                    }
                    port = modul.callAttr("starten", new File(getFilesDir(), "daten").getPath(), web_ordner.getPath(),
                            ordner.isEmpty() ? "" : Wolke.uebergabe(this).getPath(), Wolke.art(ordner), uebertragen, "android", neu.toString(), android.os.Build.VERSION.SDK_INT).toInt();
                }
                start = modul;
                // Lief der Dienst schon, hat starten den Ordner übergangen; eine Ordnerwahl vor start = modul hat die Activity nur gemerkt
                String gewaehlt = einstellungen.getString(ORDNER, "");
                modul.callAttr("ziel_setzen", gewaehlt.isEmpty() ? "" : Wolke.uebergabe(this).getPath(), Wolke.art(gewaehlt), einstellungen.getBoolean(ORDNER_NEU, false));
                einstellungen.edit().remove(ORDNER_NEU).apply();
                zugang = modul.callAttr("zugang").toString();          // läuft der Dienst schon, gilt sein Geheimnis weiter
                eigeneAdresse = "http://127.0.0.1:" + port + "/";
                dienstBereit.countDown();                              // erst nach Geheimnis und Adresse: speichern prüft beide nach dem Warten
                Log.i(TAG, "Dienst bereit auf Port " + port);
                runOnUiThread(() -> CookieManager.getInstance().setCookie(eigeneAdresse, "ho_zugang=" + zugang + "; Path=/; HttpOnly; SameSite=Strict",
                        gesetzt -> {
                            if (web != null) {
                                web.loadUrl(eigeneAdresse);
                            }
                        }));
                if (updateJetzt) {
                    updateBeimStart(modul);
                }
            } catch (Exception e) {
                Log.e(TAG, "Start fehlgeschlagen", e);
                runOnUiThread(() -> startFehlerZeigen());
            }
        }, "start").start();
    }

    /** Stellt den Prozess auf Deutsch, bevor der erste WebView entsteht: Er übernimmt das Gebietsschema beim Start, und Datumsfelder
     *  (input type=date) zeigen es (sonst auf englischen Geräten MM/TT/JJJJ). Die App ist nur deutsch, Texte der Hülle ändern sich nicht. */
    private static void deutschEinstellen() {
        Locale.setDefault(Locale.GERMANY);
        LocaleList.setDefault(new LocaleList(Locale.GERMANY));
    }

    /** Ist die WebView des Geräts älter als WEBVIEW_MIN? Ab Android 8 aus dem Paket ihres Anbieters, sonst aus ihrer Kennung („Chrome/NN“).
     *  Eine unlesbare Version gilt als passend: lieber die Seite versuchen (dort meldet browserpruefung.js) als die App sperren. */
    private boolean webViewZuAlt() {
        try {
            PackageInfo paket = android.os.Build.VERSION.SDK_INT >= 26 ? WebView.getCurrentWebViewPackage() : null;
            String version = paket != null && paket.versionName != null ? paket.versionName : "";
            if (version.isEmpty()) {
                Matcher m = CHROME_VERSION.matcher(WebSettings.getDefaultUserAgent(this));
                version = m.find() ? m.group(1) : "";
            }
            return !version.isEmpty() && Integer.parseInt(version.split("\\.")[0]) < WEBVIEW_MIN;
        } catch (RuntimeException e) {                    // keine WebView installiert oder Version unlesbar
            return false;
        }
    }

    /** Zeigt statt der Oberfläche die feste Meldung „WebView zu alt“ mit einem Knopf zur Play-Store-Seite ihres Anbieters (nur Texte aus strings.xml). */
    private void webViewMeldung() {
        PackageInfo anbieter = android.os.Build.VERSION.SDK_INT >= 26 ? WebView.getCurrentWebViewPackage() : null;
        String paket = anbieter != null ? anbieter.packageName : WEBVIEW_PAKET;
        meldungZeigen(R.string.webview_alt, R.string.webview_aktualisieren, v -> webViewAktualisieren(paket));
    }

    /** Fund 3: Der Dienst startete nicht (Datenbank gesperrt oder kaputt, Speicher voll). Statt der endlosen Ladeseite eine feste Meldung (nur Text aus
     *  strings.xml, ohne Details; der Fehler steht im Log) mit „Erneut versuchen“, das die Activity neu aufbaut und den Start wiederholt. */
    private void startFehlerZeigen() {
        if (isDestroyed()) {
            return;
        }
        if (web != null) {
            web.destroy();
            web = null;
        }
        zurueckAktualisieren();                           // eine noch angemeldete Zurück-Geste fände sonst keinen WebView mehr
        meldungZeigen(R.string.start_fehler, R.string.erneut_versuchen, v -> recreate());
    }

    /** Zeigt statt des WebViews eine native Seite mit dem Text text und einem Knopf knopf (beides Kennungen aus strings.xml), der aktion ausführt. */
    private void meldungZeigen(int textId, int knopfId, android.view.View.OnClickListener aktion) {
        int rand = (int) (24 * getResources().getDisplayMetrics().density);
        TextView text = new TextView(this);
        text.setText(textId);
        text.setTextSize(18);
        Button knopf = new Button(this);
        knopf.setText(knopfId);
        knopf.setOnClickListener(aktion);
        LinearLayout seite = new LinearLayout(this);
        seite.setOrientation(LinearLayout.VERTICAL);
        seite.setGravity(Gravity.CENTER);
        seite.setPadding(rand, rand, rand, rand);
        seite.addView(text);
        seite.addView(knopf);
        setContentView(mitRand(seite));
    }

    /** Öffnet die Seite von paket im Play Store, ohne Play Store im Browser (beides nur als Intent, die App selbst lädt nichts). */
    private void webViewAktualisieren(String paket) {
        try {
            startActivity(new Intent(Intent.ACTION_VIEW, Uri.parse("market://details?id=" + paket)));
        } catch (ActivityNotFoundException ohneStore) {
            try {
                startActivity(new Intent(Intent.ACTION_VIEW, Uri.parse("https://play.google.com/store/apps/details?id=" + paket)));
            } catch (ActivityNotFoundException ohneBrowser) {
                Toast.makeText(this, R.string.webview_alt, Toast.LENGTH_LONG).show();
            }
        }
    }

    /** Liest das Extra „selbsttest“ (adb, siehe mobil/README). Die Activity ist exportiert: Jede App könnte damit das Update beim Start unterdrücken,
     *  darum gilt es nur in Debug- und Prüfbauten (BuildConfig.PRUEFBAU, Härtung S4); ein kaputtes Paket einer fremden App gilt als „kein Selbsttest“,
     *  statt den Start abzubrechen. Rückgabe: true nur bei gesetztem Extra in einem Debug- oder Prüfbau. */
    private static boolean selbsttestGewuenscht(Intent i) {
        if (!(BuildConfig.DEBUG || BuildConfig.PRUEFBAU)) {
            return false;
        }
        try {
            return i != null && i.getBooleanExtra("selbsttest", false);
        } catch (RuntimeException e) {                    // kaputtes Paket einer fremden App
            return false;
        }
    }

    /** Stellt den WebView ein: kein Dateizugriff, nur die eigene Adresse, nur Kamera für die eigene Seite, Downloads über die Dateiauswahl des Geräts. */
    private void einrichten() {
        WebSettings s = web.getSettings();
        s.setJavaScriptEnabled(true);
        s.setDomStorageEnabled(true);                 // Darstellung (Design, Farbe) merkt sich die Oberfläche im Gerät
        s.setAllowFileAccess(false);
        s.setAllowContentAccess(false);
        s.setGeolocationEnabled(false);
        s.setSupportMultipleWindows(false);
        web.setWebViewClient(new WebViewClient() {
            /** Lässt nur die eigene Adresse laden; zeiterfassung://ordner öffnet die Ordnerauswahl, das Wiki (WIKI), die Issues (ISSUES), genau das Quelltext-Repo (QUELLTEXT) und genau die APK (APK) der Browser.
             *  Alles andere bleibt blockiert.
             *  Vor der eigenen Seite (Ladeseite, eigeneAdresse leer) geht nichts: startsWith("") wäre immer wahr. */
            @Override
            public boolean shouldOverrideUrlLoading(WebView v, WebResourceRequest anfrage) {
                if (eigeneAdresse.isEmpty()) {
                    return true;
                }
                Uri u = anfrage.getUrl();
                if ("zeiterfassung".equals(u.getScheme()) && "ordner".equals(u.getHost())) {
                    ordnerWaehlen();
                    return true;
                }
                String a = u.toString();
                if (a.equals(WIKI) || a.startsWith(WIKI + "/") || a.equals(ISSUES) || a.startsWith(ISSUES + "/") || a.equals(QUELLTEXT) || a.equals(APK)) {
                    imBrowserOeffnen(u);
                    return true;
                }
                return !a.startsWith(eigeneAdresse);                  // nur die eigene App, nichts Fremdes
            }

            /** Merkt, dass eine neue Seite lädt; ein Kurzbefehl wartet dann auf ihr Ende. */
            @Override
            public void onPageStarted(WebView v, String adresse, android.graphics.Bitmap bild) {
                geladeneAdresse = adresse == null ? "" : adresse;
                seiteGeladen = false;
            }

            /** Gibt einen wartenden Kurzbefehl weiter, sobald die eigene Seite geladen ist (vorher ist eigeneAdresse leer). */
            @Override
            public void onPageFinished(WebView v, String adresse) {
                seiteGeladen = !eigeneAdresse.isEmpty() && adresse.startsWith(eigeneAdresse);
                if (seiteGeladen && !seiteGemeldet) {
                    Log.i(TAG, "Seite geladen");
                    seiteGemeldet = true;
                }
                randAnSeite();                          // jede geladene Seite beginnt ohne die Variablen
                kurzbefehlAusfuehren();
            }

            /** Jeder neue Eintrag im Verlauf (auch Wechsel der Ansicht in der Seite) entscheidet neu, wer die Zurück-Geste bekommt.
             *  Der erste Eintrag der eigenen Seite löscht die Ladeseite davor, bevor ein Skript der Seite pushState aufrufen kann. Früher geschah das
             *  in onPageFinished, also erst nach dem Laden: Ein schon geöffnetes Menü verlor dabei die Seite darunter, Zurück schloss die App (Fund 17.12.2026). */
            @Override
            public void doUpdateVisitedHistory(WebView v, String adresse, boolean neuLaden) {
                if (!verlaufGeleert && !eigeneAdresse.isEmpty() && adresse.startsWith(eigeneAdresse)) {
                    v.clearHistory();
                    verlaufGeleert = true;
                }
                zurueckAktualisieren();
            }

            /** Fund 9: Das System hat den Renderer beendet (Speicherdruck, Absturz). Ohne diese Methode beendet Android den ganzen Prozess samt Dienst.
             *  Den toten WebView nur noch entfernen und freigeben, dann die Activity neu aufbauen (der Dienst läuft weiter, die Seite lädt neu).
             *  Stürzt er binnen RENDERER_SCHLEIFE_MS erneut ab, kommt die Meldung mit „Erneut versuchen“ statt endloser Neuaufbauten. */
            @Override
            public boolean onRenderProcessGone(WebView v, RenderProcessGoneDetail grund) {
                long jetzt = SystemClock.elapsedRealtime();
                boolean schleife = grund.didCrash() && jetzt - letzterRendererAbsturz < RENDERER_SCHLEIFE_MS;
                if (grund.didCrash()) {
                    letzterRendererAbsturz = jetzt;
                }
                Log.w(TAG, schleife ? "Renderer wieder abgestürzt" : "Renderer beendet, Seite wird neu aufgebaut");
                seiteGeladen = false;
                if (v.getParent() instanceof ViewGroup) {
                    ((ViewGroup) v.getParent()).removeView(v);
                }
                v.destroy();
                if (v == web) {
                    web = null;
                }
                if (schleife) {
                    startFehlerZeigen();
                } else {
                    recreate();
                }
                return true;
            }
        });
        web.addJavascriptInterface(new Object() {                 // QR-Code beim Koppeln: Die Oberfläche reicht ein Graustufenbild der Kamera herein, zurück kommt der Text
            /** Liest einen QR-Code aus einem Graustufenbild und gibt seinen Text zurück (leer, wenn keiner erkannt wird oder das Bild nicht passt). */
            @android.webkit.JavascriptInterface
            public String qrLesen(int breite, int hoehe, String grauBase64) {
                if (!eigeneSeite()) {
                    return "";
                }
                try {
                    byte[] grau = android.util.Base64.decode(grauBase64, android.util.Base64.DEFAULT);
                    if (breite <= 0 || hoehe <= 0 || breite * (long) hoehe > 1_000_000 || grau.length != breite * hoehe) {
                        return "";
                    }
                    com.google.zxing.LuminanceSource quelle = new com.google.zxing.PlanarYUVLuminanceSource(grau, breite, hoehe, 0, 0, breite, hoehe, false);
                    return new com.google.zxing.qrcode.QRCodeReader().decode(new com.google.zxing.BinaryBitmap(new com.google.zxing.common.HybridBinarizer(quelle))).getText();
                } catch (Exception | Error e) {                   // kein Code im Bild
                    return "";
                }
            }

            /** Stand der Stempeluhr für Widget und Benachrichtigung, nur Zahlen in ms seit 1970 (0 = keiner): beginn der laufenden Uhr, art "ho" oder "dst",
             *  pause = Beginn der Pause von heute, soll = Zeitpunkt „Soll erreicht“; meldung = Schalter der Benachrichtigung. Prüfen, Runden und Schreiben nur bei
             *  Änderung macht Widget.uhrSetzen; Text aus der Seite gelangt nie ins Widget. Läuft die Uhr mit Schalter an, fragt die App (einmal je Prozess)
             *  nach dem Recht für Benachrichtigungen, wie für die Erinnerung. */
            @android.webkit.JavascriptInterface
            public void uhrMelden(long beginn, String art, long pause, long soll, boolean meldung) {
                if (!eigeneSeite()) {
                    return;
                }
                Widget.uhrSetzen(getApplicationContext(), beginn, art, pause, soll, meldung);
                if (beginn > 0 && meldung) {
                    runOnUiThread(() -> meldungErlaubnisFragen());
                }
            }

            /** Die Wanduhr, in der die Seite die Uhr zeigt (Versatz zur Weltzeit in Minuten), wenn sie von der Zone des Geräts abweicht (fest = true); sonst
             *  gilt die Zone des Geräts. Meldung, Widget und Erinnerung zeigen damit dieselbe Uhrzeit wie die App. Die Seite meldet es vor jedem uhrMelden. */
            @android.webkit.JavascriptInterface
            public void uhrZone(boolean fest, int minuten) {
                if (!eigeneSeite()) {
                    return;
                }
                Widget.zoneSetzen(getApplicationContext(), fest, minuten);
            }

            /** Tagessoll und Ist von heute für die Fußzeile des Widgets (Minuten, die Seite hat gerechnet): soll 0 = freier Tag, -1 = unbekannt; ist -1 = mit laufender
             *  Uhr oder unbekannt. Nur von der eigenen Seite; Widget.tagSetzen prüft die Grenzen. */
            @android.webkit.JavascriptInterface
            public void tagMelden(long soll, long ist) {
                if (eigeneSeite()) {
                    Widget.tagSetzen(getApplicationContext(), soll, ist);
                }
            }

            /** Hinweis, dass der Sync eine Uhr eines anderen Geräts übernommen hat (einmal je Uhr, die Seite entscheidet wann). Uhrzeit und Name
             *  prüft Uhrmeldung.fremd selbst; ohne Schalter oder Recht kommt nichts. */
            @android.webkit.JavascriptInterface
            public void uhrFremdMelden(String seit, String name) {
                if (!eigeneSeite()) {
                    return;
                }
                Uhrmeldung.fremd(getApplicationContext(), seit, name);
            }

            /** true, wenn die App das eigene Netz erreichen darf (bis Android 16 immer, ab Android 17 nur mit erteiltem Recht). */
            @android.webkit.JavascriptInterface
            public boolean lokalesNetzFrei() {
                return eigeneSeite() && MainActivity.this.lokalesNetzFrei();
            }

            /** Fragt nach dem Recht für das eigene Netz; die Antwort kommt als lokalesNetzAntwort(true|false) in die Seite. */
            @android.webkit.JavascriptInterface
            public void lokalesNetzFragen() {
                if (eigeneSeite()) {
                    runOnUiThread(() -> MainActivity.this.lokalesNetzFragen());
                }
            }

            /** Öffnet die Einstellungen dieser App (Berechtigungen), weil Android nach wiederholtem Ablehnen nicht mehr selbst fragt. */
            @android.webkit.JavascriptInterface
            public void einstellungenOeffnen() {
                if (eigeneSeite()) {
                    runOnUiThread(() -> MainActivity.this.einstellungenOeffnen());
                }
            }

            /** Selbst-Update: übergibt das geprüfte Paket an Android (Pfad nur aus Python, die Seite reicht keinen herein). Ohne Paket oder ohne Erlaubnis
             *  meldet es gleich updateAntwort(false). Erst, wenn der Dienst läuft (eigeneSeite). */
            @android.webkit.JavascriptInterface
            public void updateInstallieren() {
                if (!eigeneSeite()) {
                    return;
                }
                PyObject modul = start;
                Context app = getApplicationContext();
                new Thread(() -> {
                    boolean uebergeben = false;
                    try {
                        uebergeben = Update.installieren(app, modul.callAttr("update_pfad", false).toString());
                    } catch (RuntimeException e) {
                        Log.w(TAG, "Update nicht gestartet: " + e.getClass().getSimpleName());
                    }
                    if (!uebergeben) {
                        updateGemeldet(false);
                    }
                }, "update").start();
            }

            /** true, wenn die App Updates installieren darf („Unbekannte Apps installieren“); sonst zeigt die Seite den Hinweis mit dem Weg dorthin. */
            @android.webkit.JavascriptInterface
            public boolean updateErlaubt() {
                return eigeneSeite() && Update.erlaubt(getApplicationContext());
            }

            /** Öffnet die Einstellung „Unbekannte Apps installieren“ für diese App. */
            @android.webkit.JavascriptInterface
            public void updateErlaubnisOeffnen() {
                if (eigeneSeite()) {
                    runOnUiThread(() -> Update.erlaubnisOeffnen(MainActivity.this));
                }
            }

            /** Zeitpunkt der Benachrichtigung „Gehen vergessen?“ (ms seit 1970, 0 = keine); Planen und Prüfen macht Erinnerung.planen.
             *  Erst wenn eine Erinnerung ansteht, fragt die App nach dem Recht für Benachrichtigungen (Android 13+). */
            @android.webkit.JavascriptInterface
            public void erinnerungMelden(long zeitpunkt) {
                if (!eigeneSeite()) {
                    return;
                }
                Erinnerung.planen(getApplicationContext(), zeitpunkt);
                if (zeitpunkt > 0) {
                    runOnUiThread(() -> meldungErlaubnisFragen());
                }
            }

            /** Fehlt der App das Recht „Alarme und Erinnerungen“ (ab Android 12)? Nur ein Wahrheitswert; die Seite zeigt dann den Hinweis zur Erinnerung. */
            @android.webkit.JavascriptInterface
            public boolean alarmRechtFehlt() {
                return eigeneSeite() && Erinnerung.genauFehlt(getApplicationContext());
            }

            /** Öffnet die Systemseite „Alarme und Erinnerungen“ der eigenen App (nur auf Tipp auf den Knopf, nie von selbst). */
            @android.webkit.JavascriptInterface
            public void alarmRechtOeffnen() {
                if (eigeneSeite()) {
                    runOnUiThread(() -> MainActivity.this.alarmRechtOeffnen());
                }
            }

            /** Thema, das die Seite gerade zeigt („hell“ oder „dunkel“, auch bei „Automatisch“ der angewendete Wert); jeder andere Text wird übergangen.
             *  Ab Android 15 liegt die Seite hinter den Leisten, deren Symbole und der Fenstergrund folgen darum der Wahl in der App (leistenNachThema). */
            @android.webkit.JavascriptInterface
            public void themaMelden(String thema) {
                if (!eigeneSeite() || !("dunkel".equals(thema) || "hell".equals(thema))) {
                    return;
                }
                boolean dunkel = "dunkel".equals(thema);
                runOnUiThread(() -> {
                    if (Boolean.valueOf(dunkel).equals(seitenDunkel)) {
                        return;                             // darstellung() läuft oft, das Fenster nur bei einem Wechsel anfassen
                    }
                    seitenDunkel = dunkel;
                    leistenNachThema(dunkel);
                    getSharedPreferences(EINSTELLUNGEN, MODE_PRIVATE).edit().putBoolean(THEMA_DUNKEL, dunkel).apply();
                });
            }

            /** Ränder der Leisten in CSS-Pixeln als „oben,unten“ (nur ganze Zahlen), damit die Seite sie vor dem ersten Zeichnen setzt (browserpruefung.js);
             *  leer, solange die eigene Seite nicht geladen ist oder vor Android 15. Später hält randAnSeite die Werte aktuell. */
            @android.webkit.JavascriptInterface
            public String rand() {
                if (!eigeneSeite() || android.os.Build.VERSION.SDK_INT < 35) {
                    return "";
                }
                return randOben + "," + randUnten;
            }
        }, "ZeiterfassungHuelle");
        web.setWebChromeClient(new WebChromeClient() {
            /** Erlaubt nur der eigenen Seite die Kamera, fragt bei Bedarf nach der Berechtigung; alles andere wird abgelehnt. */
            @Override
            public void onPermissionRequest(PermissionRequest anfrage) {      // nur die eigene Oberfläche, nur die Kamera (QR-Code beim Koppeln)
                boolean kamera = java.util.Arrays.asList(anfrage.getResources()).contains(PermissionRequest.RESOURCE_VIDEO_CAPTURE);
                if (!kamera || !(anfrage.getOrigin().toString().replaceAll("/$", "") + "/").equals(eigeneAdresse)) {
                    kameraAntworten(anfrage, false);
                } else if (checkSelfPermission(Manifest.permission.CAMERA) == PackageManager.PERMISSION_GRANTED) {
                    kameraAntworten(anfrage, true);
                } else {
                    if (kameraAnfrage != null) kameraAntworten(kameraAnfrage, false);   // eine noch offene Anfrage nicht unbeantwortet lassen
                    kameraAnfrage = anfrage;
                    requestPermissions(new String[]{Manifest.permission.CAMERA}, KAMERA);
                }
            }

            /** Der WebView hat die offene Anfrage selbst beendet (Seite neu geladen, Kamera-Strom abgebrochen): sie darf nicht mehr beantwortet werden. */
            @Override
            public void onPermissionRequestCanceled(PermissionRequest anfrage) {
                if (kameraAnfrage == anfrage) kameraAnfrage = null;
            }

            /** Öffnet die Dateiauswahl des Geräts: zum Öffnen (zum Beispiel „Wiederherstellen“) den Öffnen-Dialog, zum Speichern (showSaveFilePicker)
             *  den Speichern-Dialog mit Namensfeld. Abnahme 16.12.2026: Der Speichermodus bekam den Öffnen-Dialog, und der WebView überschrieb die dort
             *  gewählte Datei (etwa eine Sicherung .db). Jeder andere Modus (Ordner, künftige) bekommt nichts. */
            @Override
            public boolean onShowFileChooser(WebView v, ValueCallback<Uri[]> antwort, FileChooserParams p) {
                if (dateiwahl != null) {
                    dateiwahl.onReceiveValue(null);
                }
                int modus = p.getMode();
                Intent wahl;
                if (modus == FileChooserParams.MODE_SAVE) {
                    wahl = new Intent(Intent.ACTION_CREATE_DOCUMENT).addCategory(Intent.CATEGORY_OPENABLE)
                            .setType(speicherTyp(p)).putExtra(Intent.EXTRA_TITLE, speicherName(p));
                } else if (modus == FileChooserParams.MODE_OPEN || modus == FileChooserParams.MODE_OPEN_MULTIPLE) {
                    wahl = new Intent(Intent.ACTION_OPEN_DOCUMENT).addCategory(Intent.CATEGORY_OPENABLE).setType("*/*");
                } else {
                    dateiwahl = null;
                    antwort.onReceiveValue(null);
                    return true;
                }
                dateiwahl = antwort;
                if (!auswahlStarten(wahl, DATEI_WAEHLEN)) {
                    dateiwahl = null;
                    antwort.onReceiveValue(null);
                }
                return true;
            }
        });
        web.setDownloadListener((adresse, agent, inhaltsangabe, typ, laenge) -> {
            if (eigeneAdresse.isEmpty() || !adresse.startsWith(eigeneAdresse)) {
                return;
            }
            if (adresse.endsWith("?ansehen=1") && typ != null && typ.startsWith("text/calendar")) {     // „In Kalender übernehmen“: an die Kalender-App, nicht speichern
                new Thread(() -> kalenderOeffnen(adresse), "kalender").start();
                return;
            }
            zuSpeichern = adresse;
            Intent ziel = new Intent(Intent.ACTION_CREATE_DOCUMENT).addCategory(Intent.CATEGORY_OPENABLE)
                    .setType(typ == null || typ.isEmpty() ? "application/octet-stream" : typ)
                    .putExtra(Intent.EXTRA_TITLE, URLUtil.guessFileName(adresse, inhaltsangabe, typ));
            if (!auswahlStarten(ziel, DATEI_SPEICHERN)) {
                zuSpeichern = null;
            }
        });
    }

    /** MIME-Typ für den Speichern-Dialog: der erste vollständige Typ aus den erlaubten Typen der Seite (etwa „application/pdf“), sonst neutral. */
    private static String speicherTyp(WebChromeClient.FileChooserParams p) {
        for (String typ : p.getAcceptTypes() == null ? new String[0] : p.getAcceptTypes()) {
            if (typ != null && typ.contains("/") && !typ.contains("*")) {
                return typ;
            }
        }
        return "application/octet-stream";
    }

    /** Vorgeschlagener Dateiname der Seite, ohne Vorschlag ein fester Name (die Person ändert ihn im Dialog). */
    private static String speicherName(WebChromeClient.FileChooserParams p) {
        String name = p.getFilenameHint();
        return name == null || name.isEmpty() ? SPEICHER_NAME : name;
    }

    /** true, sobald der Dienst läuft, die eigene Adresse feststeht und der WebView genau sie zeigt. Fremde Seiten lädt er heute nicht
     *  (shouldOverrideUrlLoading); die Prüfung hält die Brücke auch bei einer künftigen Lücke zu. Vorher nimmt die Brücke nichts an. */
    private boolean eigeneSeite() {
        return start != null && !eigeneAdresse.isEmpty() && geladeneAdresse.startsWith(eigeneAdresse);
    }

    /** E4 a: Liegt ein geprüftes Paket bereit, das die Person nicht schon abgebrochen hat (Android 7–11), und ist „Unbekannte Apps“ erlaubt, installiert
     *  die Hülle es gleich beim Start (im Start-Faden, die Seite lädt derweil). Ohne Erlaubnis nichts: Die Seite zeigt den Hinweis. Fehler halten den Start nicht auf. */
    private void updateBeimStart(PyObject modul) {
        try {
            if (Update.erlaubt(this)) {
                Update.installieren(getApplicationContext(), modul.callAttr("update_pfad", true).toString());
            }
        } catch (RuntimeException e) {
            Log.w(TAG, "Update beim Start übergangen: " + e.getClass().getSimpleName());
        }
    }

    /** Gibt der Seite das Ergebnis eines Updates, nur als Wahrheitswert (Text und Zustand liest sie über GET /api/update). */
    void updateGemeldet(boolean ok) {
        runOnUiThread(() -> {
            if (web != null) {
                web.evaluateJavascript("typeof updateAntwort === \"function\" && updateAntwort(" + ok + ")", null);
            }
        });
    }

    /** Öffnet eine erlaubte fremde Adresse im Browser; gibt es keinen (Arbeitsprofil, Kiosk), kommt ein Hinweis statt eines Absturzes (Fund 8). */
    private void imBrowserOeffnen(Uri u) {
        try {
            startActivity(new Intent(Intent.ACTION_VIEW, u));
        } catch (ActivityNotFoundException e) {
            Toast.makeText(this, R.string.kein_browser, Toast.LENGTH_LONG).show();
        }
    }

    /** Fund 7: merkt die Datei, deren Speicherort gerade gewählt wird; stirbt der Prozess währenddessen, findet onActivityResult sie wieder. */
    @Override
    protected void onSaveInstanceState(Bundle zustand) {
        super.onSaveInstanceState(zustand);
        zustand.putString(ZU_SPEICHERN, zuSpeichern);
        zustand.putString(KURZBEFEHL_OFFEN, kurzbefehlOffen);
        zustand.putLong(KURZBEFEHL_ZEIT, kurzbefehlZeit);
    }

    /** Fund 6: gibt den WebView samt Renderer frei, statt ihn bis zur Speicherbereinigung hängen zu lassen. */
    @Override
    protected void onDestroy() {
        if (web != null) {
            web.destroy();
            web = null;
        }
        super.onDestroy();
    }

    /** Kurzbefehl bei schon laufender Activity (z. B. bei singleTop-Start): merken und, wenn die Seite schon steht, gleich ausführen. */
    @Override
    protected void onNewIntent(Intent i) {
        super.onNewIntent(i);
        setIntent(i);
        kurzbefehlMerken(i);
        kurzbefehlAusfuehren();
    }

    /** Änderungen aus configChanges zur Laufzeit (ein Neuaufbau startete den Dienst neu und verwürfe offene Eingaben): Die Schriftgröße
     *  des Systems als Textzoom (ein Sprachwechsel steht nicht in configChanges: Der Neuaufbau stellt in onCreate wieder Deutsch ein); beim Wechsel zwischen Hell und Dunkel gilt das Thema Fenster (values bzw. values-night) nicht von selbst, die Fensterwerte
     *  werden nur bei geänderter Nachtmaske neu gesetzt. */
    @Override
    public void onConfigurationChanged(Configuration neu) {
        super.onConfigurationChanged(neu);
        if (web != null) {                                       // der WebView übernimmt fontScale nur beim Anlegen (Emulator: zur Laufzeit blieb die Schrift gleich)
            web.getSettings().setTextZoom(Math.round(neu.fontScale * PROZENT));
            web.evaluateJavascript("dispatchEvent(new Event('resize'))", null);   // das Fenster bleibt gleich groß, die Seite misst die Tableiste nur bei „resize“ (navPasst)
        }
        int nacht = neu.uiMode & Configuration.UI_MODE_NIGHT_MASK;
        if (nacht == fensterNacht) {
            return;
        }
        fensterNacht = nacht;
        fensterwerteSetzen();
    }

    /** Legt die Ansicht in einen Rahmen; ab Android 15 hält er nur Abstand zur Tastatur und meldet die Leisten an die Seite.
     *  Ab Zielstufe 35 zeichnet Android 15 bis unter die Leisten, und adjustResize verkleinert das Fenster für die Tastatur nicht mehr.
     *  Die Ansicht bleibt hinter Status- und Navigationsleiste, damit der Hintergrund der Seite durchgehend bis an den Rand reicht (wie auf dem iPhone);
     *  den Abstand hält die Seite über --rand-oben/--rand-unten (randAnSeite). Die Tastatur bekommt Padding auf dem Rahmen, weil der WebView
     *  eigenes Padding für seinen Inhalt übergeht (ebenso seitliche Leisten im Querformat); --rand-unten ist nur der Teil der Leiste, den sie nicht deckt.
     *  Die native Meldungsseite (kein WebView) bekommt Padding ringsum.
     *  Verbraucht die Ränder, damit sie nicht zusätzlich über env() in der Seite landen. Android 7 bis 14 hält den Abstand selbst (ohne Edge-to-Edge).
     *  @param ansicht WebView oder andere Inhaltsansicht
     *  @return der Rahmen für setContentView */
    private android.view.View mitRand(android.view.View ansicht) {
        android.widget.FrameLayout rahmen = new android.widget.FrameLayout(this);
        rahmen.addView(ansicht);
        boolean istWeb = ansicht instanceof WebView;
        if (android.os.Build.VERSION.SDK_INT >= 35) {
            rahmen.setOnApplyWindowInsetsListener((v, rand) -> {
                android.graphics.Insets leisten = rand.getInsets(android.view.WindowInsets.Type.systemBars() | android.view.WindowInsets.Type.displayCutout());
                int tastaturHoehe = rand.getInsets(android.view.WindowInsets.Type.ime()).bottom;
                if (!istWeb) {                                           // native Meldungsseite: kennt keine CSS-Variablen, Abstand ringsum
                    v.setPadding(leisten.left, leisten.top, leisten.right, Math.max(leisten.bottom, tastaturHoehe));
                    return android.view.WindowInsets.CONSUMED;
                }
                v.setPadding(leisten.left, 0, leisten.right, tastaturHoehe);   // seitlich nur im Querformat; das CSS kennt links und rechts nicht
                float dichte = getResources().getDisplayMetrics().density;
                randOben = (int) Math.ceil(leisten.top / dichte);              // aufgerundet: keine halben CSS-Pixel
                randUnten = (int) Math.ceil(Math.max(0, leisten.bottom - tastaturHoehe) / dichte);   // schwebende Tastatur hat Höhe 0: Rand bleibt
                randAnSeite();
                return android.view.WindowInsets.CONSUMED;
            });
            rahmen.requestApplyInsets();                    // die Meldungsseite kommt erst nach dem Start: ohne Anfrage bliebe der Rückruf aus
        }
        return rahmen;
    }

    /** Gibt die Ränder der Leisten als CSS-Variablen --rand-oben/--rand-unten (ganze CSS-Pixel) an die Seite; grundlage.css nimmt das Größere aus
     *  ihnen und env(safe-area-inset-*). Nur ganze Zahlen im Skript, kein Text von außen. Ohne WebView (Meldungsseite) oder vor Android 15 nichts. */
    private void randAnSeite() {
        if (web == null || android.os.Build.VERSION.SDK_INT < 35) {
            return;
        }
        web.evaluateJavascript("var d=document.documentElement;if(d){d.style.setProperty(\"--rand-oben\",\"" + randOben + "px\");"   // vor dem Laden (about:blank) gibt es kein documentElement
                + "d.style.setProperty(\"--rand-unten\",\"" + randUnten + "px\")}", null);
    }

    /** Zuletzt von der Seite gemeldetes Thema aus den Einstellungen der Hülle.
     *  @return true für dunkel, false für hell, null vor der ersten Meldung (dann gilt das Gerät) */
    private Boolean gemerktesThema() {
        SharedPreferences e = getSharedPreferences(EINSTELLUNGEN, MODE_PRIVATE);
        return e.contains(THEMA_DUNKEL) ? e.getBoolean(THEMA_DUNKEL, false) : null;
    }

    /** Farbschema der Ladeseite nach der gemerkten Wahl.
     *  @param dunkel gemerktes Thema oder null
     *  @return „dark“, „light“ oder ohne Wahl „light dark“ (wie das Gerät) */
    private String farbschema(Boolean dunkel) {
        return dunkel == null ? "light dark" : dunkel ? "dark" : "light";
    }

    /** Ab Android 15: Symbole von Status- und Navigationsleiste und Fenstergrund (Seitenstreifen im Querformat, Neuaufbau) nach dem Thema der Seite,
     *  weil der Hintergrund der Seite hinter den Leisten liegt und die Wahl in der App vom Gerät abweichen kann. Darunter bleibt alles beim Gerät.
     *  @param dunkel true, wenn die Seite dunkel zeigt */
    private void leistenNachThema(boolean dunkel) {
        if (android.os.Build.VERSION.SDK_INT < 35) {
            return;
        }
        android.view.Window fenster = getWindow();
        fenster.setBackgroundDrawable(new android.graphics.drawable.ColorDrawable(dunkel ? GRUND_DUNKEL : GRUND_HELL));
        int hell = android.view.WindowInsetsController.APPEARANCE_LIGHT_STATUS_BARS | android.view.WindowInsetsController.APPEARANCE_LIGHT_NAVIGATION_BARS;
        fenster.getInsetsController().setSystemBarsAppearance(dunkel ? 0 : hell, hell);
    }

    /** Setzt Grund, Status- und Navigationsleiste und die Farbe der Symbole der Statusleiste aus dem Thema Fenster in der aktuellen Konfiguration.
     *  Die Navigationsleiste nimmt bei hellem Gerät den Wert des Elternthemas (values/fenster.xml setzt sie dort bewusst nicht). */
    private void fensterwerteSetzen() {
        android.content.res.Resources.Theme thema = getResources().newTheme();
        thema.applyStyle(R.style.Fenster, true);
        // obtainStyledAttributes verlangt die Kennungen aufsteigend: windowBackground < statusBarColor < navigationBarColor < windowLightStatusBar
        TypedArray werte = thema.obtainStyledAttributes(new int[] {android.R.attr.windowBackground, android.R.attr.statusBarColor,
                android.R.attr.navigationBarColor, android.R.attr.windowLightStatusBar});
        try {
            android.view.Window fenster = getWindow();
            fenster.setBackgroundDrawable(werte.getDrawable(0));
            fenster.setStatusBarColor(werte.getColor(1, 0));
            fenster.setNavigationBarColor(werte.getColor(2, 0));
            boolean helleLeiste = werte.getBoolean(3, false);         // windowLightStatusBar: heller Grund, dunkle Symbole
            if (android.os.Build.VERSION.SDK_INT >= 30) {
                int hell = android.view.WindowInsetsController.APPEARANCE_LIGHT_STATUS_BARS;
                fenster.getInsetsController().setSystemBarsAppearance(helleLeiste ? hell : 0, hell);
            } else {
                android.view.View decor = fenster.getDecorView();
                int flaggen = decor.getSystemUiVisibility();
                int hell = android.view.View.SYSTEM_UI_FLAG_LIGHT_STATUS_BAR;
                decor.setSystemUiVisibility(helleLeiste ? flaggen | hell : flaggen & ~hell);
            }
        } finally {
            werte.recycle();
        }
        if (seitenDunkel != null) {                        // eine feste Wahl in der App gilt auch nach dem Wechsel des Geräts
            leistenNachThema(seitenDunkel);
        }
    }

    /** Merkt einen Kurzbefehl aus dem Intent: nur mit der Action KURZBEFEHL, nicht aus den Letzten Apps und nur, wenn das Extra genau ein Wert aus
     *  KURZBEFEHLE ist, und nur über den nicht exportierten Alias KURZBEFEHL_ZIEL. Gemerkt wird die Konstante aus der Liste, nie der Text aus dem Intent (die Activity ist exportiert, jede App kann sie starten).
     *  Alles andere wird ohne Meldung übergangen. */
    private void kurzbefehlMerken(Intent i) {
        if (i == null || !KURZBEFEHL.equals(i.getAction()) || (i.getFlags() & Intent.FLAG_ACTIVITY_LAUNCHED_FROM_HISTORY) != 0
                || i.getComponent() == null || !KURZBEFEHL_ZIEL.equals(i.getComponent().getClassName())) {
            return;
        }
        String wert;
        try {
            wert = i.getStringExtra(KURZBEFEHL_EXTRA);
        } catch (RuntimeException e) {                    // kaputtes Paket einer fremden App
            return;
        }
        String fest = festerKurzbefehl(wert);
        if (fest != null) {
            kurzbefehlOffen = fest;
            kurzbefehlZeit = System.currentTimeMillis();
        }
    }

    /** Die Konstante aus KURZBEFEHLE, die gleich wert ist, sonst null (nie wird ein Text von außen weitergereicht). */
    private static String festerKurzbefehl(String wert) {
        for (String fest : KURZBEFEHLE) {
            if (fest.equals(wert)) {
                return fest;
            }
        }
        return null;
    }

    /** Ruft in der geladenen Seite kurzbefehl("<id>") auf, genau einmal je gemerktem Kurzbefehl. Liegt der Tipp länger als
     *  KURZBEFEHL_FRIST_MS zurück (Prozess beendet, Seite lud nicht), sagt ein Hinweis, dass nichts gebucht ist. Fehlt die Funktion in der Oberfläche, passiert nichts. */
    private void kurzbefehlAusfuehren() {
        if (kurzbefehlOffen == null || !seiteGeladen) {
            return;
        }
        String fest = kurzbefehlOffen;
        kurzbefehlOffen = null;
        if (Math.abs(System.currentTimeMillis() - kurzbefehlZeit) > KURZBEFEHL_FRIST_MS) {
            Toast.makeText(this, R.string.kurzbefehl_zu_alt, Toast.LENGTH_LONG).show();
            return;
        }
        web.evaluateJavascript("typeof kurzbefehl === \"function\" && kurzbefehl(\"" + fest + "\")", null);
    }

    /** Fragt ab Android 13 einmal je Prozess nach dem Recht für Benachrichtigungen, wenn es fehlt. Lehnt die Person ab, bleibt die Erinnerung aus
     *  (Erinnerung.zeigen prüft das Recht); Android selbst fragt nach zweimal Ablehnen nicht mehr. */
    private void meldungErlaubnisFragen() {
        if (android.os.Build.VERSION.SDK_INT < 33 || meldungGefragt || checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS) == PackageManager.PERMISSION_GRANTED) {
            return;
        }
        meldungGefragt = true;
        requestPermissions(new String[]{Manifest.permission.POST_NOTIFICATIONS}, MELDUNGEN);
    }

    /** true, wenn die App das eigene Netz erreichen darf: bis Android 16 immer (das Recht gibt es dort nicht), ab Android 17 nur mit LOKALES_NETZ. */
    boolean lokalesNetzFrei() {
        return android.os.Build.VERSION.SDK_INT < LOKALES_NETZ_AB || checkSelfPermission(LOKALES_NETZ) == PackageManager.PERMISSION_GRANTED;
    }

    /** Fragt nach LOKALES_NETZ, wenn es fehlt; sonst meldet es sofort true an die Seite. Lehnt Android ohne Dialog ab (nach wiederholtem Ablehnen),
     *  kommt false zurück, und die Seite zeigt den Weg in die Einstellungen. */
    void lokalesNetzFragen() {
        if (lokalesNetzFrei()) {
            lokalesNetzMelden(true);
            return;
        }
        requestPermissions(new String[]{LOKALES_NETZ}, LOKALES_NETZ_ANFRAGE);
    }

    /** Gibt der Seite die Antwort zum Recht für das eigene Netz, nur als Wahrheitswert. */
    private void lokalesNetzMelden(boolean erteilt) {
        if (web != null) {
            web.evaluateJavascript("typeof lokalesNetzAntwort === \"function\" && lokalesNetzAntwort(" + erteilt + ")", null);
        }
    }

    /** Öffnet die Seite dieser App in den Android-Einstellungen (dort unter Berechtigungen „Geräte in der Nähe“). */
    void einstellungenOeffnen() {
        try {
            startActivity(new Intent(android.provider.Settings.ACTION_APPLICATION_DETAILS_SETTINGS, Uri.fromParts("package", getPackageName(), null)));
        } catch (ActivityNotFoundException e) {            // Gerät ohne diese Einstellungsseite
            Log.w(TAG, "Einstellungen der App nicht erreichbar");
        }
    }

    /** Öffnet die Seite „Alarme und Erinnerungen“ dieser App (ab Android 12); fehlt sie auf dem Gerät, gehen die Einstellungen der App auf. */
    void alarmRechtOeffnen() {
        if (android.os.Build.VERSION.SDK_INT < 31) {
            return;
        }
        try {
            startActivity(new Intent(android.provider.Settings.ACTION_REQUEST_SCHEDULE_EXACT_ALARM, Uri.fromParts("package", getPackageName(), null)));
        } catch (ActivityNotFoundException e) {
            einstellungenOeffnen();
        }
    }

    /** Beantwortet eine Kamera-Anfrage des WebView. Eine schon beantwortete oder abgebrochene Anfrage wirft IllegalStateException: sie bleibt ohne Folgen. */
    private static void kameraAntworten(PermissionRequest anfrage, boolean erlaubt) {
        try {
            if (erlaubt) {
                anfrage.grant(new String[]{PermissionRequest.RESOURCE_VIDEO_CAPTURE});
            } else {
                anfrage.deny();
            }
        } catch (IllegalStateException schonErledigt) {
            Log.w(TAG, "Kamera-Anfrage schon beendet");
        }
    }

    /** Gibt die Kamera frei oder lehnt ab, je nach Antwort der Person; ein erteiltes Recht für Benachrichtigungen holt eine fällige Erinnerung nach;
     *  die Antwort zum eigenen Netz geht als Wahrheitswert an die Seite. */
    @Override
    public void onRequestPermissionsResult(int anfrage, String[] rechte, int[] ergebnis) {
        super.onRequestPermissionsResult(anfrage, rechte, ergebnis);
        if (anfrage == KAMERA && kameraAnfrage != null) {
            if (ergebnis.length > 0 && ergebnis[0] == PackageManager.PERMISSION_GRANTED) {
                kameraAntworten(kameraAnfrage, true);
            } else {
                kameraAntworten(kameraAnfrage, false);
            }
            kameraAnfrage = null;
        }
        if (anfrage == LOKALES_NETZ_ANFRAGE) {
            boolean erteilt = ergebnis.length > 0 && ergebnis[0] == PackageManager.PERMISSION_GRANTED;
            lokalesNetzMelden(erteilt);
        }
        if (anfrage == MELDUNGEN && ergebnis.length > 0 && ergebnis[0] == PackageManager.PERMISSION_GRANTED) {
            Erinnerung.nachholen(getApplicationContext());            // der Alarm kam womöglich, während der Dialog offen war
            Uhrmeldung.zeichnen(getApplicationContext());
        }
    }

    /** Öffnet die Ordnerauswahl des Geräts für den Cloud-Ordner. */
    private void ordnerWaehlen() {
        auswahlStarten(new Intent(Intent.ACTION_OPEN_DOCUMENT_TREE), ORDNER_WAEHLEN);
    }

    /** Startet eine Dateiauswahl des Geräts. Gibt es keine (Dateien-App abgeschaltet, Kiosk), kommt ein Hinweis statt eines Absturzes.
     *  @return true, wenn die Auswahl offen ist */
    private boolean auswahlStarten(Intent wahl, int anfrage) {
        try {
            startActivityForResult(wahl, anfrage);
            return true;
        } catch (ActivityNotFoundException e) {
            Toast.makeText(this, R.string.keine_dateiauswahl, Toast.LENGTH_LONG).show();
            return false;
        }
    }

    /** Verarbeitet die Antworten der Auswahl: Datei zum Öffnen, Ziel zum Speichern oder Cloud-Ordner (wird gemerkt und an Python gemeldet). */
    @Override
    protected void onActivityResult(int anfrage, int ergebnis, Intent daten) {
        super.onActivityResult(anfrage, ergebnis, daten);
        Uri uri = ergebnis == RESULT_OK && daten != null ? daten.getData() : null;
        if (anfrage == DATEI_WAEHLEN) {
            if (dateiwahl != null) {
                dateiwahl.onReceiveValue(uri == null ? null : new Uri[]{uri});
                dateiwahl = null;
            }
        } else if (anfrage == DATEI_SPEICHERN && uri != null && zuSpeichern == null) {     // Quelle verloren: eine neu angelegte Datei bliebe leer
            Toast.makeText(this, R.string.nicht_gespeichert, Toast.LENGTH_SHORT).show();
            new Thread(() -> zielAufraeumen(uri, false), "speichern").start();
        } else if (anfrage == DATEI_SPEICHERN && uri != null) {
            final String quelle = zuSpeichern;
            zuSpeichern = null;
            new Thread(() -> speichern(quelle, uri), "speichern").start();
        } else if (anfrage == ORDNER_WAEHLEN && uri != null) {
            int rechte = Intent.FLAG_GRANT_READ_URI_PERMISSION | Intent.FLAG_GRANT_WRITE_URI_PERMISSION;
            try {
                getContentResolver().takePersistableUriPermission(uri, rechte);
            } catch (SecurityException keineDauerhafteFreigabe) {      // Anbieter ohne bleibende Freigabe: ohne sie läge der Ordner beim nächsten Start nicht mehr offen
                Log.w(TAG, "Ordner ohne bleibende Freigabe abgelehnt");
                Toast.makeText(this, R.string.ordner_fehler, Toast.LENGTH_LONG).show();
                return;
            }
            SharedPreferences e = getSharedPreferences(EINSTELLUNGEN, MODE_PRIVATE);
            String alt = e.getString(ORDNER, "");
            if (!alt.isEmpty() && !alt.equals(uri.toString())) {         // Fund 13: den früher gewählten Ordner nicht dauerhaft behalten
                try {
                    getContentResolver().releasePersistableUriPermission(Uri.parse(alt), rechte);
                } catch (SecurityException schonWeg) {
                    Log.w(TAG, "Alte Ordnerfreigabe schon weg");
                }
            }
            e.edit().putString(ORDNER, uri.toString()).putBoolean(ORDNER_NEU, alt.isEmpty() || e.getBoolean(ORDNER_NEU, false)).apply();
            Wolke.vergessen(this);
            if (start != null) {                          // nach einem Neuaufbau läuft der Start-Faden noch: er liest die Wahl selbst nach
                start.callAttr("ziel_setzen", Wolke.uebergabe(this).getPath(), Wolke.art(uri.toString()), e.getBoolean(ORDNER_NEU, false));
                e.edit().remove(ORDNER_NEU).apply();
            }
            Toast.makeText(this, R.string.ordner_verbunden, Toast.LENGTH_SHORT).show();
            if (web != null) {
                web.reload();
            }
        }
    }

    /** Eine Datei der eigenen App (Export, Sicherung) an den Ort schreiben, den die Person gewählt hat. Läuft im eigenen Faden und wartet bis
     *  SPEICHERN_WARTEN_S auf das Geheimnis: Nach einem Neuaufbau kommt das Ergebnis der Auswahl vor dem Start-Faden (Fund 7). */
    private void speichern(String quelle, Uri ziel) {
        boolean gut = false;
        boolean beschrieben = false;
        try {
            if (!dienstBereit.await(SPEICHERN_WARTEN_S, TimeUnit.SECONDS)) {
                throw new IOException("Dienst nicht bereit");
            }
            if (!quelle.startsWith(eigeneAdresse)) {             // Ziel aus dem alten Prozess: der Dienst kann jetzt einen anderen Anschluss haben
                throw new IOException("Quelle nicht eigene Adresse");
            }
            HttpURLConnection v = (HttpURLConnection) new URL(quelle).openConnection();
            v.setRequestProperty("Cookie", "ho_zugang=" + zugang);
            try (InputStream ein = v.getInputStream()) {
                try (OutputStream aus = getContentResolver().openOutputStream(ziel, "wt")) {
                    if (aus == null) {                    // Anbieter ohne Strom: die Datei ist unberührt
                        throw new IOException("Kein Schreibstrom");
                    }
                    beschrieben = true;                   // "wt" hat den alten Inhalt gekürzt: ab hier ist die Datei ohnehin unbrauchbar
                    kopieren(ein, aus);
                    gut = v.getResponseCode() == 200;
                }
            } finally {
                v.disconnect();
            }
        } catch (IOException | InterruptedException | RuntimeException e) {
            Log.w(TAG, "Speichern fehlgeschlagen: " + e.getClass().getSimpleName());
        }
        if (!gut) {
            zielAufraeumen(ziel, beschrieben);
        }
        final int text = gut ? R.string.gespeichert : R.string.nicht_gespeichert;
        runOnUiThread(() -> Toast.makeText(this, text, Toast.LENGTH_SHORT).show());
    }

    /** Fund 7: entfernt nach einem Fehlschlag die Zieldatei, damit keine leere oder halbe Sicherung zurückbleibt. Hat die Person eine vorhandene
     *  Datei gewählt und der Schreibstrom war nie offen (beschrieben false), ist sie unverändert und bleibt, außer sie ist leer. Klappt das Löschen
     *  nicht, bleibt es beim Hinweis. */
    private void zielAufraeumen(Uri ziel, boolean beschrieben) {
        if (!beschrieben && !leer(ziel)) {
            return;
        }
        try {
            DocumentsContract.deleteDocument(getContentResolver(), ziel);
        } catch (FileNotFoundException | RuntimeException e) {
            Log.w(TAG, "Leere Datei nicht entfernt: " + e.getClass().getSimpleName());
        }
    }

    /** Wahr nur, wenn der Anbieter für ziel die Größe 0 meldet; unbekannte Größe oder ein Fehler zählen als nicht leer (lieber nichts löschen). */
    private boolean leer(Uri ziel) {
        try (Cursor c = getContentResolver().query(ziel, new String[]{DocumentsContract.Document.COLUMN_SIZE}, null, null, null)) {
            return c != null && c.moveToFirst() && !c.isNull(0) && c.getLong(0) == 0;
        } catch (RuntimeException e) {
            Log.w(TAG, "Größe nicht lesbar: " + e.getClass().getSimpleName());
            return false;
        }
    }

    /** Die Kalenderdatei der eigenen App laden und der Kalender-App des Geräts zum Übernehmen geben. */
    private void kalenderOeffnen(String quelle) {
        boolean gut = false;
        try {
            HttpURLConnection v = (HttpURLConnection) new URL(quelle).openConnection();
            v.setRequestProperty("Cookie", "ho_zugang=" + zugang);
            try (InputStream ein = v.getInputStream(); OutputStream aus = new FileOutputStream(new File(getCacheDir(), Kalender.DATEI))) {
                kopieren(ein, aus);
                gut = v.getResponseCode() == 200;
            } finally {
                v.disconnect();
            }
        } catch (IOException | RuntimeException e) {
            Log.w(TAG, "Kalender laden fehlgeschlagen: " + e.getClass().getSimpleName());
        }
        final boolean geladen = gut;
        runOnUiThread(() -> {
            if (!geladen) {
                Toast.makeText(this, R.string.nicht_gespeichert, Toast.LENGTH_SHORT).show();
                return;
            }
            Intent zeigen = new Intent(Intent.ACTION_VIEW).setDataAndType(Kalender.adresse(this), "text/calendar")
                    .addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION);
            try {
                startActivity(zeigen);
            } catch (android.content.ActivityNotFoundException e) {
                Toast.makeText(this, R.string.kein_kalender, Toast.LENGTH_LONG).show();
            }
        });
    }

    /** Kopiert einen Datenstrom in einen anderen. */
    static void kopieren(InputStream ein, OutputStream aus) throws IOException {
        kopieren(ein, aus, Long.MAX_VALUE);
    }

    /** Kopiert einen Datenstrom in einen anderen, höchstens grenze Bytes. Fehler: IOException, sobald der Strom länger ist (der Rest wird nicht gelesen). */
    static void kopieren(InputStream ein, OutputStream aus, long grenze) throws IOException {
        byte[] puffer = new byte[65536];
        long gesamt = 0;
        for (int n; (n = ein.read(puffer)) > 0; ) {
            gesamt += n;
            if (gesamt > grenze) {
                throw new IOException("Datei zu groß");
            }
            aus.write(puffer, 0, n);
        }
    }

    /** Löscht den Inhalt des Ordners der ausgepackten Oberfläche samt Unterordnern; den Ordner gibt es beim ersten Start noch nicht.
     *  Ein Rest, der sich nicht löschen lässt, hält den Start nicht auf: Geladen wird nur, was die Seite nennt. */
    private static void leeren(File ordner) {
        File[] inhalt = ordner.listFiles();
        if (inhalt == null) {
            return;
        }
        for (File datei : inhalt) {
            if (datei.isDirectory()) {
                leeren(datei);
            }
            datei.delete();
        }
    }

    /** Legt die Oberfläche in den App-Speicher, aber nur, wenn sie nicht zur installierten App passt (Merker aus Version und Installationszeit,
     *  so packt auch eine neu installierte gleiche Version aus). Der Merker kommt zuletzt: Bricht das Auspacken ab, wiederholt es der nächste Start.
     *  Leeren zuerst, sonst blieben Dateien einer früheren Version (app.js, style.css vor dem Schnitt) abrufbar. */
    private void oberflaecheBereitstellen(File web_ordner) throws IOException {
        android.content.pm.PackageInfo paket;
        try {
            paket = getPackageManager().getPackageInfo(getPackageName(), 0);
        } catch (PackageManager.NameNotFoundException e) {
            throw new IOException("Paket unbekannt", e);
        }
        String stand = paket.versionName + "/" + paket.lastUpdateTime;
        File merker = new File(getNoBackupFilesDir(), "web.stand");
        if (new File(web_ordner, "index.html").isFile() && merker.isFile() && stand.equals(lesen(merker))) {
            return;
        }
        merker.delete();
        leeren(web_ordner);
        auspacken(getAssets(), "web", web_ordner);
        try (OutputStream aus = new FileOutputStream(merker)) {
            aus.write(stand.getBytes(StandardCharsets.UTF_8));
        }
    }

    /** Liest eine kleine Textdatei (den Merker); "" wenn sie nicht lesbar ist. */
    private static String lesen(File datei) {
        try (InputStream ein = new java.io.FileInputStream(datei)) {
            java.io.ByteArrayOutputStream inhalt = new java.io.ByteArrayOutputStream();
            kopieren(ein, inhalt);
            return inhalt.toString(StandardCharsets.UTF_8.name());
        } catch (IOException e) {
            return "";
        }
    }

    /** Die Dateien der Oberfläche aus der App in den App-Speicher legen (Ordner samt Unterordnern). */
    private static void auspacken(AssetManager assets, String von, File nach) throws IOException {
        String[] namen = assets.list(von);
        if (namen == null || namen.length == 0) {
            try (InputStream ein = assets.open(von); OutputStream aus = new FileOutputStream(nach)) {
                kopieren(ein, aus);
            }
            return;
        }
        if (!nach.isDirectory() && !nach.mkdirs()) {
            throw new IOException("Ordner nicht anlegbar");
        }
        for (String name : namen) {
            auspacken(assets, von + "/" + name, new File(nach, name));
        }
    }

    /** Zurück ab Android 13: Ab Zielstufe 36 ruft Android 16 onBackPressed nicht mehr auf (Zurück mit Vorschau). Solange der WebView zurück kann,
     *  bekommt die App die Geste und geht dort einen Schritt zurück; sonst ist nichts angemeldet und Android verlässt die App wie gewohnt (mit Vorschau). */
    private void zurueckAktualisieren() {
        if (android.os.Build.VERSION.SDK_INT < 33) {
            return;                                       // bis Android 12 gilt onBackPressed
        }
        android.window.OnBackInvokedDispatcher verteiler = getOnBackInvokedDispatcher();
        boolean kann = kannZurueck();
        if (kann && zurueck == null) {
            android.window.OnBackInvokedCallback schritt = () -> {
                if (kannZurueck()) {
                    seiteZurueck();
                }
                zurueckAktualisieren();
            };
            verteiler.registerOnBackInvokedCallback(android.window.OnBackInvokedDispatcher.PRIORITY_DEFAULT, schritt);
            zurueck = schritt;
        } else if (!kann && zurueck != null) {
            verteiler.unregisterOnBackInvokedCallback((android.window.OnBackInvokedCallback) zurueck);
            zurueck = null;
        }
    }

    /** Kann der WebView auf eine eigene Seite zurück? Die Ladeseite zählt nie, auch wenn sie noch im Verlauf stünde (doUpdateVisitedHistory
     *  löscht sie): Zurück verlässt dort die App, statt auf „Zeiterfassung startet …“ zu führen. Ohne WebView (Renderer-Schleife, Meldung) oder vor dem Start des Dienstes gehört Zurück Android. */
    private boolean kannZurueck() {
        if (web == null || eigeneAdresse.isEmpty()) {
            return false;
        }
        WebBackForwardList verlauf = web.copyBackForwardList();
        int vorher = verlauf.getCurrentIndex() - 1;
        return vorher >= 0 && String.valueOf(verlauf.getItemAtIndex(vorher).getUrl()).startsWith(eigeneAdresse);
    }

    /** Ein Schritt zurück im Verlauf der Seite, als Skript (history.back). WebView.goBack überspringt Einträge, die die Seite im popstate ohne Tipp
     *  anlegt (Chromium gegen Zurück-Fallen): Nach der Rückfrage „Änderungen verwerfen?“ blieb die Taste tot, obwohl kannZurueck() sie annahm. */
    private void seiteZurueck() {
        web.evaluateJavascript("history.back()", null);
    }

    /** Zurück-Taste bis Android 12: erst im WebView zurück, sonst die App verlassen. */
    @Override
    public void onBackPressed() {
        if (kannZurueck()) {
            seiteZurueck();
        } else {
            super.onBackPressed();
        }
    }
}
