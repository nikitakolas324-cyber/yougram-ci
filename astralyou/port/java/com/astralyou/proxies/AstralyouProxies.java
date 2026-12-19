/*

 This file is part of Astralyou, a derivative of exteraGram for Android.

 SPDX-License-Identifier: GPL-3.0-or-later

 Automatic proxy bootstrap: the client picks and enables a working MTProto proxy
 on its own, before the user ever reaches the login screen, so that registering
 without a VPN is possible.

 Entry point is AstralyouProxies.init(), called early from ApplicationLoader.

*/

package com.astralyou.proxies;

import android.content.SharedPreferences;
import android.net.Uri;
import android.os.SystemClock;
import android.text.TextUtils;
import android.util.Base64;

import com.exteragram.messenger.proxy.ProxyController;

import org.json.JSONArray;
import org.json.JSONObject;
import org.telegram.messenger.DispatchQueue2;
import org.telegram.messenger.FileLog;
import org.telegram.messenger.MessagesController;
import org.telegram.messenger.NotificationCenter;
import org.telegram.messenger.SharedConfig;
import org.telegram.messenger.UserConfig;
import org.telegram.tgnet.ConnectionsManager;
import org.telegram.utils.proxy.ProxySettings;

import java.util.ArrayList;
import java.util.HashMap;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;

import javax.crypto.Mac;
import javax.crypto.spec.SecretKeySpec;

/**
 * Keeps a live proxy switched on. Three sources, merged and re-ranked
 * continuously: build-time seeds, pushed list from the config endpoint,
 * and the user's own proxies (never overridden).
 */
public final class AstralyouProxies {

    private static final AstralyouProxies INSTANCE = new AstralyouProxies();

    /** User switch in settings; auto proxy is on unless explicitly turned off. */
    public static final String KEY_AUTO = "ay_proxy_auto";
    /** Link we applied ourselves, so we can tell ours from a hand-picked proxy. */
    private static final String KEY_ACTIVE = "ay_proxy_active";
    /** Pushed list (links joined by newline) and the wall-clock time it was fetched. */
    private static final String KEY_PUSHED = "ay_proxy_pushed";
    private static final String KEY_PUSHED_AT = "ay_proxy_pushed_at";
    /** Order of last known good latencies, best first. */
    private static final String KEY_RANK = "ay_proxy_rank";
    /** Proxies we put into the user's list ourselves, so we can clean them up. */
    private static final String KEY_REGISTERED = "ay_proxy_registered";

    private static final long PROBE_FAST_MS = 20000;
    private static final long PROBE_SLOW_MS = 10 * 60 * 1000;
    private static final long FIRST_PROBE_MS = 3000;
    private static final long REFRESH_AFTER_MS = 6 * 60 * 60 * 1000;
    private static final long REFRESH_RETRY_MS = 30 * 60 * 1000;
    private static final int MAX_CANDIDATES = 12;
    private static final int MAX_BODY = 256 * 1024;

    private static final okhttp3.OkHttpClient HTTP = new okhttp3.OkHttpClient.Builder()
            .connectTimeout(10, java.util.concurrent.TimeUnit.SECONDS)
            .readTimeout(15, java.util.concurrent.TimeUnit.SECONDS)
            .retryOnConnectionFailure(true)
            .build();

    private long generation;

    private static final String AUTO_NAME = "Astralyou";

    private DispatchQueue2 queue;
    private String appliedLink;
    private long appliedAt;
    private final Map<String, Long> pingOf = new HashMap<>();

    private AstralyouProxies() {
    }

    public static AstralyouProxies getInstance() {
        return INSTANCE;
    }

    public static void init() {
        getInstance().start();
    }

    public static boolean isAutoEnabled() {
        return prefs().getBoolean(KEY_AUTO, true);
    }

    public static void setAutoEnabled(boolean enabled) {
        prefs().edit().putBoolean(KEY_AUTO, enabled).apply();
        if (!enabled) {
            getInstance().turnOff();
        }
    }

