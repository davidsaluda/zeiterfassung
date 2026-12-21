// Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
package de.zeiterfassung.app;

import android.app.Activity;
import android.app.PendingIntent;
import android.content.ActivityNotFoundException;
import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.content.pm.PackageInfo;
import android.content.pm.PackageInstaller;
import android.content.pm.PackageManager;
import android.content.pm.Signature;
import android.net.Uri;
import android.os.Build;
import android.provider.Settings;
import android.util.Log;

import com.chaquo.python.PyObject;
import com.chaquo.python.Python;
import com.chaquo.python.android.AndroidPlatform;

import java.io.File;
import java.io.FileInputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.lang.ref.WeakReference;
import java.nio.charset.StandardCharsets;
import java.security.DigestInputStream;
import java.security.GeneralSecurityException;
import java.security.KeyFactory;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;
import java.security.SignatureException;
import java.security.spec.InvalidKeySpecException;
import java.security.spec.X509EncodedKeySpec;
import java.util.List;
import java.util.HashSet;
import java.util.Set;
import java.util.concurrent.atomic.AtomicBoolean;

/**
 * Selbst-Update der Android-Fassung (Auftrag 08.12.2026, Schnittstelle U in tasks/schnittstelle-update.md): übergibt die APK, die daten/update.py
 * geladen und per Signatur geprüft hat (handy_start.update_pfad), an den PackageInstaller. Laden und Größe prüft Python; die Hülle prüft
 * Paketname und Zertifikat gegen die laufende App und vor dem Commit die Ed25519-Signatur über die SHA-256 genau der übergebenen Bytes
 * (Härtung H2, Entscheidung des Entwicklers 14.12.2026): Python immer, ab Android 13 zusätzlich java.security mit dem einkompilierten Schlüssel. Ab Android 12 ohne Rückfrage (nach der einmaligen Erlaubnis
 * „Unbekannte Apps installieren“), darunter fragt Android bei jedem Update (Beleg doku/update-beleg-0812). Die Seite reicht nie einen Pfad herein.
 */
final class Update {
    private static final String TAG = "Zeiterfassung";
    /** Ab Android 12 darf eine App sich ohne Rückfrage selbst aktualisieren (setRequireUserAction, dazu das Recht UPDATE_PACKAGES_WITHOUT_USER_ACTION). */
    static final int STILL_AB = 31;
    /** Die Erlaubnis „Unbekannte Apps installieren“ gilt ab Android 8 je App; darunter gilt die Einstellung des Geräts, und Android fragt selbst. */
    static final int ERLAUBNIS_AB = 26;
    /** Ab Android 9 kennt PackageInfo signingInfo (GET_SIGNING_CERTIFICATES); darunter nur das alte Feld signatures (GET_SIGNATURES). */
    static final int SIGNING_INFO_AB = 28;
    /** Ab Android 13 gibt es getParcelableExtra mit Typ; das alte ohne Typ ist dort veraltet. */
    static final int PARCELABLE_TYP_AB = 33;
    /** Ab Android 13 kann java.security Ed25519 prüfen; darunter prüft nur Python (daten/signatur.py) über dieselbe SHA-256. */
    static final int ED25519_AB = 33;
    /** Name des Signaturverfahrens in java.security. */
    static final String ED25519 = "Ed25519";
    /** Öffentlicher Schlüssel der Release-Signatur (32 Byte, hex), derselbe wie daten/update.OEFFENTLICH; Gleichheit sichert test_android_update_0812. */
    static final String OEFFENTLICH = "39bb2e3acaaa85cbfcf63086b0d285479af4cd8cefd0b0b0f84c48adf694be39";
    /** Notfall-Schlüssel für einen Schlüsselwechsel, derselbe wie daten/update.NOTFALL; leer heißt keiner (Gleichheit sichert test_android_update_0812). */
    static final String NOTFALL = "29a39c4e96e5716909f07e94c678ea7607038945f7bfaeec2829afbc591647a9";
    /** X.509-Kopf eines Ed25519-Schlüssels (RFC 8410), davor stehen die 32 Byte des Schlüssels. */
    private static final String X509_KOPF = "302a300506032b6570032100";
    /** Antwort von handy_start.update_signatur bei gültiger Signatur: Version, Dateiname, Signatur (hex), gültig bis (JJJJ-MM-TT oder leer). */
    private static final int ANGABEN = 4;
    /** Anfang der optionalen letzten Zeile der Nachricht, wie daten/update.GUELTIG_BIS. */
    static final String GUELTIG_BIS = "gueltig-bis";
    /** Erste Zeile der signierten Nachricht, wie daten/update.nachricht. */
    static final String NACHRICHT_KOPF = "zeiterfassung-update/1";
    /** Kein Status von Android, sondern die Hülle lehnt ab (anderes Zertifikat, ungültige Signatur, Datei unlesbar): Python zeigt den festen Text „android“. */
    static final int ABGELEHNT = PackageInstaller.STATUS_FAILURE;
    /** Name der Datei in der Session (beliebig, nur innerhalb der Session sichtbar). */
    private static final String SESSION_DATEI = "zeiterfassung.apk";
    /** Nur ein Lauf gleichzeitig (Start und Knopf „Jetzt installieren“ könnten sich überholen). */
    private static final AtomicBoolean LAEUFT = new AtomicBoolean();
    /** Die Activity, deren Seite das Ergebnis hört (schwach gehalten, damit keine beendete Activity hängen bleibt). */
    private static WeakReference<MainActivity> anzeige = new WeakReference<>(null);

