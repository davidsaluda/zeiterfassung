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

import com.chaquo.python.Python;
import com.chaquo.python.android.AndroidPlatform;

import java.io.File;
import java.io.FileInputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.lang.ref.WeakReference;
import java.util.HashSet;
import java.util.Set;
import java.util.concurrent.atomic.AtomicBoolean;

/**
 * Selbst-Update der Android-Fassung (Auftrag 08.12.2026, Schnittstelle U in tasks/schnittstelle-update.md): übergibt die APK, die daten/update.py
 * geladen und per Signatur geprüft hat (handy_start.update_pfad), an den PackageInstaller. Laden, Größe und Signatur prüft allein Python; die Hülle
 * prüft zusätzlich Paketname und Zertifikat gegen die laufende App. Ab Android 12 ohne Rückfrage (nach der einmaligen Erlaubnis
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
    /** Kein Status von Android, sondern die Hülle lehnt ab (anderes Zertifikat, Datei unlesbar): Python zeigt den festen Text „android“. */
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
            try (PackageInstaller.Session s = installer.openSession(nummer)) {
                try (InputStream ein = new FileInputStream(datei); OutputStream aus = s.openWrite(SESSION_DATEI, 0, datei.length())) {
                    MainActivity.kopieren(ein, aus);
                    s.fsync(aus);
                }
                // veränderlich, weil Android Status und Bestätigungs-Intent einträgt; explizit an den nicht exportierten Empfänger
                PendingIntent rueck = PendingIntent.getBroadcast(c, nummer, new Intent(c, Ergebnis.class), PendingIntent.FLAG_MUTABLE | PendingIntent.FLAG_UPDATE_CURRENT);
                s.commit(rueck.getIntentSender());
            }
            Log.i(TAG, "Update an Android übergeben");
        } catch (IOException | RuntimeException e) {
            Log.w(TAG, "Update nicht übergeben: " + e.getClass().getSimpleName());
            if (nummer >= 0) {
                installer.abandonSession(nummer);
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
