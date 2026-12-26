using System;
using System.Diagnostics;
using System.IO;
using System.IO.Compression;
using System.Reflection;

class Setup {
    static int Main(string[] args) {
        bool smoke = args.Length == 1 && args[0] == "--smoke-test";
        if (args.Length != 0 && !smoke) return 2;
        string stage = Path.Combine(Path.GetTempPath(), "EZslsk-" + Guid.NewGuid().ToString("N"));
        try {
            Directory.CreateDirectory(stage);
            using (var stream = Assembly.GetExecutingAssembly().GetManifestResourceStream("payload.zip"))
            using (var zip = new ZipArchive(stream)) {
                zip.ExtractToDirectory(stage);
            }
            var process = new ProcessStartInfo {
                FileName = Path.Combine(Environment.SystemDirectory, @"WindowsPowerShell\v1.0\powershell.exe"),
                WorkingDirectory = stage,
                Arguments = @"-NoProfile -ExecutionPolicy RemoteSigned -File .\setup.ps1" + (smoke ? " -Smoke" : ""),
                UseShellExecute = false
            };
            using (var child = Process.Start(process)) {
                child.WaitForExit();
                if (child.ExitCode == 0) return 0;
            }
        } catch (Exception ex) {
            Console.Error.WriteLine(ex.Message);
        } finally {
            try { Directory.Delete(stage, true); } catch (IOException) {}
        }
        if (!smoke) {
            Console.WriteLine("Setup failed. Press Enter to close.");
            Console.ReadLine();
        }
        return 1;
    }
}