    /** Nur statische Hilfen, keine Objekte. */
    private Update() {
    }

    /** Merkt die Activity, deren Seite das Ergebnis bekommt (MainActivity.updateGemeldet). */
    static void anzeigen(MainActivity a) {
        anzeige = new WeakReference<>(a);
    }

    /** true, wenn die App Pakete installieren darf: bis Android 7 immer (Android fragt selbst), ab Android 8 nur mit „Unbekannte Apps installieren“. */
    static boolean erlaubt(Context c) {
        return Build.VERSION.SDK_INT < ERLAUBNIS_AB || c.getPackageManager().canRequestPackageInstalls();
    }

    /** Öffnet die Einstellung „Unbekannte Apps installieren“ für diese App (ab Android 8; darunter gibt es sie nicht je App). */
    static void erlaubnisOeffnen(Activity a) {
        if (Build.VERSION.SDK_INT < ERLAUBNIS_AB) {
            return;
        }
        try {
            a.startActivity(new Intent(Settings.ACTION_MANAGE_UNKNOWN_APP_SOURCES, Uri.fromParts("package", a.getPackageName(), null)));
        } catch (ActivityNotFoundException e) {             // Gerät ohne diese Einstellungsseite
            Log.w(TAG, "Einstellung Unbekannte Apps nicht erreichbar");
        }
    }

    /** Übergibt die APK pfad (nur aus handy_start.update_pfad) an Android. Nie im Haupt-Faden aufrufen (schreibt das ganze Paket).
     *  Rückgabe: true, wenn ein Lauf übergeben wurde oder schon läuft; false ohne Paket oder ohne Erlaubnis. Prüffehler und Fehler beim
     *  Übergeben gehen als ABGELEHNT an melden, das Ergebnis von Android an Ergebnis. */
    static boolean installieren(Context c, String pfad) {
        if (pfad.isEmpty() || !erlaubt(c)) {
            return false;
        }
        if (!LAEUFT.compareAndSet(false, true)) {
            return true;
        }
        File datei = new File(pfad);
        if (!passt(c, datei)) {
            Log.w(TAG, "Update abgelehnt: Paket passt nicht zu dieser App");
            melden(c, ABGELEHNT);
            return true;
        }
        PackageInstaller installer = c.getPackageManager().getPackageInstaller();
        PackageInstaller.SessionParams p = new PackageInstaller.SessionParams(PackageInstaller.SessionParams.MODE_FULL_INSTALL);
        p.setAppPackageName(c.getPackageName());
        if (Build.VERSION.SDK_INT >= STILL_AB) {
            p.setRequireUserAction(PackageInstaller.SessionParams.USER_ACTION_NOT_REQUIRED);
        }
        int nummer = -1;
        try {
            nummer = installer.createSession(p);
            MessageDigest summe = MessageDigest.getInstance("SHA-256");
            try (PackageInstaller.Session s = installer.openSession(nummer)) {
                try (InputStream ein = new DigestInputStream(new FileInputStream(datei), summe); OutputStream aus = s.openWrite(SESSION_DATEI, 0, datei.length())) {
                    MainActivity.kopieren(ein, aus);
                    s.fsync(aus);
                }
                if (!signiert(hex(summe.digest()))) {     // Summe über genau die geschriebenen Bytes: ein Tausch der Datei nach der Prüfung wirkt nicht
                    throw new SignatureException("Signatur");
                }
                // veränderlich, weil Android Status und Bestätigungs-Intent einträgt; explizit an den nicht exportierten Empfänger
                PendingIntent rueck = PendingIntent.getBroadcast(c, nummer, new Intent(c, Ergebnis.class), PendingIntent.FLAG_MUTABLE | PendingIntent.FLAG_UPDATE_CURRENT);
                s.commit(rueck.getIntentSender());
            }
            Log.i(TAG, "Update an Android übergeben");
        } catch (IOException | GeneralSecurityException | RuntimeException e) {
            Log.w(TAG, "Update nicht übergeben: " + e.getClass().getSimpleName());
            if (nummer >= 0) {
                try {
                    installer.abandonSession(nummer);
                } catch (RuntimeException schonWeg) {          // die Session ist schon weg: melden muss trotzdem laufen, sonst bliebe LAEUFT gesetzt
                    Log.w(TAG, "Session nicht verworfen: " + schonWeg.getClass().getSimpleName());
                }
            }
            melden(c, ABGELEHNT);
        }
        return true;
    }

