using System.Diagnostics;
using System.Text;

namespace ZaloDesk;

internal static class ZaloPatch
{
    public static string ResolveExe(string path)
    {
        path = Path.GetFullPath(path.Trim().Trim('"'));
        if (!Path.GetFileName(path).Equals("Zalo.exe", StringComparison.OrdinalIgnoreCase) || !File.Exists(path))
            throw new InvalidDataException("Hãy chọn file Zalo.exe có trên máy.");
        var root = Path.GetDirectoryName(path)!;
        if (File.Exists(Path.Combine(root, "resources", "app.asar"))) return path;
        // The root EXE is a launcher. Only inspect its version folders, not plugin EXEs.
        return ResolveDirectory(root);
    }

    internal static string ResolveDirectory(string root)
    {
        var direct = Path.Combine(root, "Zalo.exe");
        if (File.Exists(direct) && File.Exists(Path.Combine(root, "resources", "app.asar"))) return direct;
        var candidates = Directory.EnumerateDirectories(root, "Zalo-*")
            .Where(dir => File.Exists(Path.Combine(dir, "Zalo.exe")) && File.Exists(Path.Combine(dir, "resources", "app.asar")))
            .Select(dir => Path.Combine(dir, "Zalo.exe")).ToArray();
        if (candidates.Length == 1) return candidates[0];
        if (candidates.Length > 1)
            throw new InvalidDataException("Có nhiều bộ Zalo. Hãy chọn đúng Zalo.exe đang sử dụng; tên thư mục không xác định phiên bản đang dùng.\n\n" + string.Join("\n", candidates.Select(path => FileVersion(path) + " — " + path)));
        throw new InvalidDataException("Không tìm thấy bộ Zalo.exe và resources\\app.asar. Hãy chọn Zalo.exe trong thư mục phiên bản Zalo (ví dụ Zalo-26.12.10).");
    }

    internal static string FileVersion(string path) => FileVersionInfo.GetVersionInfo(path).FileVersion ?? "Không rõ phiên bản EXE";

    private static readonly byte[] Sentinel = Encoding.ASCII.GetBytes("dL7pKGdnNz796PbbjQWNKmHXBZaB9tsX");
    private static readonly (string Old, string New) Guard =
        ("if (!app.isPackaged) return false;", "if (!0)return false;/*zzzzzzzzzz*/");
    private static readonly (string Old, string New)[] DevToolsPatterns =
    [
        ("function r(){return!1}n.r(t),n.d(t,\"canOpenDevTools\"", "function r(){return!0}n.r(t),n.d(t,\"canOpenDevTools\""),
        // Inline main chat window configuration: match the entire preferences suffix so
        // auxiliary windows and unrelated devTools flags remain untouched.
        ("devTools:!1,partition:\"persist:zalo\",webgl:!0,experimentalFeatures:!0,experimentalCanvasFeatures:!0,backgroundThrottling:!1,nodeIntegration:!1,contextIsolation:!0,sandbox:!1,preload:c.join(__dirname,\"preload-render.js\")",
         "devTools:!0,partition:\"persist:zalo\",webgl:!0,experimentalFeatures:!0,experimentalCanvasFeatures:!0,backgroundThrottling:!1,nodeIntegration:!1,contextIsolation:!0,sandbox:!1,preload:c.join(__dirname,\"preload-render.js\")")
    ];

    internal static byte[] PatchExe(byte[] original)
    {
        var result = (byte[])original.Clone();
        var wires = new List<int>();
        for (var start = 0; start < original.Length;)
        {
            var match = original.AsSpan(start).IndexOf(Sentinel);
            if (match < 0) break;
            var offset = start + match;
            start = offset + 1;
            var header = offset + Sentinel.Length;
            if (header + 2 > original.Length) continue;
            var count = original[header + 1];
            if (original[header] is < 1 or > 3 || count is < 1 or > 32 || header + 2 + count > original.Length) continue;
            if (original.AsSpan(header + 2, count).ToArray().All(b => b is (byte)'0' or (byte)'1' or (byte)'r')) wires.Add(header);
        }
        if (wires.Count != 1 || original[wires[0]] != 1 || original[wires[0] + 1] < 5)
            throw new InvalidDataException("Zalo.exe không có một fuse v1 hợp lệ. Phiên bản này chưa được hỗ trợ.");
        var wire = wires[0] + 2;
        if (original[wire + 3] == 'r' || original[wire + 4] == 'r')
            throw new InvalidDataException("Phiên bản Zalo này đã loại bỏ fuse cần sửa.");
        result[wire + 3] = (byte)'1';
        result[wire + 4] = (byte)'0';
        return result;
    }

