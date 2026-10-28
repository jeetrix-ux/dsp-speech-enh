// DSS live controller: load se_live, set la_raw = 1, run, then obey commands written to <dir>/cmd.txt.
//   set <expr>   halt, evaluate (e.g. "g_mode = 3"), resume
//   stat         halt, log the counters, resume
//   quit         log, leave the target running, disconnect
// usage: dss.bat live.js <ccxml> <se_live.out> <dir>   (optional <dir>/pre.txt: expressions set before running)
importPackage(Packages.com.ti.debug.engine.scripting);
importPackage(Packages.com.ti.ccstudio.scripting.environment);
importPackage(Packages.java.lang);
importPackage(Packages.java.io);

var ccxml = arguments[0], prog = arguments[1], dir = arguments[2];
var logw = new FileWriter(dir + "\\live_log.txt", true);
function log(m) { logw.write(new java.util.Date() + "  " + m + "\n"); logw.flush(); print(m); }

var env = ScriptingEnvironment.instance();
env.setScriptTimeout(0);
var server = env.getServer("DebugServer.1");
server.setConfig(ccxml);
var s = server.openSession(".*C674.*");
log("connecting"); s.target.connect(); log("connected"); try { s.target.halt(); } catch (e) {} s.target.reset(); log("halted + reset");
// Without a GEL nothing sets the PLL: the CPU then runs at the 24 MHz crystal, a frame is only
// ~3000 cycles and the DWT's non-interruptible loops make McASP under/overrun (28 Oct). The ccxml
// names C6748_LCDK.gel, whose OnTargetConnect sets 300 MHz; the paper's budget assumes 456 MHz.
s.expression.evaluate("Core_456MHz_mDDR_150MHz()");
log("PLL set by GEL: 456 MHz core");
s.memory.loadProgram(prog);
s.expression.evaluate("la_raw = 1");
// optional <dir>/pre.txt: start-up expressions read by la_init(), one per line, e.g. "la_input = 0" for LINE IN
// (a file, not an argument: dss.bat chokes on "=" in its arguments)
var pre = [], pref = new File(dir + "\\pre.txt");
if (pref.exists()) {
    var pr = new BufferedReader(new FileReader(pref)), pl;
    while ((pl = pr.readLine()) != null) { pl = String(pl).replace(/^\s+|\s+$/g, ""); if (pl.length) pre.push(pl); }
    pr.close();
}
for (var k = 0; k < pre.length; k++) s.expression.evaluate(pre[k]);
log("loaded, la_raw = 1" + (pre.length ? ", " + pre.join(", ") : "") + ", running");
s.target.runAsynch();

var VARS = ["g_init_rc", "la_i2c_fail", "la_input", "la_raw", "g_mode", "la_hops", "la_frames", "la_restarts", "la_overruns", "g_late",
            "g_cyc_last", "g_cyc_max", "g_cyc_avg", "la_lat_loop", "la_lat_dig", "la_lat_peak", "la_lat_n"];