    /** Gehört die APK zu dieser App: gleicher Paketname und dieselben Signaturzertifikate wie die laufende App? Unlesbar oder ohne Zertifikat: false.
     *  Android lehnt ein anders signiertes Update ohnehin ab; die Hülle prüft vorher, damit kein fremdes Paket eine Session bekommt.
     *  Ab API 28 zuerst GET_SIGNING_CERTIFICATES, nur ohne Zertifikate im Archiv danach GET_SIGNATURES: Ob getPackageArchiveInfo auf API 28/29 signingInfo füllt, ist nicht belegt.
     *  Je Versuch lesen beide Seiten mit derselben Art; ohne Zertifikate passt nichts. */
    @SuppressWarnings("deprecation")
    static boolean passt(Context c, File datei) {
        PackageManager pm = c.getPackageManager();
        int[] arten = Build.VERSION.SDK_INT >= SIGNING_INFO_AB ? new int[]{PackageManager.GET_SIGNING_CERTIFICATES, PackageManager.GET_SIGNATURES}
                : new int[]{PackageManager.GET_SIGNATURES};
        for (int art : arten) {
            try {
                PackageInfo neu = pm.getPackageArchiveInfo(datei.getPath(), art);
                Set<String> fremd = neu == null ? new HashSet<>() : zertifikate(neu);
                if (!fremd.isEmpty()) {                       // nennt das Archiv Zertifikate, entscheidet dieser Versuch
                    Set<String> eigene = zertifikate(pm.getPackageInfo(c.getPackageName(), art));
                    return c.getPackageName().equals(neu.packageName) && eigene.equals(fremd);
                }
            } catch (PackageManager.NameNotFoundException | RuntimeException e) {
                Log.w(TAG, "Zertifikat nicht lesbar: " + e.getClass().getSimpleName());
            }
        }
        return false;
    }

    /** Gilt die Release-Signatur für das bereite Paket mit dieser SHA-256 (hex, von der Hülle über die geschriebenen Bytes gerechnet)?
     *  Python prüft immer (handy_start.update_signatur: None oder nicht genau ANGABEN Teile heißt nein); ab Android 13 prüft java.security dieselbe Nachricht zusätzlich mit dem
     *  einkompilierten Schlüssel. Fehlt Ed25519 im Gerät (Verfahren oder Schlüsselform), gilt die Python-Prüfung allein. Fehler: GeneralSecurityException (lehnt ab). */
    private static boolean signiert(String sha) throws GeneralSecurityException {
        PyObject angaben = Python.getInstance().getModule("handy_start").callAttr("update_signatur", sha);
        if (angaben == null) {
            return false;
        }
        List<PyObject> teile = angaben.asList();
        if (teile.size() != ANGABEN) {
            return false;
        }
        if (Build.VERSION.SDK_INT >= ED25519_AB) {
            String version = teile.get(0).toString();
            String datei = teile.get(1).toString();
            String bis = teile.get(3).toString();
            String nachricht = NACHRICHT_KOPF + "\n" + version + "\n" + datei + "\n" + sha + "\n";
            if (!bis.isEmpty()) {     // das Datum ist mitsigniert; Python hat den Ablauf schon geprüft
                nachricht += GUELTIG_BIS + " " + bis + "\n";
            }
            try {
                return ed25519(nachricht.getBytes(StandardCharsets.US_ASCII), bytes(teile.get(2).toString()));
            } catch (NoSuchAlgorithmException | InvalidKeySpecException e) {   // Gerät ohne Ed25519 (Verfahren oder Schlüsselform; der Schlüssel ist fest, also kein Angriffsweg): Python hat dieselbe Summe schon geprüft
                Log.i(TAG, "Ed25519 nicht verfügbar, Python-Prüfung gilt");
            }
        }
        return true;
    }