    /**
     * Switches a known proxy on synchronously (cheap, no network) and keeps the
     * rest of the work on a background queue. Safe to call on every app start.
     */
    private void start() {
        try {
            if (queue == null) {
                queue = new DispatchQueue2("astralyou-proxy");
            }
            queue.postRunnable(() -> {
                SharedPreferences p = prefs();
                if (!p.getBoolean(KEY_AUTO, true)) {
                    return;
                }
                boolean proxyOn = p.getBoolean("proxy_enabled", false);
                String saved = p.getString(KEY_ACTIVE, null);
                ProxySettings savedSettings = saved == null ? null : parse(saved);
                if (savedSettings != null) {
                    appliedLink = saved;
                    appliedAt = SystemClock.elapsedRealtime();
                    if (!proxyOn) {
                        applyNow(savedSettings);
                    }
                    restoreRank(p);
                    scheduleProbe(proxyOn ? FIRST_PROBE_MS : 0);
                } else if (!proxyOn) {
                    // Very first run: nothing configured yet, so take the best
                    // ranked candidate we have and verify the rest right away.
                    List<ProxySettings> list = candidates(p);
                    if (!list.isEmpty()) {
                        applyNow(list.get(0));
                    }
                    scheduleProbe(0);
                } else {
                    // The user turned their own proxy on - never override it,
                    // but keep the pushed list fresh so failover has options.
                    appliedLink = null;
                }
                scheduleRefresh(1500);
            });
        } catch (Throwable e) {
            FileLog.e(e);
        }
    }

    private static ProxySettings parse(String link) {
        if (TextUtils.isEmpty(link)) {
            return null;
        }
        try {
            ProxySettings settings = ProxySettings.fromUri(Uri.parse(link));
            return settings != null && settings.isValid() ? settings : null;
        } catch (Throwable e) {
            return null;
        }
    }

    /** Pushed list first (it is re-verified out of band), then build-time seeds. */
    private static List<ProxySettings> candidates(SharedPreferences p) {
        Set<String> links = new LinkedHashSet<>();
        addLinks(links, p.getString(KEY_PUSHED, null));
        addLinks(links, AstralyouProxySeed.LINKS);
        String rank = p.getString(KEY_RANK, null);
        if (!TextUtils.isEmpty(rank)) {
            for (String link : rank.split("\n")) {
                if (!TextUtils.isEmpty(link)) {
                    links.add(link);
                }
            }
        }
        List<ProxySettings> out = new ArrayList<>();
        for (String link : links) {
            ProxySettings settings = parse(link);
            if (settings != null) {
                out.add(settings);
            }
            if (out.size() >= MAX_CANDIDATES) {
                break;
            }
        }
        return out;
    }

    private static void addLinks(Set<String> into, String raw) {
        if (TextUtils.isEmpty(raw)) {
            return;
        }
        for (String link : raw.split("\n")) {
            if (!TextUtils.isEmpty(link.trim())) {
                into.add(link.trim());
            }
        }
    }

    private static void addLinks(Set<String> into, String[] array) {
        if (array == null) {
            return;
        }
        for (String link : array) {
            if (!TextUtils.isEmpty(link)) {
                into.add(link);
            }
        }
    }

    private void scheduleProbe(long delay) {
        queue.postRunnable(this::probe, delay);
    }

    private void scheduleRefresh(long delay) {
        queue.postRunnable(this::refreshRemote, delay);
    }

    private void probe() {
        SharedPreferences p = prefs();
        if (!p.getBoolean(KEY_AUTO, true)) {
            return;
        }
        List<ProxySettings> list = candidates(p);
        if (list.isEmpty()) {
            scheduleRefresh(PROBE_FAST_MS);
            return;
        }
        final long gen = ++generation;
        int account = UserConfig.selectedAccount;
        for (ProxySettings settings : list) {
            final String link = settings.getLink();
            try {
                ConnectionsManager.getInstance(account).checkProxy(settings, time ->
                        queue.postRunnable(() -> onProbeResult(gen, link, time)));
            } catch (Throwable e) {
                FileLog.e(e);
            }
        }
        queue.postRunnable(() -> {
            if (gen == generation) {
                probe();
            }
        }, live() ? PROBE_SLOW_MS : PROBE_FAST_MS);
    }

    private void onProbeResult(long gen, String link, long time) {
        if (gen != generation) {
            return;
        }
        boolean alive = time > 0 && time < 60000;
        pingOf.put(link, alive ? time : Long.MAX_VALUE);
        if (alive) {
            if (appliedLink == null) {
                ProxySettings settings = parse(link);
                if (settings != null) {
                    applyNow(settings);
                }
            } else if (!link.equals(appliedLink)) {
                long current = pingOf.getOrDefault(appliedLink, Long.MAX_VALUE);
                if (time * 2 < current) {
                    ProxySettings settings = parse(link);
                    if (settings != null) {
                        applyNow(settings);
                    }
                }
            }
        } else if (link.equals(appliedLink)) {
            appliedLink = null;
            String next = pickBest(prefs());
            ProxySettings settings = parse(next);
            if (settings != null) {
                applyNow(settings);
            }
        }
        saveRank();
    }

