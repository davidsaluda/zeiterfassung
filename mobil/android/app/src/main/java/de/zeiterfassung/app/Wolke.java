// Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
package de.zeiterfassung.app;

import android.content.ContentResolver;
import android.content.Context;
import android.content.SharedPreferences;
import android.database.Cursor;
import android.net.Uri;
import android.provider.DocumentsContract;
import android.provider.DocumentsContract.Document;
import android.util.Log;

import java.io.File;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.util.HashMap;
import java.util.Map;
import java.util.regex.Pattern;

/**
 * Überträgt die verschlüsselten Dateien (.zsich) zwischen dem Übergabe-Ordner im App-Speicher und dem Ordner, den die Person über die
 * Ordnerauswahl des Geräts gewählt hat (zum Beispiel in Google Drive). Die App greift nur auf diesen einen Ordner zu, über die Schnittstelle
 * des Geräts; sie öffnet selbst keine Verbindung und braucht kein Konto.
 *
 * Regeln: Eigene Dateien (Sicherungen dieses Geräts, eigene Sync-Datei) gehen hinauf, und was lokal aufgeräumt wurde, verschwindet auch im
 * Ordner. Dateien anderer Geräte kommen herunter; entfernt die App eine fremde Sync-Datei (Gerät entfernen) und hat das andere Gerät sie seitdem nicht
 * geändert, verschwindet sie auch im Ordner. Andere Dateien im Ordner fasst die App nicht an.
 */
final class Wolke {
    private static final String TAG = "Zeiterfassung";
    private static final String MERKER = "wolke";
    private static final Pattern SICHERUNG = Pattern.compile("zeiterfassung-\\d{4}-\\d{2}-\\d{2}_\\d{6}-([0-9a-f]{6})(-\\d{1,3})?\\.zsich");
    private static final Pattern SYNC_DATEI = Pattern.compile("abgleich-([0-9a-f]{16})\\.zsich");
    /** Endung der Hilfsdatei beim Hochladen (Fund 11): andere Geräte lesen nur fertige Dateien, die Muster oben passen nicht auf sie. */
    static final String TEIL = ".teil";
    /** Größte Datei aus dem Ordner (Sicherheitsfund S2): gleicher Wert wie MAX_DATEI in app/daten/sicherung.py, größere füllten nur den Speicher. */
    static final long MAX_DATEI = 65L * 1024 * 1024;
    /** Merker für „Anbieter nennt keine Änderungszeit“ (null oder 0, beides erlaubt COLUMN_LAST_MODIFIED): gilt nie als unverändert, damit ein neuer Stand eines anderen Geräts trotzdem ankommt. Kompromiss: solche Dateien werden jeden Lauf neu geladen (bis MAX_DATEI), und ein lokal entferntes Gerät wird im Ordner nie gelöscht und kehrt zurück. */
    private static final String UNBEKANNT = "?";

    /** Nur statische Hilfen, keine Objekte. */
    private Wolke() {
    }

    /** Der Übergabe-Ordner im App-Speicher. */
    static File uebergabe(Context c) {
        return new File(c.getFilesDir(), "wolke");
    }

    /** Für die Anzeige: Ordner in Google Drive oder ein anderer Ordner. */
    static String art(String ordner) {
        return ordner.contains("com.google.android.apps.docs") ? "drive" : "lokal";
    }

    /** Nach einem Ordnerwechsel: gemerkte Zeitstempel verwerfen, alles wird neu verglichen. */
    static void vergessen(Context c) {
        c.getSharedPreferences(MERKER, Context.MODE_PRIVATE).edit().clear().apply();
    }

    /** Gehört die Datei zu diesem Gerät (eigene Sicherung oder eigene Sync-Datei)? */
    private static boolean eigene(String name, String geraet) {
        java.util.regex.Matcher s = SICHERUNG.matcher(name), a = SYNC_DATEI.matcher(name);
        return (s.matches() && geraet.startsWith(s.group(1))) || (a.matches() && a.group(1).equals(geraet));
    }

