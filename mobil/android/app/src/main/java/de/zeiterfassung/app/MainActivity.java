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
import android.net.Uri;
import android.os.Bundle;
import android.os.LocaleList;
import android.util.Log;
import android.Manifest;
import android.content.pm.PackageInfo;
import android.content.pm.PackageManager;
import android.webkit.CookieManager;
import android.webkit.PermissionRequest;
import android.webkit.URLUtil;
import android.webkit.ValueCallback;
import android.webkit.WebChromeClient;
import android.webkit.WebResourceRequest;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.view.Gravity;
import android.widget.Button;
import android.widget.LinearLayout;
import android.widget.TextView;
import android.widget.Toast;

import com.chaquo.python.PyObject;
import com.chaquo.python.Python;
import com.chaquo.python.android.AndroidPlatform;

import java.io.File;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import java.security.SecureRandom;
import java.util.concurrent.Callable;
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
    /** Kurzbefehle am App-Symbol (res/xml/shortcuts.xml): Action und die einzigen Werte des Extras „kurzbefehl“. */
    static final String KURZBEFEHL = "de.zeiterfassung.app.KURZBEFEHL", KURZBEFEHL_EXTRA = "kurzbefehl";
    static final String[] KURZBEFEHLE = {"kommen_ho", "kommen_dst", "gehen"};

    private WebView web;
    private String eigeneAdresse = "";
    private ValueCallback<Uri[]> dateiwahl;
    private String zuSpeichern;
    private String zugang = "";                        // Geheimnis dieses Starts: ohne es antwortet der Dienst nicht (Schutz vor anderen Apps im Gerät)
    private volatile PyObject start;                    // erst gesetzt, wenn der Dienst läuft; bis dahin übernimmt der Start-Faden die Ordnerwahl
    private String kurzbefehlOffen;                     // wartet auf die geladene Seite; immer eine Konstante aus KURZBEFEHLE
    private boolean seiteGeladen;
    private boolean verlaufGeleert;                    // die Ladeseite fällt einmal aus dem Verlauf, sobald die eigene Seite steht
    private static boolean meldungGefragt;             // höchstens einmal je Prozess fragen (auch eine zweite Activity, etwa aus einem Kurzbefehl, fragt nicht noch einmal)
    private int fensterNacht;                          // Nachtmaske (uiMode), für die die Fensterwerte zuletzt galten
    private Object zurueck;                            // ab Android 13: OnBackInvokedCallback, nur angemeldet, solange der WebView zurück kann (sonst null)
    /** Feste Ladeseite bis zur Bereitschaft des Dienstes; %s ist nur der Text aus strings.xml. Hell oder dunkel wie das Gerät. */
    private static final String LADESEITE = "<!doctype html><meta name=\"color-scheme\" content=\"light dark\">"
            + "<meta name=\"viewport\" content=\"width=device-width\"><body style=\"font:16px sans-serif;display:grid;place-items:center;height:90vh\">%s";

    /** Baut den WebView und zeigt sofort die Ladeseite. Der Start-Faden packt die Oberfläche aus (nur nach einer Installation), startet Python
     *  (Dienst nur auf 127.0.0.1) und lädt die Seite erst, wenn das Zugangs-Cookie gesetzt ist.
     *  Das Geheimnis ist je Start zufällig (32 Byte); das Cookie ist HttpOnly und SameSite=Strict. Mit dem Extra „selbsttest“ läuft auch der Selbsttest, aber nur, solange der Dienst noch nicht läuft, und nie gleichzeitig mit einem Start (START_SPERRE).
     *  Ein Kurzbefehl zählt nur beim ersten Aufbau: Neuaufbau (zustand gesetzt) und Start aus den Letzten Apps brächten denselben Intent noch einmal. */
    @Override
    protected void onCreate(Bundle zustand) {
        super.onCreate(zustand);
        fensterNacht = getResources().getConfiguration().uiMode & Configuration.UI_MODE_NIGHT_MASK;
        deutschEinstellen();
        if (webViewZuAlt()) {                              // die Oberfläche liefe dort nicht (leere Seite): Meldung statt Start des Dienstes
            webViewMeldung();
            return;
        }
        web = new WebView(this);
        setContentView(web);
        if (android.os.Build.VERSION.SDK_INT >= 30) {      // ab Zielstufe 35 zeichnet Android 15 bis unter die Leisten: Abstand zu Statusleiste, Navigation, Aussparung und Tastatur selbst halten
            web.setOnApplyWindowInsetsListener((v, rand) -> {
                android.graphics.Insets i = rand.getInsets(android.view.WindowInsets.Type.systemBars() | android.view.WindowInsets.Type.displayCutout() | android.view.WindowInsets.Type.ime());
                v.setPadding(i.left, i.top, i.right, i.bottom);
                return rand;
            });
        }
        einrichten();
        web.loadDataWithBaseURL(null, String.format(LADESEITE, getString(R.string.startet)), "text/html", "UTF-8", null);
        if (zustand == null) {
            kurzbefehlMerken(getIntent());
        }
        final boolean selbsttest = selbsttestGewuenscht(getIntent());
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
                    long t0 = android.os.SystemClock.elapsedRealtime();
                    oberflaecheBereitstellen(web_ordner);
                    long t1 = android.os.SystemClock.elapsedRealtime();
                    if (!Python.isStarted()) {
                        Python.start(new AndroidPlatform(app));
                    }
                    if (BuildConfig.DEBUG) {   // Messwert nur für die Entwicklung, nicht im Log der Release-App
                        Log.i(TAG, "Start: Oberfläche " + (t1 - t0) + " ms, Python " + (android.os.SystemClock.elapsedRealtime() - t1) + " ms");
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
                            ordner.isEmpty() ? "" : Wolke.uebergabe(this).getPath(), Wolke.art(ordner), uebertragen, "android", neu.toString()).toInt();
                }
                start = modul;
                // Lief der Dienst schon, hat starten den Ordner übergangen; eine Ordnerwahl vor start = modul hat die Activity nur gemerkt
                String gewaehlt = einstellungen.getString(ORDNER, "");
                modul.callAttr("ziel_setzen", gewaehlt.isEmpty() ? "" : Wolke.uebergabe(this).getPath(), Wolke.art(gewaehlt));
                zugang = modul.callAttr("zugang").toString();          // läuft der Dienst schon, gilt sein Geheimnis weiter
                eigeneAdresse = "http://127.0.0.1:" + port + "/";
                Log.i(TAG, "Dienst bereit auf Port " + port);
                runOnUiThread(() -> CookieManager.getInstance().setCookie(eigeneAdresse, "ho_zugang=" + zugang + "; Path=/; HttpOnly; SameSite=Strict",
                        gesetzt -> web.loadUrl(eigeneAdresse)));
            } catch (Exception e) {
                Log.e(TAG, "Start fehlgeschlagen", e);
                runOnUiThread(() -> Toast.makeText(this, R.string.start_fehler, Toast.LENGTH_LONG).show());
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
        int rand = (int) (24 * getResources().getDisplayMetrics().density);
        TextView text = new TextView(this);
        text.setText(R.string.webview_alt);
        text.setTextSize(18);
        Button knopf = new Button(this);
        knopf.setText(R.string.webview_aktualisieren);
        knopf.setOnClickListener(v -> webViewAktualisieren(paket));
        LinearLayout seite = new LinearLayout(this);
        seite.setOrientation(LinearLayout.VERTICAL);
        seite.setGravity(Gravity.CENTER);
        seite.setPadding(rand, rand, rand, rand);
        seite.addView(text);
        seite.addView(knopf);
        setContentView(seite);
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

    /** Liest das Extra „selbsttest“ (adb, siehe mobil/README). Die Activity ist exportiert: Ein kaputtes Paket einer fremden App gilt als „kein Selbsttest“,
     *  statt den Start abzubrechen. Rückgabe: true nur bei gesetztem Extra. */
    private static boolean selbsttestGewuenscht(Intent i) {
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
                    startActivity(new Intent(Intent.ACTION_VIEW, u));
                    return true;
                }
                return !a.startsWith(eigeneAdresse);                  // nur die eigene App, nichts Fremdes
            }

            /** Merkt, dass eine neue Seite lädt; ein Kurzbefehl wartet dann auf ihr Ende. */
            @Override
            public void onPageStarted(WebView v, String adresse, android.graphics.Bitmap bild) {
                seiteGeladen = false;
            }

            /** Gibt einen wartenden Kurzbefehl weiter, sobald die eigene Seite geladen ist (vorher ist eigeneAdresse leer). */
            @Override
            public void onPageFinished(WebView v, String adresse) {
                seiteGeladen = !eigeneAdresse.isEmpty() && adresse.startsWith(eigeneAdresse);
                if (seiteGeladen && !verlaufGeleert) {
                    Log.i(TAG, "Seite geladen");
                    v.clearHistory();
                    verlaufGeleert = true;
                    zurueckAktualisieren();
                }
                kurzbefehlAusfuehren();
            }

            /** Jeder neue Eintrag im Verlauf (auch Wechsel der Ansicht in der Seite) entscheidet neu, wer die Zurück-Geste bekommt. */
            @Override
            public void doUpdateVisitedHistory(WebView v, String adresse, boolean neuLaden) {
                zurueckAktualisieren();
            }
        });
        web.addJavascriptInterface(new Object() {                 // QR-Code beim Koppeln: Die Oberfläche reicht ein Graustufenbild der Kamera herein, zurück kommt der Text
            /** Liest einen QR-Code aus einem Graustufenbild und gibt seinen Text zurück (leer, wenn keiner erkannt wird oder das Bild nicht passt). */
            @android.webkit.JavascriptInterface
            public String qrLesen(int breite, int hoehe, String grauBase64) {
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

            /** Stand der Stempeluhr fürs Startbildschirm-Widget: beginn in ms seit 1970 (0 ohne laufende Uhr), art "ho" oder "dst".
             *  Prüfen, Runden und Schreiben nur bei Änderung macht Widget.uhrSetzen; Text aus der Seite gelangt nie ins Widget. */
            @android.webkit.JavascriptInterface
            public void uhrMelden(long beginn, String art) {
                Widget.uhrSetzen(getApplicationContext(), beginn, art);
            }

            /** true, wenn die App das eigene Netz erreichen darf (bis Android 16 immer, ab Android 17 nur mit erteiltem Recht). */
            @android.webkit.JavascriptInterface
            public boolean lokalesNetzFrei() {
                return MainActivity.this.lokalesNetzFrei();
            }

            /** Fragt nach dem Recht für das eigene Netz; die Antwort kommt als lokalesNetzAntwort(true|false) in die Seite. */
            @android.webkit.JavascriptInterface
            public void lokalesNetzFragen() {
                runOnUiThread(() -> MainActivity.this.lokalesNetzFragen());
            }

            /** Öffnet die Einstellungen dieser App (Berechtigungen), weil Android nach wiederholtem Ablehnen nicht mehr selbst fragt. */
            @android.webkit.JavascriptInterface
            public void einstellungenOeffnen() {
                runOnUiThread(() -> MainActivity.this.einstellungenOeffnen());
            }

            /** Zeitpunkt der Benachrichtigung „Gehen vergessen?“ (ms seit 1970, 0 = keine); Planen und Prüfen macht Erinnerung.planen.
             *  Erst wenn eine Erinnerung ansteht, fragt die App nach dem Recht für Benachrichtigungen (Android 13+). */
            @android.webkit.JavascriptInterface
            public void erinnerungMelden(long zeitpunkt) {
                Erinnerung.planen(getApplicationContext(), zeitpunkt);
                if (zeitpunkt > 0) {
                    runOnUiThread(() -> meldungErlaubnisFragen());
                }
            }
        }, "ZeiterfassungHuelle");
        web.setWebChromeClient(new WebChromeClient() {
            /** Erlaubt nur der eigenen Seite die Kamera, fragt bei Bedarf nach der Berechtigung; alles andere wird abgelehnt. */
            @Override
            public void onPermissionRequest(PermissionRequest anfrage) {      // nur die eigene Oberfläche, nur die Kamera (QR-Code beim Koppeln)
                boolean kamera = java.util.Arrays.asList(anfrage.getResources()).contains(PermissionRequest.RESOURCE_VIDEO_CAPTURE);
                if (!kamera || !(anfrage.getOrigin().toString().replaceAll("/$", "") + "/").equals(eigeneAdresse)) {
                    anfrage.deny();
                } else if (checkSelfPermission(Manifest.permission.CAMERA) == PackageManager.PERMISSION_GRANTED) {
                    anfrage.grant(new String[]{PermissionRequest.RESOURCE_VIDEO_CAPTURE});
                } else {
                    kameraAnfrage = anfrage;
                    requestPermissions(new String[]{Manifest.permission.CAMERA}, KAMERA);
                }
            }

            /** Öffnet die Dateiauswahl des Geräts (zum Beispiel für „Wiederherstellen“). */
            @Override
            public boolean onShowFileChooser(WebView v, ValueCallback<Uri[]> antwort, FileChooserParams p) {
                if (dateiwahl != null) {
                    dateiwahl.onReceiveValue(null);
                }
                dateiwahl = antwort;
                Intent wahl = new Intent(Intent.ACTION_OPEN_DOCUMENT).addCategory(Intent.CATEGORY_OPENABLE).setType("*/*");
                startActivityForResult(wahl, DATEI_WAEHLEN);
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
            startActivityForResult(ziel, DATEI_SPEICHERN);
        });
    }

    /** Kurzbefehl bei schon laufender Activity (z. B. bei singleTop-Start): merken und, wenn die Seite schon steht, gleich ausführen. */
    @Override
    protected void onNewIntent(Intent i) {
        super.onNewIntent(i);
        setIntent(i);
        kurzbefehlMerken(i);
        kurzbefehlAusfuehren();
    }

    /** Wechsel zwischen Hell und Dunkel zur Laufzeit: uiMode fängt die Activity selbst ab (configChanges; ein Neuaufbau startete den Dienst neu und
     *  verwürfe offene Eingaben). Das Thema Fenster (values bzw. values-night) gilt darum nicht von selbst; die Fensterwerte werden nur bei
     *  geänderter Nachtmaske neu gesetzt. */
    @Override
    public void onConfigurationChanged(Configuration neu) {
        super.onConfigurationChanged(neu);
        int nacht = neu.uiMode & Configuration.UI_MODE_NIGHT_MASK;
        if (nacht == fensterNacht) {
            return;
        }
        fensterNacht = nacht;
        fensterwerteSetzen();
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
    }

    /** Merkt einen Kurzbefehl aus dem Intent: nur mit der Action KURZBEFEHL, nicht aus den Letzten Apps und nur, wenn das Extra genau ein Wert aus
     *  KURZBEFEHLE ist. Gemerkt wird die Konstante aus der Liste, nie der Text aus dem Intent (die Activity ist exportiert, jede App kann sie starten).
     *  Alles andere wird ohne Meldung übergangen. */
    private void kurzbefehlMerken(Intent i) {
        if (i == null || !KURZBEFEHL.equals(i.getAction()) || (i.getFlags() & Intent.FLAG_ACTIVITY_LAUNCHED_FROM_HISTORY) != 0) {
            return;
        }
        String wert;
        try {
            wert = i.getStringExtra(KURZBEFEHL_EXTRA);
        } catch (RuntimeException e) {                    // kaputtes Paket einer fremden App
            return;
        }
        for (String fest : KURZBEFEHLE) {
            if (fest.equals(wert)) {
                kurzbefehlOffen = fest;
            }
        }
    }

    /** Ruft in der geladenen Seite kurzbefehl("<id>") auf, genau einmal je gemerktem Kurzbefehl. Fehlt die Funktion in der Oberfläche, passiert nichts. */
    private void kurzbefehlAusfuehren() {
        if (kurzbefehlOffen == null || !seiteGeladen) {
            return;
        }
        String fest = kurzbefehlOffen;
        kurzbefehlOffen = null;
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

    /** Gibt die Kamera frei oder lehnt ab, je nach Antwort der Person; ein erteiltes Recht für Benachrichtigungen holt eine fällige Erinnerung nach;
     *  die Antwort zum eigenen Netz geht als Wahrheitswert an die Seite. */
    @Override
    public void onRequestPermissionsResult(int anfrage, String[] rechte, int[] ergebnis) {
        super.onRequestPermissionsResult(anfrage, rechte, ergebnis);
        if (anfrage == KAMERA && kameraAnfrage != null) {
            if (ergebnis.length > 0 && ergebnis[0] == PackageManager.PERMISSION_GRANTED) {
                kameraAnfrage.grant(new String[]{PermissionRequest.RESOURCE_VIDEO_CAPTURE});
            } else {
                kameraAnfrage.deny();
            }
            kameraAnfrage = null;
        }
        if (anfrage == LOKALES_NETZ_ANFRAGE) {
            boolean erteilt = ergebnis.length > 0 && ergebnis[0] == PackageManager.PERMISSION_GRANTED;
            lokalesNetzMelden(erteilt);
        }
        if (anfrage == MELDUNGEN && ergebnis.length > 0 && ergebnis[0] == PackageManager.PERMISSION_GRANTED) {
            Erinnerung.nachholen(getApplicationContext());            // der Alarm kam womöglich, während der Dialog offen war
        }
    }

    /** Öffnet die Ordnerauswahl des Geräts für den Cloud-Ordner. */
    private void ordnerWaehlen() {
        startActivityForResult(new Intent(Intent.ACTION_OPEN_DOCUMENT_TREE), ORDNER_WAEHLEN);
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
        } else if (anfrage == DATEI_SPEICHERN && uri != null && zuSpeichern != null) {
            final String quelle = zuSpeichern;
            new Thread(() -> speichern(quelle, uri), "speichern").start();
        } else if (anfrage == ORDNER_WAEHLEN && uri != null) {
            getContentResolver().takePersistableUriPermission(uri, Intent.FLAG_GRANT_READ_URI_PERMISSION | Intent.FLAG_GRANT_WRITE_URI_PERMISSION);
            SharedPreferences e = getSharedPreferences(EINSTELLUNGEN, MODE_PRIVATE);
            e.edit().putString(ORDNER, uri.toString()).apply();
            Wolke.vergessen(this);
            if (start != null) {                          // nach einem Neuaufbau läuft der Start-Faden noch: er liest die Wahl selbst nach
                start.callAttr("ziel_setzen", Wolke.uebergabe(this).getPath(), Wolke.art(uri.toString()));
            }
            Toast.makeText(this, R.string.ordner_verbunden, Toast.LENGTH_SHORT).show();
            web.reload();
        }
    }

    /** Eine Datei der eigenen App (Export, Sicherung) an den Ort schreiben, den die Person gewählt hat. */
    private void speichern(String quelle, Uri ziel) {
        boolean gut = false;
        try {
            HttpURLConnection v = (HttpURLConnection) new URL(quelle).openConnection();
            v.setRequestProperty("Cookie", "ho_zugang=" + zugang);
            try (InputStream ein = v.getInputStream(); OutputStream aus = getContentResolver().openOutputStream(ziel, "wt")) {
                kopieren(ein, aus);
                gut = v.getResponseCode() == 200;
            } finally {
                v.disconnect();
            }
        } catch (IOException | RuntimeException e) {
            Log.w(TAG, "Speichern fehlgeschlagen: " + e.getClass().getSimpleName());
        }
        final int text = gut ? R.string.gespeichert : R.string.nicht_gespeichert;
        runOnUiThread(() -> Toast.makeText(this, text, Toast.LENGTH_SHORT).show());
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
        byte[] puffer = new byte[65536];
        for (int n; (n = ein.read(puffer)) > 0; ) {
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
        if (web.canGoBack() && zurueck == null) {
            android.window.OnBackInvokedCallback schritt = () -> {
                if (web.canGoBack()) {
                    web.goBack();
                }
                zurueckAktualisieren();
            };
            verteiler.registerOnBackInvokedCallback(android.window.OnBackInvokedDispatcher.PRIORITY_DEFAULT, schritt);
            zurueck = schritt;
        } else if (!web.canGoBack() && zurueck != null) {
            verteiler.unregisterOnBackInvokedCallback((android.window.OnBackInvokedCallback) zurueck);
            zurueck = null;
        }
    }

    /** Zurück-Taste bis Android 12: erst im WebView zurück, sonst die App verlassen. */
    @Override
    public void onBackPressed() {
        if (web != null && web.canGoBack()) {             // ohne WebView (zu alt) steht nur die Meldung
            web.goBack();
        } else {
            super.onBackPressed();
        }
    }
}
