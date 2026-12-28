// Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
package de.zeiterfassung.app;

import android.app.AlarmManager;
import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;
import android.os.Build;
import android.os.SystemClock;

import com.chaquo.python.PyObject;
import com.chaquo.python.Python;
import com.chaquo.python.android.AndroidPlatform;

import java.io.File;

import java.text.SimpleDateFormat;
import java.util.Date;
import java.util.Locale;
import java.util.concurrent.Callable;
import java.util.concurrent.atomic.AtomicReference;

/**
 * Benachrichtigung „Gehen vergessen?“ (Debugging 29.11.2026): Läuft die Stempeluhr nach dem Ende der Regelarbeitszeit, erinnert die App daran, auch wenn
 * sie geschlossen ist. Die Regel rechnet allein die Seite (stempeluhr.js erinnerungMelden, wie die Rückfrage der Web-App); die Hülle plant nur den
 * gemeldeten Zeitpunkt (genau mit dem Recht für exakte Alarme, sonst wie bisher ungenau) und zeigt feste Texte aus strings.xml. Netz nur im kalten Prozess, zu den eigenen Sync-Zielen (vor_erinnerung).
 * Je Zeitpunkt zeigt sie einmal (GEZEIGT): Nach Neustart des Geräts oder neuer Version plant sie einen noch nicht gezeigten Zeitpunkt von heute neu,
 * und ein später erteiltes Recht holt eine fällige Erinnerung nach.
 */
public class Erinnerung extends BroadcastReceiver {
    private static final String ZEITPUNKT = "erinnerung_zeitpunkt", GEZEIGT = "erinnerung_gezeigt", KANAL = "gehen_vergessen";
    static final int MELDUNG_ID = 1;
    private static final long MINUTE_MS = 60_000L;
    /** Fenster des Alarms ohne Recht für exakte Alarme: ab Android 12 das kürzeste, das AlarmManager.setWindow ohne dieses Recht zulässt. */
    private static final long FENSTER_MS = 10 * MINUTE_MS;
    /** Kennungen der beiden Alarme: GENAU (exakt oder im Fenster) und RUHE (ungenau, kommt auch im Tiefschlaf). */
    private static final int GENAU = 0, RUHE = 1;
    /** Ein Zeitpunkt weiter weg gilt als kaputt (die Seite meldet höchstens das Ende des heutigen Tages). */
    private static final long SPIELRAUM_MS = 2 * 24 * 60 * MINUTE_MS;
    private static final String TAG_FORMAT = "yyyyMMdd";
    /** Gesamtfrist ab onReceive für Start von Python, Warten auf die Startsperre und Sync (Fund 10): unter den 10 s, die Android einem Empfänger lässt.
     *  Danach erinnert die App wie ohne Sync; der Sync-Faden läuft im Hintergrund zu Ende, solange der Prozess lebt. */
    static final long GESAMT_FRIST_MS = 9_000L;

    /** Zuletzt in diesem Prozess geplanter Zeitpunkt (-1: noch keiner). Ein neuer Prozess plant neu (Neustart und „Beenden erzwingen“ löschen Alarme). */
    private static long geplant = -1;

    /** Nimmt den Zeitpunkt von der eigenen Seite an (ms seit 1970; 0 oder unplausibel = keine Erinnerung) und plant oder löscht den Alarm.
     *  Nur bei Änderung, denn die Seite meldet bei jeder Anzeige. Ein vergangener Zeitpunkt löst den Alarm gleich aus, aber nur, wenn er noch nicht
     *  gezeigt wurde (sonst käme die Benachrichtigung bei jedem Öffnen der App noch einmal). Bei 0 verschwinden eine gezeigte Benachrichtigung und der Merker GEZEIGT. */
    static synchronized void planen(Context c, long zeitpunkt) {
        long jetzt = System.currentTimeMillis();
        long neu = Math.abs(zeitpunkt - jetzt) <= SPIELRAUM_MS ? zeitpunkt : 0;
        if (neu == geplant) {
            return;
        }
        geplant = neu;
        SharedPreferences.Editor e = einstellungen(c).edit().putLong(ZEITPUNKT, neu);
        if (neu == 0) {
            e.remove(GEZEIGT);                            // gegangen: eine neue Uhr am selben Tag hat denselben Zeitpunkt und erinnert wieder
        }
        e.apply();
        if (neu == 0) {
            AlarmManager a = c.getSystemService(AlarmManager.class);
            a.cancel(alarm(c, GENAU));
            a.cancel(alarm(c, RUHE));
            c.getSystemService(NotificationManager.class).cancel(MELDUNG_ID);
        } else if (neu > jetzt || gezeigt(c) != neu) {
            wecken(c, neu);
        }
    }

