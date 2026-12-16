using System.Text;
using System.Security.Cryptography;
using ZaloDesk;

if (args.Length == 2 && args[0] == "--resolve")
{
    Console.WriteLine(ZaloPatch.ResolveExe(args[1]));
    return;
}
if (args.Length == 2 && args[0] == "--check")
{
    Console.WriteLine(ZaloPatch.Inspect(args[1]));
    return;
}
if (args.Length == 2 && args[0] == "--roundtrip-copy")
{
    var source = ZaloPatch.ResolveExe(args[1]);
    var sourceAsar = Path.Combine(Path.GetDirectoryName(source)!, "resources", "app.asar");
    var root = Path.Combine(Path.GetTempPath(), "ZaloDesk-real-copy-test-" + Guid.NewGuid().ToString("N"));
    Directory.CreateDirectory(Path.Combine(root, "resources"));
    var exe = Path.Combine(root, "Zalo.exe");
    var asar = Path.Combine(root, "resources", "app.asar");
    try
    {
        File.Copy(source, exe);
        File.Copy(sourceAsar, asar);
        var exeHash = Hash(exe);
        var asarHash = Hash(asar);
        Console.WriteLine("Testing isolated copies of " + source);
        Console.WriteLine(ZaloPatch.ExecuteFiles(exe, false));
        if (Hash(exe) == exeHash || Hash(asar) == asarHash) throw new Exception("Expected both files to change");
        var patchedExeHash = Hash(exe);
        var patchedAsarHash = Hash(asar);
        Console.WriteLine(ZaloPatch.ExecuteFiles(exe, false));
        if (Hash(exe) != patchedExeHash || Hash(asar) != patchedAsarHash) throw new Exception("Repeat patch changed files");
        Console.WriteLine(ZaloPatch.Inspect(exe));
        Console.WriteLine(ZaloPatch.ExecuteFiles(exe, true));
        if (Hash(exe) != exeHash || Hash(asar) != asarHash) throw new Exception("Restore hash mismatch");
        Console.WriteLine("PASS: patch, repeat patch, inspection and restore; SHA-256 matches both original copies. No installed files written; no Zalo launched.");
    }
    finally { Directory.Delete(root, true); }
    return;
}