    /** Lädt eine eigene Datei in den Ordner (Fund 11). Neue Datei: zuerst ganz unter name + TEIL, dann umbenennen (ohne Umbenennen beim Anbieter direkt
     *  schreiben); ein Abbruch hinterlässt so nie eine halbe Datei name. Vorhandene Datei alt: direkt überschreiben. Löschen und Umbenennen ginge nicht, denn
     *  ohne Datei im Ordner hielte ein anderes Gerät dieses für abgemeldet (sync.py zählt nur vorhandene Sync-Dateien), und renameDocument überschreibt
     *  nicht. Bricht das Überschreiben ab, bleibt die Datei bis zum nächsten Lauf abgeschnitten (wie vor Fund 11). */
    private static void hochladen(ContentResolver r, Uri wurzel, Uri alt, String name, File quelle) throws IOException {
        if (alt != null) {
            schreiben(r, quelle, alt);
            return;
        }
        Uri teil = anlegen(r, wurzel, name + TEIL);
        schreiben(r, quelle, teil);
        Uri fertig;
        try {
            fertig = DocumentsContract.renameDocument(r, teil, name);
        } catch (IOException | RuntimeException kannNicht) {        // Anbieter ohne Umbenennen
            fertig = null;
        }
        if (fertig == null) {
            DocumentsContract.deleteDocument(r, teil);
            schreiben(r, quelle, anlegen(r, wurzel, name));
        }
    }

    /** Legt im Ordner wurzel ein leeres Dokument name an. */
    private static Uri anlegen(ContentResolver r, Uri wurzel, String name) throws IOException {
        Uri neu = DocumentsContract.createDocument(r, wurzel, "application/octet-stream", name);
        if (neu == null) {
            throw new IOException("Datei nicht anlegbar");
        }
        return neu;
    }

    /** Schreibt die Datei quelle ganz in das Dokument ziel. */
    private static void schreiben(ContentResolver r, File quelle, Uri ziel) throws IOException {
        try (InputStream ein = new FileInputStream(quelle); OutputStream aus = r.openOutputStream(ziel, "wt")) {
            MainActivity.kopieren(ein, aus);
        }
    }

    /** Ist die Datei seit dem Herunterladen unverändert (gleiche, bekannte Änderungszeit)? */
    private static boolean unveraendert(String zeit, String gemerkt) {
        return !UNBEKANNT.equals(zeit) && zeit.equals(gemerkt);
    }

    /** Holt eine Datei eines anderen Geräts aus dem Ordner: erst fertig schreiben, dann umbenennen. Höchstens MAX_DATEI Bytes; bei einem Fehler
     *  bleibt keine Teil-Datei liegen. Fehler: IOException (zu groß, nicht lesbar, nicht ablegbar). */
    private static void herunterladen(ContentResolver r, Uri quelle, File ziel) throws IOException {
        File teil = new File(ziel.getPath() + TEIL);
        try {
            try (InputStream ein = r.openInputStream(quelle); OutputStream aus = new FileOutputStream(teil)) {
                MainActivity.kopieren(ein, aus, MAX_DATEI);
            }
            if (!teil.renameTo(ziel)) {
                throw new IOException("Datei nicht ablegbar");
            }
        } catch (IOException | RuntimeException e) {
            teil.delete();
            throw e;
        }
    }

    /** Hat ein anderes Gerät seine Sync-Datei aus dem Ordner entfernt (die wir einmal geholt haben), verschwindet auch die lokale Kopie; sonst bliebe das
     *  Gerät hier in der Liste. */
    private static void fremdeEntfernte(Map<String, File> hier, Map<String, String[]> fern, SharedPreferences merker, SharedPreferences.Editor neu) {
        for (Map.Entry<String, File> e : hier.entrySet()) {
            String name = e.getKey();
            if (SYNC_DATEI.matcher(name).matches() && !fern.containsKey(name) && merker.contains("ab:" + name) && e.getValue().delete()) {
                neu.remove("ab:" + name);
            }
        }
    }