    internal static byte[] PatchAsar(byte[] original)
    {
        var result = (byte[])original.Clone();
        if (!ReplacePattern(result, Guard))
            throw new InvalidDataException("Chưa hỗ trợ cấu trúc kiểm tra debug của bản Zalo này. Chưa ghi thay đổi nào.");
        var supported = false;
        foreach (var pattern in DevToolsPatterns) supported |= ReplacePattern(result, pattern);
        if (!supported)
            throw new InvalidDataException("Chưa hỗ trợ cấu trúc DevTools của bản Zalo này. Chưa ghi thay đổi nào.");
        return result;
    }

    private static bool ReplacePattern(byte[] result, (string Old, string New) pattern)
    {
        var oldBytes = Encoding.ASCII.GetBytes(pattern.Old);
        var newBytes = Encoding.ASCII.GetBytes(pattern.New);
        if (oldBytes.Length != newBytes.Length) throw new InvalidOperationException("Mẫu patch khác độ dài.");
        var found = result.AsSpan().IndexOf(newBytes) >= 0;
        var start = 0;
        while (start < result.Length)
        {
            var index = result.AsSpan(start).IndexOf(oldBytes);
            if (index < 0) break;
            index += start;
            newBytes.CopyTo(result, index);
            start = index + oldBytes.Length;
            found = true;
        }
        return found;
    }

    public static string Inspect(string exePath)
    {
        exePath = ResolveExe(exePath);
        var asarPath = Path.Combine(Path.GetDirectoryName(exePath)!, "resources", "app.asar");
        using var exe = new FileStream(exePath, FileMode.Open, FileAccess.Read, FileShare.Read);
        using var asar = new FileStream(asarPath, FileMode.Open, FileAccess.Read, FileShare.Read);
        var originalExe = Read(exe);
        var originalAsar = Read(asar);
        var patchedExe = PatchExe(originalExe);
        var patchedAsar = PatchAsar(originalAsar);
        var exeBackup = exePath + ".orig";
        var asarBackup = asarPath + ".devtools.orig";
        if (!File.Exists(asarBackup) && File.Exists(asarPath + ".orig")) asarBackup = asarPath + ".orig";
        if (File.Exists(exeBackup)) ValidateBackup(File.ReadAllBytes(exeBackup), patchedExe, PatchExe, exeBackup);
        if (File.Exists(asarBackup)) ValidateBackup(File.ReadAllBytes(asarBackup), patchedAsar, PatchAsar, asarBackup);
        return "Phiên bản EXE: " + FileVersion(exePath) + "\n" + exePath + "\n\n" +
            "EXE: " + (originalExe.AsSpan().SequenceEqual(patchedExe) ? "đã patch" : "chưa patch, được hỗ trợ") + "\n" +
            "ASAR: " + (originalAsar.AsSpan().SequenceEqual(patchedAsar) ? "đã patch" : "chưa patch, được hỗ trợ") + "\n" +
            (File.Exists(exeBackup) && File.Exists(asarBackup) ? "Backup: đủ hai file, khớp phiên bản." : "Backup: chưa đủ hai file để restore.") +
            "\n\nChỉ đọc kiểm tra; chưa thay đổi file hoặc thử mở Zalo.";
    }

    public static string Execute(string exePath, bool restore)
    {
        var processes = Process.GetProcessesByName("Zalo");
        try
        {
            if (processes.Length > 0) throw new IOException("Hãy thoát hẳn Zalo ở khay hệ thống rồi thử lại.");
        }
        finally { foreach (var process in processes) process.Dispose(); }
        return ExecuteFiles(exePath, restore);
    }

