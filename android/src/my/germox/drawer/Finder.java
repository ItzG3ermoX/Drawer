package my.germox.drawer;

import java.io.InputStream;
import java.net.HttpURLConnection;
import java.net.Inet4Address;
import java.net.InetAddress;
import java.net.NetworkInterface;
import java.net.URL;
import java.util.ArrayList;
import java.util.Collections;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Set;
import java.util.concurrent.Callable;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.TimeUnit;

/** Works out which address really is a Drawer server. */
final class Finder {
    static final int PORT = 8095;

    private Finder() {}

    /** What the person may have meant by the address they typed, best guess first. */
    static List<String> candidates(String typed) {
        String t = typed.trim().replaceAll("[/#?]+$", "");
        List<String> out = new ArrayList<String>();
        if (t.isEmpty()) return out;
        if (t.matches("(?i)https?://.+")) {
            String scheme = t.substring(0, t.indexOf("://")).toLowerCase(java.util.Locale.ROOT);
            String host = t.substring(t.indexOf("://") + 3).split("[/?#]")[0];
            out.add(scheme + "://" + host);
            return out;
        }
        String host = t.split("[/?#]")[0];
        if (host.matches(".*:\\d+$")) {
            out.add("http://" + host);
        } else {
            out.add("http://" + host + ":" + PORT);
            out.add("https://" + host);
            out.add("http://" + host);
        }
        return out;
    }

    static boolean isDrawer(String base, int timeout) {
        HttpURLConnection c = null;
        try {
            c = (HttpURLConnection) new URL(base + "/health").openConnection();
            c.setConnectTimeout(timeout);
            c.setReadTimeout(Math.max(timeout, 2500));
            c.setInstanceFollowRedirects(false);
            c.setUseCaches(false);
            if (c.getResponseCode() != 200) return false;
            InputStream in = c.getInputStream();
            byte[] b = new byte[32];
            int n = 0, r;
            while (n < b.length && (r = in.read(b, n, b.length - n)) > 0) n += r;
            return new String(b, 0, n, "UTF-8").startsWith("drawer ok");
        } catch (Exception e) {
            return false;
        } finally {
            if (c != null) c.disconnect();
        }
    }

    static String connect(String typed) {
        for (String base : candidates(typed)) if (isDrawer(base, 4000)) return base;
        return null;
    }

    /** Asks every address on the phone's own private networks. */
    static String scan() {
        Set<String> nets = new LinkedHashSet<String>();
        try {
            for (NetworkInterface n : Collections.list(NetworkInterface.getNetworkInterfaces())) {
                if (!n.isUp() || n.isLoopback()) continue;
                for (InetAddress a : Collections.list(n.getInetAddresses())) {
                    if (a instanceof Inet4Address && a.isSiteLocalAddress()) {
                        String ip = a.getHostAddress();
                        nets.add(ip.substring(0, ip.lastIndexOf('.') + 1));
                    }
                }
            }
        } catch (Exception e) {
            return null;
        }
        for (String net : nets) {
            ExecutorService pool = Executors.newFixedThreadPool(48);
            List<Callable<String>> jobs = new ArrayList<Callable<String>>();
            for (int i = 1; i < 255; i++) {
                final String base = "http://" + net + i + ":" + PORT;
                jobs.add(new Callable<String>() {
                    @Override public String call() throws Exception {
                        if (isDrawer(base, 1200)) return base;
                        throw new Exception("no");
                    }
                });
            }
            try {
                return pool.invokeAny(jobs, 15, TimeUnit.SECONDS);
            } catch (Exception e) {
                // nothing on this network, try the next one
            } finally {
                pool.shutdownNow();
            }
        }
        return null;
    }
}