function stat() {
    var parts = [];
    for (var i = 0; i < VARS.length; i++) {
        var v;
        try { v = s.expression.evaluate(VARS[i]); } catch (e) { v = "?"; }
        parts.push(VARS[i] + "=" + v);
    }
    log("PC=0x" + Long.toHexString(s.memory.readRegister("PC")) + "  " + parts.join("  "));
}
// peak |sample| over both hop buffers of la_in (2 x 128 floats) and the raw McASP RBUF14
function db(x) { return (20 * Math.log(x + 1e-12) / Math.LN10).toFixed(1); }
function peak() {
    var a = s.symbol.getAddress("la_in");
    var w = s.memory.readData(0, a, 32, 256);
    var mean = 0, i, v = [];
    for (i = 0; i < w.length; i++) { v.push(Float.intBitsToFloat(w[i] | 0)); mean += v[i]; }
    mean /= v.length;
    var ac = 0, mx = 0;
    for (i = 0; i < v.length; i++) { var d = v[i] - mean; ac += d * d; if (Math.abs(d) > mx) mx = Math.abs(d); }
    ac = Math.sqrt(ac / v.length);
    log("la_in  DC=" + mean.toFixed(5) + "  AC rms=" + ac.toFixed(5) + " (" + db(ac) + " dBFS)  AC peak=" +
        mx.toFixed(5) + " (" + db(mx) + " dBFS)");
}
function rd(reg) {
    halted(function () { s.expression.evaluate("la_codec_req = " + (0x20000 | (reg << 8))); });
    Thread.sleep(150);
    var v;
    halted(function () { v = s.expression.evaluate("la_codec_rc"); });
    return v;
}
// codec <reg> <val> (decimal or 0x..): I2C write done by the target's main loop
function codec(reg, val) {
    halted(function () { s.expression.evaluate("la_codec_req = " + (0x10000 | (reg << 8) | val)); });
    Thread.sleep(200);
    halted(function () {
        log("codec reg " + reg + " = 0x" + Integer.toHexString(val) + "  rc=" + s.expression.evaluate("la_codec_rc") +
            "  pending=" + s.expression.evaluate("la_codec_req"));
    });
}
function halted(f) { s.target.halt(); try { f(); } finally { s.target.runAsynch(); } }
// CPU clock = TSC cycles per McASP frame x 8 kHz, over ~3 s (frames must be flowing)
function clock() {
    var t0, f0, t1, f1;
    halted(function () { t0 = s.expression.evaluate("TSCL"); f0 = s.expression.evaluate("la_frames"); });
    Thread.sleep(3000);
    halted(function () { t1 = s.expression.evaluate("TSCL"); f1 = s.expression.evaluate("la_frames"); });
    var dt = (t1 - t0 + 4294967296) % 4294967296;
    log("CPU clock " + (dt / (f1 - f0) * 8000 / 1e6).toFixed(1) + " MHz (" + dt + " cycles over " + (f1 - f0) + " frames)");
}

Thread.sleep(3000);
halted(stat);

var cmdf = new File(dir + "\\cmd.txt");
for (;;) {
    Thread.sleep(300);
    if (!cmdf.exists()) continue;
    var r = new BufferedReader(new FileReader(cmdf));
    var lines = [], ln;
    while ((ln = r.readLine()) != null) { var tl = String(ln).replace(/^\s+|\s+$/g, ""); if (tl.length) lines.push(tl); }
    r.close();
    cmdf["delete"]();
    var quit = false;
    for (var i = 0; i < lines.length; i++) {
        var c = lines[i];
        log("> " + c);
        try {
            if (c == "stat") halted(stat);
            else if (c.indexOf("set ") == 0) halted(function () { s.expression.evaluate(c.substring(4)); stat(); });
            else if (c.indexOf("eval ") == 0) halted(function () { log(c.substring(5) + " = 0x" + Long.toHexString(s.expression.evaluate(c.substring(5)))); });
            else if (c == "peak") halted(peak);
            else if (c == "clock") clock();
            else if (c == "rstlog") halted(function () {
                var w = s.memory.readData(0, s.symbol.getAddress("la_rst_log"), 32, 32);
                for (var q = 0; q < 8; q++)
                    log("rst[" + q + "] TSCH=" + w[4 * q] + " XSTAT=0x" + Long.toHexString(w[4 * q + 1] & 0xFFFFFFFF) +
                        " RSTAT=0x" + Long.toHexString(w[4 * q + 2] & 0xFFFFFFFF) + " frames=" + w[4 * q + 3]);
            });
            else if (c.indexOf("codec ") == 0) { var f = c.split(/\s+/); codec(parseInt(f[1]), parseInt(f[2])); }
            else if (c.indexOf("rd ") == 0) {
                var f2 = c.split(" "), out = [];
                for (var j = 1; j < f2.length; j++) {
                    var rv = rd(parseInt(f2[j]));
                    out.push(f2[j] + "=" + (rv < 0 ? rv : "0x" + Integer.toHexString(rv)));
                }
                log("codec " + out.join("  "));
            }
            else if (c.indexOf("sleep ") == 0) Thread.sleep(parseInt(c.substring(6)));
            else if (c == "quit") { halted(stat); quit = true; }
            else log("unknown command");
        } catch (e) { log("error: " + e); }
    }
    if (quit) break;
}
log("leaving the target running; disconnecting");
s.target.disconnect();
s.terminate();
server.stop();
logw.close();