    private boolean live() {
        return appliedLink != null && pingOf.getOrDefault(appliedLink, Long.MAX_VALUE) != Long.MAX_VALUE;
    }

    private String pickBest(SharedPreferences p) {
        String best = null;
        long bestPing = Long.MAX_VALUE;
        for (ProxySettings settings : candidates(p)) {
            String link = settings.getLink();
            long ping = pingOf.getOrDefault(link, Long.MAX_VALUE);
            if (ping < bestPing) {
                bestPing = ping;
                best = link;
            }
        }
        if (best != null) {
            return best;
        }
        List<ProxySettings> list = candidates(p);
        return list.isEmpty() ? null : list.get(0).getLink();
    }

    private void applyNow(ProxySettings settings) {
        try {
            final String link = settings.getLink();
            SharedPreferences.Editor editor = prefs().edit();
            editor.putBoolean("proxy_enabled", true);
            settings.toSharedPreferences(editor);
            editor.putString(KEY_ACTIVE, link);
            editor.apply();

            SharedConfig.ProxyInfo info = null;
            try {
                info = ProxyController.getInstance()
                        .saveProxy(new SharedConfig.ProxyInfo(settings), appliedLink, AUTO_NAME);
            } catch (Throwable e) {
                FileLog.e(e);
            }
            boolean first = TextUtils.isEmpty(appliedLink);
            appliedLink = link;
            appliedAt = SystemClock.elapsedRealtime();
            if (first) {
                pruneOurs(link);
                prefs().edit().putString(KEY_REGISTERED, link).apply();
            } else {
                prefs().edit().putString(KEY_REGISTERED, link).apply();
                pruneOurs(link);
            }
            if (info == null) {
                info = new SharedConfig.ProxyInfo(settings);
            }
            info.available = true;
            info.availableCheckTime = SystemClock.elapsedRealtime();
            SharedConfig.currentProxy = info;
            ConnectionsManager.setProxySettings(true, settings);
            NotificationCenter.getGlobalInstance()
                    .postNotificationNameOnUIThread(NotificationCenter.proxySettingsChanged);
            FileLog.d("astralyou: proxy applied " + settings.getAddress());
        } catch (Throwable e) {
            FileLog.e(e);
        }
    }

    private void restoreRank(SharedPreferences p) {
        String rank = p.getString(KEY_RANK, null);
        if (TextUtils.isEmpty(rank)) {
            return;
        }
        long step = 1;
        for (String link : rank.split("\n")) {
            if (!TextUtils.isEmpty(link)) {
                pingOf.putIfAbsent(link, step);
                step += 50;
            }
        }
    }

    private void saveRank() {
        StringBuilder sb = new StringBuilder();
        List<Map.Entry<String, Long>> entries = new ArrayList<>(pingOf.entrySet());
        entries.sort((a, b) -> Long.compare(a.getValue(), b.getValue()));
        for (Map.Entry<String, Long> entry : entries) {
            if (entry.getValue() == Long.MAX_VALUE) {
                continue;
            }
            if (sb.length() > 0) {
                sb.append('\n');
            }
            sb.append(entry.getKey());
            if (sb.length() > 8192) {
                break;
            }
        }
        if (sb.length() > 0) {
            prefs().edit().putString(KEY_RANK, sb.toString()).apply();
        }
    }

    private static void pruneOurs(String keep) {
        try {
            Set<String> registered = new LinkedHashSet<>();
            addLinks(registered, prefs().getString(KEY_REGISTERED, null));
            registered.add(keep);
            List<SharedConfig.ProxyInfo> all = ProxyController.getInstance().getProxyList();
            for (SharedConfig.ProxyInfo info : all) {
                String link = info.settings.getLink();
                if (link == null || link.equals(keep)) {
                    continue;
                }
                boolean isOurs = registered.contains(link)
                        || AUTO_NAME.equals(ProxyController.getInstance().getName(link));
                if (isOurs) {
                    ProxyController.getInstance().deleteProxy(info);
                    registered.remove(link);
                }
            }
            StringBuilder sb = new StringBuilder();
            for (String link : registered) {
                if (sb.length() > 0) {
                    sb.append('\n');
                }
                sb.append(link);
            }
            prefs().edit().putString(KEY_REGISTERED, sb.toString()).apply();
        } catch (Throwable e) {
            FileLog.e(e);
        }
    }

