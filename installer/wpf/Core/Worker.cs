using System.Diagnostics;
using System.Security.Cryptography;
using System.Text;

namespace LibertyPatrol.Setup;

public readonly record struct WorkerReply(bool Ok, string Message);

/// <summary>A refusal whose message is shown to the player as it is.</summary>
public sealed class SetupException(string message) : Exception(message);

public readonly record struct HostFile(string Name, string Hash);

public static class Worker
{
    public const string StoppedWithoutResult = "Setup worker stopped without a result. The SDK may be unavailable; check its prerequisites.";
    public const string Cancelled = "Cancelled.";
    const string OkMarker = "\nLPSETUP OK\n", ErrorMarker = "\nLPSETUP ERROR\n";
    const int ResponseLimit = 1048576;

    /// <summary>The worker's reply after its last marker. Windows text-mode workers emit CRLF.</summary>
    public static WorkerReply Reply(string output)
    {
        output = output.Replace("\r", "");
        var ok = output.LastIndexOf(OkMarker, StringComparison.Ordinal);
        if (ok >= 0) return new(true, output[(ok + OkMarker.Length)..]);
        var error = output.LastIndexOf(ErrorMarker, StringComparison.Ordinal);
        if (error >= 0) return new(false, output[(error + ErrorMarker.Length)..]);
        return new(false, StoppedWithoutResult);
    }

    /// <summary>Worker reply rows: non-empty lines of tab-separated fields.</summary>
    public static List<string[]> Rows(string result) =>
        result.Split('\n').Where(line => line.Length > 0).Select(line => line.Split('\t')).ToList();

    public static string FileHash(string path)
    {
        try
        {
            using var stream = new FileStream(path, FileMode.Open, FileAccess.Read, FileShare.Read, 65536, FileOptions.SequentialScan);
            return Convert.ToHexStringLower(SHA256.HashData(stream));
        }
        catch (Exception error) when (error is FileNotFoundException or DirectoryNotFoundException)
        {
            throw new SetupException("Installer file is missing. Extract the complete archive.");
        }
        catch (Exception error) when (error is IOException or UnauthorizedAccessException)
        {
            throw new SetupException("Cannot verify installer files.");
        }
    }

    /// <summary>Stops when a runtime or worker file differs from the build that made this program.</summary>
    public static void VerifyHost(string baseFolder, IEnumerable<HostFile> files)
    {
        foreach (var file in files)
            if (FileHash(Path.Combine(baseFolder, file.Name)) != file.Hash)
                throw new SetupException("Installer integrity check failed. Extract a fresh copy of the complete installer archive.");
    }

    /// <summary>
    /// Runs <c>import module; main()</c> in the bundled Python with the request on stdin.
    /// The request bytes are cleared afterwards because they can carry the player's key.
    /// Cancelling stops the worker and replies <see cref="Cancelled"/>.
    /// </summary>
    public static WorkerReply Run(string baseFolder, string module, byte[] input, TimeSpan timeout, CancellationToken cancel = default)
    {
        Process? process = null;
        try
        {
            var start = new ProcessStartInfo(Path.Combine(baseFolder, "runtime", "python.exe"))
            {
                WorkingDirectory = baseFolder,
                UseShellExecute = false,
                CreateNoWindow = true,
                WindowStyle = ProcessWindowStyle.Hidden,
                RedirectStandardInput = true,
                RedirectStandardOutput = true,
                RedirectStandardError = true,
            };
            start.ArgumentList.Add("-I");
            start.ArgumentList.Add("-c");
            start.ArgumentList.Add($"import {module}; raise SystemExit({module}.main())");
            try { process = Process.Start(start) ?? throw new InvalidOperationException(); }
            catch (Exception error) when (error is System.ComponentModel.Win32Exception or InvalidOperationException)
            {
                throw new SetupException("Cannot start the bundled runtime. Extract the complete installer archive.");
            }
            var output = new MemoryStream();
            var errors = new MemoryStream();
            var gate = new object();
            long total = 0;
            async Task Pump(Stream source, MemoryStream target)
            {
                var buffer = new byte[4096];
                int read;
                while ((read = await source.ReadAsync(buffer).ConfigureAwait(false)) > 0)
                    lock (gate)
                    {
                        total += read;
                        if (total > ResponseLimit)
                        {
                            // Stopping the worker closes its pipes, so the other reader ends too.
                            Stop(process);
                            throw new SetupException("Worker response exceeded its limit.");
                        }
                        target.Write(buffer, 0, read);
                    }
            }
            var pumps = Task.WhenAll(Pump(process.StandardOutput.BaseStream, output), Pump(process.StandardError.BaseStream, errors));
            try
            {
                process.StandardInput.BaseStream.Write(input);
                process.StandardInput.Close();
            }
            catch (IOException) { throw new SetupException("Cannot send the operation to the worker."); }
            // The pumps end when the worker exits and closes its pipes.
            if (!pumps.Wait((int)timeout.TotalMilliseconds, cancel) || !process.WaitForExit(timeout)) throw new SetupException("Worker timed out. Retry.");
            var text = Encoding.UTF8.GetString(output.GetBuffer(), 0, (int)output.Length);
            var reply = Reply(text);
            var normalized = text.Replace("\r", "");
            if (!normalized.Contains(OkMarker, StringComparison.Ordinal) && !normalized.Contains(ErrorMarker, StringComparison.Ordinal))
                return new(false, $"Worker stopped without a result (exit 0x{(uint)process.ExitCode:X8}, {total} response bytes). Check SDK prerequisites and retry.");
            return reply;
        }
        catch (OperationCanceledException)
        {
            Stop(process);
            return new(false, Cancelled);
        }
        catch (AggregateException error) when (error.InnerException is SetupException refusal)
        {
            Stop(process);
            return new(false, refusal.Message);
        }
        catch (SetupException error)
        {
            Stop(process);
            return new(false, error.Message);
        }
        finally
        {
            Array.Clear(input);
            process?.Dispose();
        }
    }

    static void Stop(Process? process)
    {
        if (process is null) return;
        try
        {
            if (!process.HasExited) { process.Kill(true); process.WaitForExit(5000); }
        }
        catch (InvalidOperationException) { }
    }
}
