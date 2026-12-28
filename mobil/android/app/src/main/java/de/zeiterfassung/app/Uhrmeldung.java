// Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
package de.zeiterfassung.app;

import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.content.Context;
import android.content.Intent;
import android.graphics.drawable.Icon;
import android.os.Build;

import java.util.regex.Pattern;

/**
 * Benachrichtigung, solange die Stempeluhr läuft (Bedienung 16.12.2026): leise (eigener Kanal, niedrige Wichtigkeit), nicht wegwischbar, mit Ort, Beginn,
 * laufender Zeit (zählt das System selbst), „Soll um“ und den Knöpfen Gehen und Pause. Die Knöpfe öffnen die App mit den festen Kurzbefehlen wie das Widget;
 * gebucht wird nur in der Seite. Kein Dienst im Vordergrund und kein neues Recht: Sie nutzt das Recht für Benachrichtigungen der Erinnerung und kommt nur,
 * wenn es erteilt ist und der Schalter in der App an ist. Den Stand liest sie aus dem, was die Seite dem Widget meldet (Widget.uhrSetzen).
 */
final class Uhrmeldung {
    /** Eigene Kennung, nicht die der Erinnerung „Gehen vergessen?“ (Erinnerung.MELDUNG_ID). */
    static final int MELDUNG_ID = 2;
    /** Hinweis „die Uhr läuft auch hier“ (fremd): eigene Kennung, damit er die laufende Meldung nicht ersetzt. */
    static final int FREMD_ID = 3;
    /** Längster Gerätename im Hinweis (wie GERAET_NAME_MAX im Python-Kern); die Uhrzeit nur als hh:mm. */
    private static final int NAME_MAX = 40;
    private static final Pattern UHRZEIT = Pattern.compile("([01]\\d|2[0-3]):[0-5]\\d");
    private static final String KANAL = "uhr_laeuft";
    /** Request-Codes der beiden Knöpfe und des Tippens; die Widget-Knöpfe nutzen Ressourcen-Kennungen, die nie so klein sind. */
    private static final int OEFFNEN = 1, GEHEN = 2, PAUSE = 3;

    private Uhrmeldung() {
    }

    /** Zeigt oder erneuert die Benachrichtigung, wenn die Uhr läuft, der Schalter an ist und Benachrichtigungen erlaubt sind; sonst nimmt sie sie weg.
     *  Mehrfach aufrufen ist harmlos: gleiche Kennung, kein Ton (niedrige Wichtigkeit, nur einmal melden). */
    static void zeichnen(Context c) {
        NotificationManager m = c.getSystemService(NotificationManager.class);
        long beginn = Widget.beginn(c);
        int ort = Widget.ort(c);
        if (beginn <= 0 || ort < 0 || !Widget.meldungAn(c) || !m.areNotificationsEnabled()) {
            m.cancel(MELDUNG_ID);
            m.cancel(FREMD_ID);                             // der Hinweis „läuft auch hier“ stimmt nach Gehen nicht mehr
            return;
        }
        // wie das App-Symbol (MAIN/LAUNCHER): eine offene App kommt nach vorn, statt eine zweite Activity zu stapeln
        Intent app = new Intent(c, MainActivity.class).setAction(Intent.ACTION_MAIN).addCategory(Intent.CATEGORY_LAUNCHER);
        Notification.Builder b = Build.VERSION.SDK_INT >= 26 ? new Notification.Builder(c, kanal(c, m)) : new Notification.Builder(c).setPriority(Notification.PRIORITY_LOW);
        b.setSmallIcon(R.drawable.meldung_symbol)
                .setContentTitle(c.getString(R.string.widget_seit, c.getString(Widget.ORT_TEXTE[ort]), Widget.seit(c, beginn)))
                .setWhen(beginn).setShowWhen(true).setUsesChronometer(true)
                .setOngoing(true).setOnlyAlertOnce(true)
                .setContentIntent(PendingIntent.getActivity(c, OEFFNEN, app, PendingIntent.FLAG_IMMUTABLE))
                .addAction(knopf(c, R.string.kurzbefehl_gehen, Widget.kurzbefehl(c, GEHEN, "gehen")))
                .addAction(knopf(c, R.string.kurzbefehl_pause, Widget.kurzbefehl(c, PAUSE, "pause")));
        long soll = Widget.soll(c);
        if (soll > 0) {
            b.setContentText(c.getString(R.string.widget_soll, Widget.seit(c, soll)));
        }
        m.notify(MELDUNG_ID, b.build());
    }

    /** Einmal je Uhr (die Seite merkt sich die Kennung): „Kommen um hh:mm auf <Gerät> – die Uhr läuft auch hier“, wenn der Sync eine Uhr eines anderen
     *  Geräts übernommen hat. Gleicher leiser Kanal, wegwischbar; nur mit Schalter an und erlaubten Benachrichtigungen. seit muss hh:mm sein; ein
     *  leerer, zu langer Name oder einer mit Steuerzeichen wird „einem anderen Gerät“. Ein Tipp öffnet die App. */
    static void fremd(Context c, String seit, String name) {
        NotificationManager m = c.getSystemService(NotificationManager.class);
        if (seit == null || !UHRZEIT.matcher(seit).matches() || !Widget.meldungAn(c) || !m.areNotificationsEnabled()) {
            return;
        }
        boolean gueltig = name != null && !name.trim().isEmpty() && name.length() <= NAME_MAX && !name.matches("(?s).*\\p{Cntrl}.*");
        String geraet = gueltig ? name.trim() : c.getString(R.string.uhrmeldung_fremd_geraet);
        Intent app = new Intent(c, MainActivity.class).setAction(Intent.ACTION_MAIN).addCategory(Intent.CATEGORY_LAUNCHER);
        Notification.Builder b = Build.VERSION.SDK_INT >= 26 ? new Notification.Builder(c, kanal(c, m)) : new Notification.Builder(c).setPriority(Notification.PRIORITY_LOW);
        b.setSmallIcon(R.drawable.meldung_symbol)
                .setContentTitle(c.getString(R.string.uhrmeldung_fremd, seit, geraet))
                .setAutoCancel(true).setOnlyAlertOnce(true)
                .setContentIntent(PendingIntent.getActivity(c, OEFFNEN, app, PendingIntent.FLAG_IMMUTABLE));
        m.notify(FREMD_ID, b.build());
    }

    /** Ein Knopf der Benachrichtigung mit festem Text aus strings.xml, ohne eigenes Symbol. */
    private static Notification.Action knopf(Context c, int text, PendingIntent ziel) {
        return new Notification.Action.Builder((Icon) null, c.getString(text), ziel).build();
    }

    /** Legt den leisen Kanal an (ab Android 8, mehrfach anlegen ändert nichts) und gibt seine Kennung zurück. */
    private static String kanal(Context c, NotificationManager m) {
        m.createNotificationChannel(new NotificationChannel(KANAL, c.getString(R.string.uhrmeldung_kanal), NotificationManager.IMPORTANCE_LOW));
        return KANAL;
    }
}
