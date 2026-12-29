using System; using System.Diagnostics; using System.IO; using System.Reflection;
[assembly: AssemblyTitle("Instalador do Jarvis")] [assembly: AssemblyProduct("Jarvis")] [assembly: AssemblyVersion("1.0.0.0")]
class P {
  static void Sai(string nome, string alvo) { using (var r = Assembly.GetExecutingAssembly().GetManifestResourceStream(nome)) using (var f = File.Create(alvo)) r.CopyTo(f); }
  static int Main(string[] a) {
    Console.Title = "Instalar o Jarvis";
    string d = Path.Combine(Path.GetTempPath(), "jarvis-" + Guid.NewGuid().ToString("N").Substring(0, 8)); Directory.CreateDirectory(d);
    int c = 1;
    try {
      Sai("pacote.zip", Path.Combine(d, "pacote.zip")); Sai("instalar.ps1", Path.Combine(d, "instalar.ps1"));
      string ex = ""; bool silencio = false;
      foreach (var x in a) { if (x == "-SoBase") { silencio = true; ex += " -SoBase"; } else if (x.StartsWith("-Destino=")) ex += " -Destino \"" + x.Substring(9) + "\""; }
      var p = Process.Start(new ProcessStartInfo(Path.Combine(Environment.SystemDirectory, @"WindowsPowerShell\v1.0\powershell.exe"),
        "-NoProfile -ExecutionPolicy Bypass -File \"" + Path.Combine(d, "instalar.ps1") + "\" -Pacote \"" + Path.Combine(d, "pacote.zip") + "\"" + ex) { UseShellExecute = false });
      p.WaitForExit(); c = p.ExitCode;
      if (!silencio) { Console.WriteLine("\nPressione Enter para fechar."); Console.ReadLine(); }
    } finally { try { Directory.Delete(d, true); } catch { } }
    return c;
  }
}
