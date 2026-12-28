using System;
using System.Diagnostics;
using System.IO;
using System.Security.Cryptography;
using System.Threading;
using System.Windows.Forms;

// Runs outside PyInstaller's temporary directory so the old EXE can exit.
class Updater {
    static int Run(string file, string args, bool wait) {
        using (var p = Process.Start(new ProcessStartInfo(file, args) {
            UseShellExecute = false, WorkingDirectory = Path.GetDirectoryName(file)
        })) {
            if (!wait) return 0;
            p.WaitForExit();
            return p.ExitCode;
        }
    }

    static void Verify(string file, string expected) {
        using (var sha = SHA256.Create())
        using (var stream = File.OpenRead(file)) {
            var actual = BitConverter.ToString(sha.ComputeHash(stream)).Replace("-", "");
            if (!actual.Equals(expected, StringComparison.OrdinalIgnoreCase))
                throw new InvalidDataException("SHA-256 mismatch");
        }
    }

    static void Main(string[] args) {
        if (args.Length != 5) return;
        string target = args[1], dir = Path.GetDirectoryName(target);
        bool setup = args[2] == "osumap-Setup.exe";
        if ((!setup && args[2] != "osumap.exe") || !File.Exists(target)) return;
        string payload = Path.Combine(AppDomain.CurrentDomain.BaseDirectory, args[2]);
        string temp = target + "." + Guid.NewGuid().ToString("N") + ".tmp";
        string backup = temp + ".bak";
        bool replaced = false, closed = false;
        try {
            Process old = null;
            try { old = Process.GetProcessById(int.Parse(args[0])); }
            catch (ArgumentException) { } // Already exited.
            using (old) {
                if (old != null && !old.WaitForExit(60000)) throw new TimeoutException();
            }
            // The one-file bootloader may briefly outlive its Python child.
            for (int i = 0; ; ++i) {
                try {
                    using (File.Open(target, FileMode.Open, FileAccess.ReadWrite, FileShare.None)) { }
                    break;
                } catch (IOException) { if (i >= 150) throw; Thread.Sleep(100); }
            }
            closed = true;
            if (setup) {
                Verify(payload, args[3]);
                if (Run(payload, "/VERYSILENT /SUPPRESSMSGBOXES /NORESTART /NOCLOSEAPPLICATIONS /DIR=\"" + dir + "\"", true) != 0)
                    throw new IOException("Setup failed");
            } else {
                File.Copy(payload, temp);
                Verify(temp, args[3]);
                File.Replace(temp, target, backup);
                replaced = true;
            }
            Run(target, "", false);
            if (replaced) { try { File.Delete(backup); } catch (Exception) { } }
        } catch (Exception ex) {
            try {
                if (replaced) File.Replace(backup, target, null);
                if (closed) Run(target, "", false);
            } catch (Exception) { }
            MessageBox.Show((args[4] == "ru" ? "Не удалось обновить osumap. " : "Could not update osumap. ") + ex.Message, "osumap");
        } finally {
            try { File.Delete(temp); File.Delete(payload); } catch (Exception) { }
        }
    }
}