    // The UI uses Execute; tests exercise this transaction on isolated copies.
    internal static string ExecuteFiles(string exePath, bool restore)
    {
        exePath = ResolveExe(exePath);
        var asarPath = Path.Combine(Path.GetDirectoryName(exePath)!, "resources", "app.asar");
        // Hold both files exclusively throughout validation, backup and commit.
        using var exe = new FileStream(exePath, FileMode.Open, FileAccess.ReadWrite, FileShare.None);
        using var asar = new FileStream(asarPath, FileMode.Open, FileAccess.ReadWrite, FileShare.None);
        var beforeExe = Read(exe);
        var beforeAsar = Read(asar);
        var patchedExe = PatchExe(beforeExe);
        var patchedAsar = PatchAsar(beforeAsar);
        var exeBackup = exePath + ".orig";
        var asarBackup = asarPath + ".devtools.orig";
        if (restore && !File.Exists(asarBackup) && File.Exists(asarPath + ".orig")) asarBackup = asarPath + ".orig";
        byte[] afterExe, afterAsar;
        if (restore)
        {
            if (!File.Exists(exeBackup) || !File.Exists(asarBackup))
                throw new IOException("Cần đủ bản sao gốc của Zalo.exe và app.asar để restore. Chưa ghi thay đổi nào.");
            afterExe = File.ReadAllBytes(exeBackup);
            afterAsar = File.ReadAllBytes(asarBackup);
            ValidateBackup(afterExe, patchedExe, PatchExe, exeBackup);
            ValidateBackup(afterAsar, patchedAsar, PatchAsar, asarBackup);
        }
        else
        {
            afterExe = patchedExe;
            afterAsar = patchedAsar;
            // Validate every existing backup before creating any new one.
            if (File.Exists(exeBackup)) ValidateBackup(File.ReadAllBytes(exeBackup), patchedExe, PatchExe, exeBackup);
            if (File.Exists(asarBackup)) ValidateBackup(File.ReadAllBytes(asarBackup), patchedAsar, PatchAsar, asarBackup);
            if (beforeExe.AsSpan().SequenceEqual(afterExe) && beforeAsar.AsSpan().SequenceEqual(afterAsar))
                return "Zalo đã được patch. Không cần thay đổi.";
            if ((!File.Exists(exeBackup) && beforeExe.AsSpan().SequenceEqual(afterExe)) ||
                (!File.Exists(asarBackup) && beforeAsar.AsSpan().SequenceEqual(afterAsar)))
                throw new IOException("Zalo đã được patch một phần nhưng thiếu bản sao gốc. Không thể bảo đảm restore; chưa ghi thay đổi nào.");
            SaveBackup(exeBackup, beforeExe);
            SaveBackup(asarBackup, beforeAsar);
        }
        try
        {
            Write(asar, afterAsar);
            Write(exe, afterExe);
        }
        catch (Exception error)
        {
            var failures = new List<Exception> { error };
            try { Write(asar, beforeAsar); } catch (Exception ex) { failures.Add(ex); }
            try { Write(exe, beforeExe); } catch (Exception ex) { failures.Add(ex); }
            if (failures.Count > 1) throw new AggregateException("Ghi/hoàn tác thất bại. Giữ Zalo đóng và dùng bản sao tại: " + exeBackup + " và " + asarBackup, failures);
            throw new IOException("Thao tác thất bại; đã hoàn tác về nội dung trước khi thực hiện.", error);
        }
        return restore ? "Đã restore Zalo.exe và app.asar từ bản sao gốc." : "Đã patch Zalo.exe và app.asar. Bấm Kết nối Zalo để mở tiện ích.";
    }

    private static void ValidateBackup(byte[] backup, byte[] patched, Func<byte[], byte[]> patch, string path)
    {
        if (!patch(backup).AsSpan().SequenceEqual(patched))
            throw new InvalidDataException("Bản sao không thuộc nội dung Zalo hiện tại: " + path + ". Chưa ghi thay đổi nào.");
    }

    private static void SaveBackup(string path, byte[] data)
    {
        if (File.Exists(path)) return;
        using var stream = new FileStream(path, FileMode.CreateNew, FileAccess.Write, FileShare.None);
        stream.Write(data);
        stream.Flush(true);
    }

    private static byte[] Read(FileStream stream)
    {
        stream.Position = 0;
        var data = new byte[checked((int)stream.Length)];
        stream.ReadExactly(data);
        return data;
    }

    private static void Write(FileStream stream, byte[] data)
    {
        stream.Position = 0;
        stream.Write(data);
        stream.SetLength(data.Length);
        stream.Flush(true);
        if (!Read(stream).AsSpan().SequenceEqual(data)) throw new IOException("Đọc kiểm chứng không khớp nội dung đã ghi.");
    }
}