    /** Prüft sig (64 Byte) über nachricht mit den einkompilierten Schlüsseln OEFFENTLICH und NOTFALL (leer: übersprungen); einer genügt.
     *  Fehler: NoSuchAlgorithmException oder InvalidKeySpecException ohne Ed25519 im Gerät, sonst GeneralSecurityException (lehnt ab). */
    private static boolean ed25519(byte[] nachricht, byte[] sig) throws GeneralSecurityException {
        for (String schluessel : new String[] {OEFFENTLICH, NOTFALL}) {
            if (schluessel.isEmpty()) {
                continue;
            }
            java.security.Signature pruefer = java.security.Signature.getInstance(ED25519);
            pruefer.initVerify(KeyFactory.getInstance(ED25519).generatePublic(new X509EncodedKeySpec(bytes(X509_KOPF + schluessel))));
            pruefer.update(nachricht);
            if (pruefer.verify(sig)) {
                return true;
            }
        }
        return false;
    }

    /** Bytes als Kleinbuchstaben-Hex (wie Pythons hexdigest). */
    private static String hex(byte[] roh) {
        StringBuilder text = new StringBuilder(roh.length * 2);
        for (byte b : roh) {
            text.append(Character.forDigit((b >> 4) & 0xf, 16)).append(Character.forDigit(b & 0xf, 16));
        }
        return text.toString();
    }

    /** Hex-Text (gerade Länge; Konstanten dieser Klasse oder die Signatur aus Python) als Bytes. Fehler: NumberFormatException (lehnt ab). */
    private static byte[] bytes(String hex) {
        byte[] roh = new byte[hex.length() / 2];
        for (int i = 0; i < roh.length; i++) {
            roh[i] = (byte) Integer.parseInt(hex.substring(2 * i, 2 * i + 2), 16);
        }
        return roh;
    }

    /** Die Signaturzertifikate eines Pakets (leer, wenn Android keine nennt). */
    @SuppressWarnings("deprecation")
    private static Set<String> zertifikate(PackageInfo p) {
        Signature[] liste;
        if (Build.VERSION.SDK_INT >= SIGNING_INFO_AB && p.signingInfo != null) {
            liste = p.signingInfo.getApkContentsSigners();
        } else {
            liste = p.signatures;
        }
        Set<String> menge = new HashSet<>();
        for (Signature s : liste == null ? new Signature[0] : liste) {
            menge.add(s.toCharsString());
        }
        return menge;
    }

    /** Gibt den Status an Python (handy_start.update_ergebnis: fester Text, beim Abbrechen die Version merken) und an die Seite; danach darf ein neuer Lauf starten.
     *  Im kalten Prozess (nur der Empfänger lebt) startet Python unter derselben Sperre wie der Start der App. */
    private static void melden(Context c, int status) {
        try {
            synchronized (MainActivity.START_SPERRE) {
                if (!Python.isStarted()) {
                    Python.start(new AndroidPlatform(c.getApplicationContext()));
                }
            }
            Python.getInstance().getModule("handy_start").callAttr("update_ergebnis", new File(c.getFilesDir(), "daten").getPath(), status);
        } catch (RuntimeException e) {                        // ein nicht gemerktes Ergebnis darf die App nicht beenden
            Log.w(TAG, "Update-Ergebnis nicht gemerkt: " + e.getClass().getSimpleName());
        }
        LAEUFT.set(false);
        MainActivity a = anzeige.get();
        if (a != null) {
            a.updateGemeldet(status == PackageInstaller.STATUS_SUCCESS);
        }
    }

    /** Nimmt das Ergebnis des PackageInstallers an (nicht exportiert, nur der eigene PendingIntent). Braucht Android eine Bestätigung (bis Android 11
     *  immer), startet es den Dialog des Systems; alles andere geht an melden, in einem eigenen Faden (Python kann im kalten Prozess erst starten). */
    public static class Ergebnis extends BroadcastReceiver {
        /** Status aus dem Intent des PackageInstallers; nur Zahlen, Texte von Android gehen nirgends hin. */
        @Override
        @SuppressWarnings("deprecation")
        public void onReceive(Context c, Intent i) {
            int status = i.getIntExtra(PackageInstaller.EXTRA_STATUS, ABGELEHNT);
            Log.i(TAG, "Update: Status " + status);
            if (status == PackageInstaller.STATUS_PENDING_USER_ACTION) {
                Intent bestaetigen = Build.VERSION.SDK_INT >= PARCELABLE_TYP_AB ? i.getParcelableExtra(Intent.EXTRA_INTENT, Intent.class) : i.getParcelableExtra(Intent.EXTRA_INTENT);
                if (bestaetigen != null) {
                    LAEUFT.set(false);                    // verlässt die Person den Dialog ohne Antwort, kommt kein Status mehr: „Jetzt installieren“ geht dann wieder
                    c.startActivity(bestaetigen.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK));
                    return;
                }
                status = ABGELEHNT;
            }
            final int ende = status;
            PendingResult offen = goAsync();
            Context app = c.getApplicationContext();
            new Thread(() -> {
                try {
                    melden(app, ende);
                } finally {
                    offen.finish();
                }
            }, "update-ergebnis").start();
        }
    }
}