var originalExe = Encoding.ASCII.GetBytes("MZ-test-dL7pKGdnNz796PbbjQWNKmHXBZaB9tsX\u0001\u000801101100-tail");
var originalAsar = Encoding.ASCII.GetBytes("header-if (!app.isPackaged) return false;-function r(){return!1}n.r(t),n.d(t,\"canOpenDevTools\"-if (!app.isPackaged) return false;-tail");
var cases = new (string Name, Action<string, string> Run)[]
{
    ("inline DevTools layout patches only chat windows and restores", (exe, asar) => {
        const string preferences = "devTools:!1,partition:\"persist:zalo\",webgl:!0,experimentalFeatures:!0,experimentalCanvasFeatures:!0,backgroundThrottling:!1,nodeIntegration:!1,contextIsolation:!0,sandbox:!1,preload:c.join(__dirname,\"preload-render.js\")";
        var original = Encoding.ASCII.GetBytes("if (!app.isPackaged) return false;" + preferences + ";" + preferences + ";webPreferences:{devTools:!1,preload:other}");
        File.WriteAllBytes(asar, original);
        ZaloPatch.ExecuteFiles(exe, false);
        var patched = Encoding.ASCII.GetString(File.ReadAllBytes(asar));
        if (patched.Contains(preferences) || !patched.Contains("webPreferences:{devTools:!1,preload:other}")) throw new Exception("Incorrect patch scope");
        ZaloPatch.ExecuteFiles(exe, true);
        Equal(File.ReadAllBytes(asar), original);
    }),
    ("inspection reports state and does not write", (exe, asar) => {
        var before = ZaloPatch.Inspect(exe);
        if (!before.Contains("chưa patch") || !before.Contains("chưa đủ")) throw new Exception("Incorrect initial status");
        Equal(File.ReadAllBytes(exe), originalExe);
        Equal(File.ReadAllBytes(asar), originalAsar);
        if (File.Exists(exe + ".orig")) throw new Exception("Inspection wrote backup");
        ZaloPatch.ExecuteFiles(exe, false);
        var after = ZaloPatch.Inspect(exe);
        if (!after.Contains("EXE: đã patch") || !after.Contains("ASAR: đã patch") || !after.Contains("đủ hai file, khớp")) throw new Exception("Incorrect patched status");
    }),
    ("ambiguous launcher requires selection; sole installation leaves launcher intact", (exe, asar) => {
        File.Delete(asar);
        var root = Path.GetDirectoryName(exe)!;
        foreach (var name in new[] { "Zalo-26.9.10", "Zalo-26.12.10", "Zalo-99.1.1" })
        {
            var dir = Path.Combine(root, name);
            Directory.CreateDirectory(Path.Combine(dir, "resources"));
            File.WriteAllBytes(Path.Combine(dir, "Zalo.exe"), originalExe);
            if (name != "Zalo-99.1.1") File.WriteAllBytes(Path.Combine(dir, "resources", "app.asar"), originalAsar);
        }
        var expected = Path.Combine(root, "Zalo-26.12.10", "Zalo.exe");
        Reject(() => ZaloPatch.ResolveExe(exe));
        var explicitOlder = Path.Combine(root, "Zalo-26.9.10", "Zalo.exe");
        if (ZaloPatch.ResolveExe(explicitOlder) != explicitOlder) throw new Exception("Explicit choice ignored");
        Directory.Delete(Path.GetDirectoryName(explicitOlder)!, true);
        if (ZaloPatch.ResolveExe(exe) != expected) throw new Exception("Wrong version selected");
        ZaloPatch.ExecuteFiles(exe, false);
        Equal(File.ReadAllBytes(exe), originalExe);
        if (!File.Exists(expected + ".orig") || File.Exists(exe + ".orig")) throw new Exception("Wrong backup location");
        ZaloPatch.ExecuteFiles(exe, true);
        Equal(File.ReadAllBytes(expected), originalExe);
        Equal(File.ReadAllBytes(Path.Combine(root, "Zalo-26.12.10", "resources", "app.asar")), originalAsar);
    }),
    ("missing ASAR rejects before backup or writes", (exe, asar) => {
        File.Delete(asar);
        Reject(() => ZaloPatch.ExecuteFiles(exe, false));
        Equal(File.ReadAllBytes(exe), originalExe);
        if (File.Exists(exe + ".orig")) throw new Exception("Unexpected backup");
    }),
    ("patch, repeat, restore, repeat restore", (exe, asar) => {
        ZaloPatch.ExecuteFiles(exe, false);
        Equal(File.ReadAllBytes(exe + ".orig"), originalExe);
        Equal(File.ReadAllBytes(asar + ".devtools.orig"), originalAsar);
        var changedExe = File.ReadAllBytes(exe);
        var changedAsar = File.ReadAllBytes(asar);
        if (changedExe.SequenceEqual(originalExe) || changedAsar.SequenceEqual(originalAsar)) throw new Exception("No patch");
        ZaloPatch.ExecuteFiles(exe, false);
        Equal(File.ReadAllBytes(exe), changedExe);
        Equal(File.ReadAllBytes(asar), changedAsar);
        ZaloPatch.ExecuteFiles(exe, true);
        ZaloPatch.ExecuteFiles(exe, true);
        Equal(File.ReadAllBytes(exe), originalExe);
        Equal(File.ReadAllBytes(asar), originalAsar);
    }),
    ("unknown ASAR writes nothing", (exe, asar) => {
        File.WriteAllText(asar, "unsupported version");
        Reject(() => ZaloPatch.ExecuteFiles(exe, false));
        Equal(File.ReadAllBytes(exe), originalExe);
        if (File.Exists(exe + ".orig")) throw new Exception("Unexpected backup");
    }),
    ("stale backup rejected", (exe, asar) => {
        File.WriteAllBytes(exe + ".orig", [..originalExe, 42]);
        Reject(() => ZaloPatch.ExecuteFiles(exe, false));
        Equal(File.ReadAllBytes(exe), originalExe);
        Equal(File.ReadAllBytes(asar), originalAsar);
    }),
    ("restore requires both backups", (exe, asar) => {
        ZaloPatch.ExecuteFiles(exe, false);
        var before = File.ReadAllBytes(exe);
        File.Delete(asar + ".devtools.orig");
        Reject(() => ZaloPatch.ExecuteFiles(exe, true));
        Equal(File.ReadAllBytes(exe), before);
    }),
    ("locked ASAR leaves EXE unchanged", (exe, asar) => {
        using var locked = new FileStream(asar, FileMode.Open, FileAccess.Read, FileShare.None);
        Reject(() => ZaloPatch.ExecuteFiles(exe, false));
        Equal(File.ReadAllBytes(exe), originalExe);
    }),
    ("ambiguous fuse rejected", (exe, asar) => {
        File.WriteAllBytes(exe, [..originalExe, ..originalExe]);
        Reject(() => ZaloPatch.ExecuteFiles(exe, false));
        Equal(File.ReadAllBytes(asar), originalAsar);
    }),
    ("legacy ASAR backup restores", (exe, asar) => {
        ZaloPatch.ExecuteFiles(exe, false);
        File.Move(asar + ".devtools.orig", asar + ".orig");
        ZaloPatch.ExecuteFiles(exe, true);
        Equal(File.ReadAllBytes(exe), originalExe);
        Equal(File.ReadAllBytes(asar), originalAsar);
    }),
    ("updated installation rejects old restore", (exe, asar) => {
        ZaloPatch.ExecuteFiles(exe, false);
        File.WriteAllBytes(asar, [..File.ReadAllBytes(asar), 42]);
        var before = File.ReadAllBytes(exe);
        Reject(() => ZaloPatch.ExecuteFiles(exe, true));
        Equal(File.ReadAllBytes(exe), before);
    }),
    ("partial patch without backup rejected", (exe, asar) => {
        File.WriteAllBytes(exe, ZaloPatch.PatchExe(originalExe));
        Reject(() => ZaloPatch.ExecuteFiles(exe, false));
        Equal(File.ReadAllBytes(asar), originalAsar);
    }),
    ("truncated and removed fuses rejected", (_, _) => {
        Reject(() => ZaloPatch.PatchExe(Encoding.ASCII.GetBytes("dL7pKGdnNz796PbbjQWNKmHXBZaB9tsX")));
        Reject(() => ZaloPatch.PatchExe(Encoding.ASCII.GetBytes("dL7pKGdnNz796PbbjQWNKmHXBZaB9tsX\u0001\u0008011r1100")));
    })
};
foreach (var test in cases)
{
    var root = Path.Combine(Path.GetTempPath(), "ZaloDesk-patch-test-" + Guid.NewGuid().ToString("N"));
    Directory.CreateDirectory(Path.Combine(root, "resources"));
    var exe = Path.Combine(root, "Zalo.exe");
    var asar = Path.Combine(root, "resources", "app.asar");
    try
    {
        File.WriteAllBytes(exe, originalExe);
        File.WriteAllBytes(asar, originalAsar);
        test.Run(exe, asar);
        Console.WriteLine("PASS " + test.Name);
    }
    finally { Directory.Delete(root, true); }
}
Console.WriteLine($"Passed {cases.Length} tests using temporary fixtures only.");
static void Equal(byte[] actual, byte[] expected) { if (!actual.SequenceEqual(expected)) throw new Exception("Bytes differ"); }
static string Hash(string path) { using var stream = File.OpenRead(path); return Convert.ToHexString(SHA256.HashData(stream)); }
static void Reject(Action action)
{
    try { action(); }
    catch (Exception ex) when (ex is IOException or InvalidDataException or InvalidOperationException) { return; }
    throw new Exception("Expected rejection");
}