    private void turnOff() {
        try {
            queue.postRunnable(() -> {
                String saved = prefs().getString(KEY_ACTIVE, null);
                if (appliedLink == null || !appliedLink.equals(saved)) {
                    prefs().edit().remove(KEY_ACTIVE).apply();
                    return;
                }
                appliedLink = null;
                SharedPreferences.Editor editor = prefs().edit();
                editor.putBoolean("proxy_enabled", false);
                editor.apply();
                ConnectionsManager.setProxySettings(false, null);
                NotificationCenter.getGlobalInstance()
                        .postNotificationNameOnUIThread(NotificationCenter.proxySettingsChanged);
            });
        } catch (Throwable e) {
            FileLog.e(e);
        }
    }

    /**
     * Pulls the signed list from our own endpoints. Runs on the probe queue, so
     * a slow CDN never touches the UI thread. Failure only delays the next try.
     */
    private void refreshRemote() {
        try {
            SharedPreferences p = prefs();
            if (!p.getBoolean(KEY_AUTO, true)) {
                return;
            }
            long last = p.getLong(KEY_PUSHED_AT, 0);
            if (last != 0 && SystemClock.elapsedRealtime() - last < REFRESH_AFTER_MS) {
                scheduleRefresh(REFRESH_AFTER_MS - (SystemClock.elapsedRealtime() - last) + 1000);
                return;
            }
            String body = null;
            for (String url : AstralyouProxySeed.URLS) {
                body = httpGet(url);
                if (body != null) {
                    break;
                }
            }
            List<String> links = parsePushed(body);
            if (links.isEmpty()) {
                scheduleRefresh(REFRESH_RETRY_MS);
                return;
            }
            StringBuilder sb = new StringBuilder();
            for (String link : links) {
                if (sb.length() > 0) {
                    sb.append('\n');
                }
                sb.append(link);
            }
            p.edit().putString(KEY_PUSHED, sb.toString())
                    .putLong(KEY_PUSHED_AT, SystemClock.elapsedRealtime()).apply();
            scheduleProbe(live() ? PROBE_SLOW_MS : 0);
        } catch (Throwable e) {
            FileLog.e(e);
            scheduleRefresh(REFRESH_RETRY_MS);
        }
    }

    private static String httpGet(String spec) {
        okhttp3.Response response = null;
        try {
            okhttp3.Request request = new okhttp3.Request.Builder()
                    .url(spec)
                    .header("Accept", "application/json")
                    .build();
            response = HTTP.newCall(request).execute();
            if (!response.isSuccessful() || response.body() == null) {
                return null;
            }
            okhttp3.ResponseBody body = response.body();
            long len = body.contentLength();
            if (len > MAX_BODY) {
                return null;
            }
            String text = body.string();
            return text != null && text.length() <= MAX_BODY ? text : null;
        } catch (Throwable e) {
            return null;
        } finally {
            if (response != null) {
                try {
                    response.close();
                } catch (Throwable ignore) {
                }
            }
        }
    }

    private static List<String> parsePushed(String json) {
        List<String> out = new ArrayList<>();
        if (TextUtils.isEmpty(json)) {
            return out;
        }
        try {
            JSONObject root = new JSONObject(json);
            JSONArray array = root.optJSONArray("proxies");
            if (array == null) {
                return out;
            }
            List<String> links = new ArrayList<>();
            for (int a = 0; a < array.length(); a++) {
                String link = array.optString(a, null);
                if (!TextUtils.isEmpty(link) && parse(link) != null) {
                    links.add(link);
                }
            }
            if (links.isEmpty()) {
                return out;
            }
            StringBuilder payload = new StringBuilder("v1\n").append(root.optLong("issued", 0));
            for (String link : links) {
                payload.append('\n').append(link);
            }
            String want = root.optString("sig", "");
            if (!sign(payload.toString()).equals(want)) {
                FileLog.d("astralyou: proxy list signature rejected");
                return out;
            }
            out.addAll(links);
        } catch (Throwable e) {
            FileLog.e(e);
        }
        return out;
    }

    private static String sign(String payload) {
        try {
            Mac mac = Mac.getInstance("HmacSHA256");
            mac.init(new SecretKeySpec(AstralyouProxySeed.secret(), "HmacSHA256"));
            return Base64.encodeToString(mac.doFinal(payload.getBytes("UTF-8")),
                    Base64.URL_SAFE | Base64.NO_WRAP | Base64.NO_PADDING);
        } catch (Throwable e) {
            return "";
        }
    }

    private static SharedPreferences prefs() {
        return MessagesController.getGlobalMainSettings();
    }
}