    /** Nach Neustart des Geräts oder neuer Version (Alarme sind dann weg): den gemerkten Zeitpunkt neu planen, wenn die Uhr läuft, er noch nicht
     *  gezeigt wurde und heute oder später liegt (eine Uhr von gestern meldet die Seite nicht mehr; dafür fragt die App beim Öffnen). */
    static void neuPlanen(Context c) {
        long z = geplanterZeitpunkt(c);
        if (z > 0 && gezeigt(c) != z && Widget.beginn(c) > 0 && heuteOderSpaeter(z)) {
            wecken(c, z);
        }
    }

    /** Das Recht für Benachrichtigungen wurde gerade erteilt: eine schon fällige, noch nicht gezeigte Erinnerung sofort zeigen. */
    static void nachholen(Context c) {
        long z = geplanterZeitpunkt(c);
        if (z > 0 && z <= System.currentTimeMillis() && gezeigt(c) != z && Widget.beginn(c) > 0 && Widget.ort(c) >= 0) {
            zeigen(c);
        }
    }

    /** Neustart, neue Version (dann auch die Benachrichtigung der laufenden Uhr neu zeigen) oder der eigene Alarm (ohne Action). Gezeigt wird nur, wenn noch eine Erinnerung geplant ist (ein Broadcast kann das
     *  Löschen überholen), die Uhr läuft und der Dienst dieses Prozesses, falls er läuft, nichts anderes weiß (Gehen auf einem anderen Gerät, per Sync).
     *  Läuft kein Dienst (kalter Prozess, nur der Alarm hat die App geweckt), synchronisiert erst ein eigener Faden (kaltSynchronisieren), dann entscheidet sein Stand. */
    @Override
    public void onReceive(Context c, Intent i) {
        String aktion = i.getAction();
        if (AlarmManager.ACTION_SCHEDULE_EXACT_ALARM_PERMISSION_STATE_CHANGED.equals(aktion)) {
            neuPlanen(c);                                 // Recht erteilt: GENAU ersetzt das Fenster sofort (Entzug beendet die App und löscht alle Alarme; der nächste Start plant neu)
        } else if (Intent.ACTION_BOOT_COMPLETED.equals(aktion) || Intent.ACTION_MY_PACKAGE_REPLACED.equals(aktion)) {
            neuPlanen(c);
            Uhrmeldung.zeichnen(c);                       // Neustart und neue Version nehmen Benachrichtigungen weg; die Uhr läuft laut letztem Stand weiter
        } else if (aktion == null && geplanterZeitpunkt(c) > 0 && gezeigt(c) != geplanterZeitpunkt(c) && Widget.beginn(c) > 0 && Widget.ort(c) >= 0) {
            Boolean dienst = uhrLaeuftLautDienst();
            if (dienst != null) {
                if (dienst) {
                    zeigen(c);
                }
                return;
            }
            long anfang = SystemClock.elapsedRealtime();
            PendingResult offen = goAsync();                // Python und Sync dauern zu lange für den Haupt-Faden
            Context app = c.getApplicationContext();
            new Thread(() -> {
                try {
                    AtomicReference<Boolean> stand = new AtomicReference<>();
                    Thread sync = new Thread(() -> stand.set(kaltSynchronisieren(app)), "erinnerung-sync");
                    sync.setDaemon(true);
                    sync.start();
                    // die Frist zählt ab onReceive, auch die Zeit, in der der Start der App die Startsperre hält
                    sync.join(Math.max(1, GESAMT_FRIST_MS - (SystemClock.elapsedRealtime() - anfang)));
                    if (!Boolean.FALSE.equals(stand.get()) && geplanterZeitpunkt(app) > 0 && gezeigt(app) != geplanterZeitpunkt(app)) {    // beim Sync kann die App gelöscht haben; der andere Alarm kann während des Syncs gezeigt haben
                        zeigen(app);
                    }
                } catch (InterruptedException e) {
                    Thread.currentThread().interrupt();
                } finally {
                    offen.finish();
                }
            }, "erinnerung").start();
        }
    }

