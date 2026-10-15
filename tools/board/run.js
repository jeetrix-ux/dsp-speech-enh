// DSS: connect to the LCDK6748 over XDS100v3, load a .out, run to exit, print CIO.
// usage: dss.bat run.js <ccxml> <program.out> [timeout_ms]
importPackage(Packages.com.ti.debug.engine.scripting);
importPackage(Packages.com.ti.ccstudio.scripting.environment);
importPackage(Packages.java.lang);

var ccxml = arguments[0], prog = arguments[1];
var tmo = arguments.length > 2 ? parseInt(arguments[2]) : 600000;

var env = ScriptingEnvironment.instance();
env.setScriptTimeout(tmo);
var server = env.getServer("DebugServer.1");
server.setConfig(ccxml);

var names = server.getListOfCPUs();
for (var i = 0; i < names.length; i++) print("cpu: " + names[i]);

var s = server.openSession(".*C674.*");
print("connecting...");
s.target.connect();
print("connected; loading " + prog);
s.memory.loadProgram(prog);
print("loaded; running");
var t0 = System.currentTimeMillis();
s.target.run();
print("halted after " + (System.currentTimeMillis() - t0) / 1000 + " s, PC = 0x" +
      Long.toHexString(s.memory.readRegister("PC")));
s.target.disconnect();
s.terminate();
server.stop();