    /** Ein Durchgang in beide Richtungen. Liefert false, wenn etwas nicht übertragen werden konnte (kein Netz, Ordner entfernt); die App meldet
     *  die Sicherung dann als fehlgeschlagen. Die Daten der App bleiben in jedem Fall, wie sie sind. */
    static synchronized boolean uebertragen(Context c, String geraet) {
        String ordner = c.getSharedPreferences(MainActivity.EINSTELLUNGEN, Context.MODE_PRIVATE).getString(MainActivity.ORDNER, "");
        if (ordner.isEmpty() || geraet.isEmpty()) {
            return true;
        }
        try {
            Uri baum = Uri.parse(ordner);
            ContentResolver r = c.getContentResolver();
            Uri wurzel = DocumentsContract.buildDocumentUriUsingTree(baum, DocumentsContract.getTreeDocumentId(baum));
            File lokal = uebergabe(c);
            if (!lokal.isDirectory() && !lokal.mkdirs()) {
                throw new IOException("Übergabe-Ordner fehlt");
            }
            SharedPreferences merker = c.getSharedPreferences(MERKER, Context.MODE_PRIVATE);
            SharedPreferences.Editor neu = merker.edit();
            Map<String, String[]> fern = new HashMap<>();            // Name -> {Dokument-Kennung, Änderungszeit}
            try (Cursor z = r.query(DocumentsContract.buildChildDocumentsUriUsingTree(baum, DocumentsContract.getTreeDocumentId(baum)),
                    new String[]{Document.COLUMN_DOCUMENT_ID, Document.COLUMN_DISPLAY_NAME, Document.COLUMN_LAST_MODIFIED, Document.COLUMN_SIZE}, null, null, null)) {
                if (z == null) {                                    // Anbieter antwortet nicht (App aus, abgestürzt): nicht als „Ordner leer“ werten
                    throw new IOException("Ordner nicht lesbar");
                }
                while (z.moveToNext()) {
                    String name = z.getString(1);
                    if (name != null && name.endsWith(TEIL) && eigene(name.substring(0, name.length() - TEIL.length()), geraet)) {
                        DocumentsContract.deleteDocument(r, DocumentsContract.buildDocumentUriUsingTree(baum, z.getString(0)));    // Rest eines abgebrochenen Hochladens
                    } else if (name != null && (SICHERUNG.matcher(name).matches() || SYNC_DATEI.matcher(name).matches())) {
                        if (!z.isNull(3) && z.getLong(3) > MAX_DATEI) {      // eine fremde Riesendatei hielte sonst Sicherung und Synchronisieren bei jedem Lauf auf (herunterladen bräche ab)
                            Log.w(TAG, "Zu große Datei im Ordner übersprungen");
                            continue;
                        }
                        fern.put(name, new String[]{z.getString(0), z.isNull(2) || z.getLong(2) == 0 ? UNBEKANNT : String.valueOf(z.getLong(2))});
                    }
                }
            }
            File[] dateien = lokal.listFiles();
            Map<String, File> hier = new HashMap<>();
            for (File f : dateien == null ? new File[0] : dateien) {
                if (SICHERUNG.matcher(f.getName()).matches() || SYNC_DATEI.matcher(f.getName()).matches()) {
                    hier.put(f.getName(), f);
                }
            }
            for (Map.Entry<String, File> e : hier.entrySet()) {        // eigene Dateien hinauf, wenn sie fehlen oder sich geändert haben
                String name = e.getKey();
                String stand = String.valueOf(e.getValue().lastModified());
                if (!eigene(name, geraet) || (fern.containsKey(name) && stand.equals(merker.getString("auf:" + name, "")))) {
                    continue;
                }
                hochladen(r, wurzel, fern.containsKey(name) ? DocumentsContract.buildDocumentUriUsingTree(baum, fern.get(name)[0]) : null, name, e.getValue());
                neu.putString("auf:" + name, stand);
            }
            for (Map.Entry<String, String[]> e : fern.entrySet()) {
                String name = e.getKey();
                Uri quelle = DocumentsContract.buildDocumentUriUsingTree(baum, e.getValue()[0]);
                if (eigene(name, geraet)) {
                    if (!hier.containsKey(name) && SICHERUNG.matcher(name).matches()) {
                        DocumentsContract.deleteDocument(r, quelle);    // lokal aufgeräumt: auch im Ordner entfernen
                        neu.remove("auf:" + name);
                    }
                } else if (SYNC_DATEI.matcher(name).matches() && !hier.containsKey(name) && unveraendert(e.getValue()[1], merker.getString("ab:" + name, null))) {
                    DocumentsContract.deleteDocument(r, quelle);    // lokal entfernt (Gerät entfernen), seit dem Herunterladen unverändert: auch im Ordner
                    neu.remove("ab:" + name);
                } else if (!hier.containsKey(name) || !unveraendert(e.getValue()[1], merker.getString("ab:" + name, ""))) {
                    herunterladen(r, quelle, new File(lokal, name));
                    neu.putString("ab:" + name, e.getValue()[1]);
                }
            }
            if (!fern.isEmpty()) {                                // ein leerer Ordner kann auch eine leere Antwort sein: dann nichts löschen
                fremdeEntfernte(hier, fern, merker, neu);
            }
            neu.apply();
            return true;
        } catch (IOException | RuntimeException e) {
            Log.w(TAG, "Übertragen in den Ordner fehlgeschlagen: " + e.getClass().getSimpleName());
            return false;
        }
    }
}