    /** Kalter Prozess: startet Python (unter derselben Sperre wie der Start der App) und synchronisiert einmal ohne Eingabe (handy_start.vor_erinnerung,
     *  höchstens VOR_ERINNERUNG_FRIST). Rückgabe: läuft die Uhr laut Datenbank; null bei Fehler oder überschrittener Frist (dann erinnern wie bisher). */
    private static Boolean kaltSynchronisieren(Context c) {
        try {
            synchronized (MainActivity.START_SPERRE) {
                if (!Python.isStarted()) {
                    Python.start(new AndroidPlatform(c));
                }
                PyObject modul = Python.getInstance().getModule("handy_start");
                String ordner = einstellungen(c).getString(MainActivity.ORDNER, "");
                Callable<Boolean> uebertragen = () -> Wolke.uebertragen(c, modul.callAttr("geraet").toString());
                PyObject laeuft = modul.callAttr("vor_erinnerung", new File(c.getFilesDir(), "daten").getPath(), new File(c.getFilesDir(), "web").getPath(),
                        ordner.isEmpty() ? "" : Wolke.uebergabe(c).getPath(), Wolke.art(ordner), uebertragen);
                return laeuft == null ? null : laeuft.toBoolean();
            }
        } catch (RuntimeException e) {                    // Python oder Datenbank nicht bereit: lieber erinnern
            return null;
        }
    }

    /** Stand der Uhr laut Dienst dieses Prozesses (handy_start.uhr_laeuft); null, wenn er nicht läuft (kalter Start durch den Alarm) oder nicht antwortet. */
    private static Boolean uhrLaeuftLautDienst() {
        try {
            if (!Python.isStarted()) {
                return null;
            }
            PyObject laeuft = Python.getInstance().getModule("handy_start").callAttr("uhr_laeuft");
            return laeuft == null ? null : laeuft.toBoolean();
        } catch (RuntimeException e) {                    // Datenbank gerade nicht lesbar: lieber erinnern
            return null;
        }
    }

    /** Stellt die Erinnerung auf den Zeitpunkt z (30.11.2026; vorher nur setAndAllowWhileIdle, das bis zu einer Stunde später kam).
     *  GENAU: exakt, wo es ohne Recht geht (bis Android 11) oder das Recht SCHEDULE_EXACT_ALARM besteht (27.12.2026; wird es zwischen Abfrage und Stellen
     *  entzogen, fängt der Rückfall die SecurityException), sonst im Fenster FENSTER_MS.
     *  Das Fenster ruht im Tiefschlaf (Doze), darum zusätzlich RUHE, ungenau, aber auch dann. Der spätere der beiden zeigt nichts (GEZEIGT, onReceive).
     *  RUHE steht zuerst, damit er auch bleibt, wenn das Stellen des genauen Alarms scheitert. */
    private static void wecken(Context c, long z) {
        AlarmManager a = c.getSystemService(AlarmManager.class);
        a.setAndAllowWhileIdle(AlarmManager.RTC_WAKEUP, z, alarm(c, RUHE));
        if (Build.VERSION.SDK_INT < 31 || a.canScheduleExactAlarms()) {
            try {
                a.setExactAndAllowWhileIdle(AlarmManager.RTC_WAKEUP, z, alarm(c, GENAU));
                return;
            } catch (SecurityException e) {              // Recht zwischen Abfrage und Stellen entzogen: Fenster wie ohne Recht
            }
        }
        a.setWindow(AlarmManager.RTC_WAKEUP, z, FENSTER_MS, alarm(c, GENAU));
    }

    /** Fehlt das Recht für genaue Alarme (nur ab Android 12 gibt es die Frage; davor immer false)? Die Oberfläche zeigt dann den Hinweis in den Einstellungen. */
    static boolean genauFehlt(Context c) {
        return Build.VERSION.SDK_INT >= 31 && !c.getSystemService(AlarmManager.class).canScheduleExactAlarms();
    }

    /** Ein Alarm der Erinnerung (kennung GENAU oder RUHE): unveränderlich, ohne Action, nur an diesen Empfänger. */
    private static PendingIntent alarm(Context c, int kennung) {
        return PendingIntent.getBroadcast(c, kennung, new Intent(c, Erinnerung.class), PendingIntent.FLAG_IMMUTABLE | PendingIntent.FLAG_UPDATE_CURRENT);
    }

    /** Liegt z heute (Ortszeit) oder später? */
    private static boolean heuteOderSpaeter(long z) {
        SimpleDateFormat tag = new SimpleDateFormat(TAG_FORMAT, Locale.GERMANY);
        return z > System.currentTimeMillis() || tag.format(new Date(z)).equals(tag.format(new Date()));
    }

    /** Zeigt die Benachrichtigung mit Beginn, Ort und Ende der Regelarbeitszeit; Tippen öffnet die App (dort fragt die Seite „Gehen vergessen?“).
     *  Ohne erlaubte Benachrichtigungen (Android 13+ abgelehnt oder in den Einstellungen aus) passiert nichts. Gesperrt und mit eigener Prüfung von GEZEIGT:
     *  Im kalten Prozess laufen für GENAU und RUHE zwei Fäden (kaltSynchronisieren), die sonst beide zeigten. */
    private static synchronized void zeigen(Context c) {
        NotificationManager m = c.getSystemService(NotificationManager.class);
        if (!m.areNotificationsEnabled() || gezeigt(c) == geplanterZeitpunkt(c)) {
            return;
        }
        int[] orte = {R.string.kurzbefehl_kommen_ho_kurz, R.string.kurzbefehl_kommen_dst_kurz};      // gleiche Folge wie Widget.ORTE
        long ende = geplanterZeitpunkt(c) - MINUTE_MS;
        String text = c.getString(R.string.erinnerung_text, Widget.seit(c, Widget.beginn(c)), c.getString(orte[Widget.ort(c)]),
                Widget.format(c, "HH:mm").format(new Date(ende)));
        // wie das App-Symbol (MAIN/LAUNCHER): eine offene App kommt nach vorn, statt eine zweite Activity zu stapeln
        Intent app = new Intent(c, MainActivity.class).setAction(Intent.ACTION_MAIN).addCategory(Intent.CATEGORY_LAUNCHER);
        Notification.Builder b = android.os.Build.VERSION.SDK_INT >= 26 ? new Notification.Builder(c, kanal(c, m)) : new Notification.Builder(c);
        b.setSmallIcon(R.drawable.meldung_symbol).setContentTitle(c.getString(R.string.erinnerung_titel)).setContentText(text)
                .setStyle(new Notification.BigTextStyle().bigText(text)).setAutoCancel(true)
                .setContentIntent(PendingIntent.getActivity(c, 0, app, PendingIntent.FLAG_IMMUTABLE));
        m.notify(MELDUNG_ID, b.build());
        long z = geplanterZeitpunkt(c);
        einstellungen(c).edit().putLong(GEZEIGT, z).apply();
    }

    /** Gemerkter Zeitpunkt der Erinnerung in ms seit 1970 (0: keine geplant). */
    private static long geplanterZeitpunkt(Context c) {
        return einstellungen(c).getLong(ZEITPUNKT, 0);
    }

    /** Zeitpunkt, zu dem zuletzt eine Benachrichtigung gezeigt wurde (0: noch keine). */
    private static long gezeigt(Context c) {
        return einstellungen(c).getLong(GEZEIGT, 0);
    }

    /** Einstellungen der Hülle (dieselbe Datei wie Widget und Ordnerwahl, nicht in der Sicherung). */
    private static SharedPreferences einstellungen(Context c) {
        return c.getSharedPreferences(MainActivity.EINSTELLUNGEN, Context.MODE_PRIVATE);
    }

    /** Legt den Kanal der Erinnerung an (ab Android 8, mehrfach anlegen ändert nichts) und gibt seine Kennung zurück. */
    private static String kanal(Context c, NotificationManager m) {
        m.createNotificationChannel(new NotificationChannel(KANAL, c.getString(R.string.erinnerung_kanal), NotificationManager.IMPORTANCE_DEFAULT));
        return KANAL;
    }
}
